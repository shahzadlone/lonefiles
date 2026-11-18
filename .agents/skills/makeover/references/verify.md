# Verify live - crash-safe Chrome DevTools loop

A makeover is judged by eye, in a real browser, not by reading diffs. Walk every surface, in light AND dark, at mobile/tablet/desktop, screenshot it, compare to the "before", and iterate until it is genuinely beautiful and nothing functional regressed. This loop is the difference between "I changed the CSS" and "I made it beautiful".

## CRASH-SAFE RULES (the user's global chrome-devtools rules - non-negotiable)

These exist because two real failure modes have bitten this setup before. Keep BOTH in place.

### A. Never dump an inline snapshot (it can crash the session)

`take_snapshot` with NO `filePath` dumps the entire accessibility tree inline. On a heavy page (canvas charts, big/virtualized tables, many overlays) that payload can be megabytes and crash the terminal/session.

1. **NEVER call `take_snapshot` without a `filePath`.** If you genuinely need a full snapshot, write it to disk: `take_snapshot({filePath: "/tmp/snap.txt"})`, then grep/Read a targeted slice. Never inline it.
2. **Default assertion tool is `evaluate_script` returning a SMALL JSON value** - element counts, `textContent`, bounding boxes, computed styles, a `fetch()` result. Tiny payloads, no tree dump.
3. **Visual checks use `take_screenshot`** (bounded image; scope with `uid`, or save with `filePath`), not snapshots.
4. **Always paginate/filter** `list_console_messages` and `list_network_requests` (`pageSize`, `types`/`resourceTypes`).
5. On `click`/`hover`/etc keep `includeSnapshot: false` (the default).
6. `wait_for` auto-returns a snapshot too; on a known-heavy page prefer asserting via `evaluate_script` instead.

### B. Always run isolated (concurrent-agent safe)

The global `chrome-devtools` MCP server must include `--isolated` in its args so each agent gets a throwaway profile and concurrent sessions never collide on the shared lock. This is already configured - do not remove it. If a launch fails with "browser is already running ... use --isolated", that is the symptom; the fix is the config flag, not retrying.

### C. Screenshot-sanity preflight (run BEFORE trusting any capture)

Some environments return blank/white captures even though the page renders perfectly (observed on
WSL2: headless-Chromium capture came back pure white from BOTH the chrome-devtools and Playwright
MCPs, while the DOM was fully laid out and painted). Do not build a verify loop on blank images.

1. **Preflight once per session**: take one capture and check it is not blank. Decisive test: set a
   loud background via a tiny `evaluate_script` (`document.body.style.background='#cc2222'`),
   re-capture, and confirm the pixels changed; then reload to clear the probe.
2. **If captures are blank**: (a) pivot verification to `evaluate_script` assertions immediately -
   geometry (`getBoundingClientRect`), computed styles, `elementFromPoint` stacking probes - and say
   so in the handoff; (b) for real pixels, prefer the PROJECT'S OWN capture path when one exists
   (e.g. a repo script using its own `@playwright/test` dep - `page.locator(sel).screenshot()`
   element captures have worked where the MCP capture did not), write PNGs to disk and Read them.
3. Never present a blank capture as a before/after; a broken camera is an environment fact to
   report, not a page bug to chase.

## Per-step regression gate (run after EVERY step)

Rule 2 of the skill. After each small change, before starting the next, run this fast check in the browser. It is deliberately lightweight so you can afford to run it constantly - the point is to catch a break the instant it happens, while you still know exactly which change caused it. Incremental and provably-unbroken beats a big leap you have to debug backwards.

1. **Reload** the affected page (or let HMR refresh) and confirm it renders - no white screen, no error overlay.
2. **Console**: `list_console_messages({pageSize: 30, types: ["error"]})` - zero NEW errors versus the last clean step. Investigate anything that appeared.
3. **Functionality probe** (small `evaluate_script`, never a snapshot): assert the elements/controls you just touched still exist and are wired - counts of nav links / buttons / inputs match expectations, key handlers still present. If the step touched an interactive flow, click through it with `includeSnapshot:false` and assert the resulting state via a tiny `textContent` read. This is the concrete enforcement of "nothing functional regressed".
4. **Assets**: if the step added images/fonts, `list_network_requests({pageSize: 30, resourceTypes: ["image","font","stylesheet"]})` - no 404s.
5. **Eyeball**: one scoped `take_screenshot` of the changed area to confirm it looks right.

If anything fails, fix it before the next step - never stack a new change on an unverified one. Keep a running note of the last known-good state so a regression localizes to a single step. The full light/dark + breakpoint + contrast matrix below is the periodic deeper pass; this gate is the constant heartbeat between steps.

## Before/after protocol

1. In Phase 1, before changing anything, screenshot every key surface in light and dark and save to `/tmp/makeover-before/<surface>-<theme>.png` (or a workspace dir). These are the baseline.
2. After redesigning a surface, screenshot the same view to `.../makeover-after/...` and compare. The after should be unmistakably better and still show every element/feature the before had.
3. Keep the pairs for the Phase 7 handoff summary.

## Coverage matrix

For each surface, verify:

- **Themes**: light AND dark. Toggle via the app's switcher or by setting `prefers-color-scheme` (emulate) / the theme class. Both must look intentional - dark is not just inverted light.
- **Breakpoints**: mobile (~375), tablet (~768), desktop (~1280+). Resize the page and screenshot. Confirm nothing overflows, no horizontal scroll, touch targets stay >=44px, and the layout adapts (not just shrinks).
- **States**: hover/focus/active on interactive elements, plus empty/loading/error/success where reachable.

## Cross-browser pass (Playwright MCP, when available)

Chrome DevTools MCP is the primary, crash-safe verify engine - it covers the per-step gate and the theme/breakpoint/state matrix above. The **Playwright MCP** adds the engines Chrome cannot show; run it on the key surfaces once a surface is otherwise clean. Web targets only (it does not apply to native SwiftUI/Flutter/React Native makeovers).

- **WebKit** (Safari desktop + iOS) - the highest-value second engine. iOS Safari renders the mobile/tablet experience for a large share of users and routinely differs from Chrome on flex/grid gaps, `100vh`/dynamic viewport units, sticky/fixed positioning, `backdrop-filter`, date/color inputs, and font rendering. A makeover that only checked Chrome has NOT really checked mobile.
- **Firefox** - catches Gecko-specific differences (scrollbar sizing, form controls, some filter/blend modes).
- **Scripted flows** - Playwright can drive multi-step interactions (open menu -> route -> submit) across engines to confirm no functional regression, not just appearance.

Keep the same discipline as the crash-safe rules: bounded screenshots and small returned values; never dump large DOM payloads inline. If the Playwright MCP is absent, verify in Chrome alone and state plainly in the handoff which engines went unchecked - never silently imply full cross-browser coverage.

## Assertion patterns (small evaluate_script payloads)

Use these instead of snapshots. Each returns a tiny value.

- **Functionality still intact** (rule 1 of the skill): assert the key elements/handlers exist and the flow still works - e.g. return counts of nav links, buttons, form fields; click through a flow with `includeSnapshot:false` and assert the resulting state via a small `textContent` read. A surface that lost a control fails here.
- **Tokens applied**: read `getComputedStyle(el)` for color/font/spacing on a sample element and confirm it matches DESIGN.md (not a stale hard-coded value).
- **Contrast**: compute foreground/background luminance ratio for text samples; flag anything under AA (4.5:1 body, 3:1 large).
- **No layout shift / overflow**: return `document.documentElement.scrollWidth <= window.innerWidth`, and check key elements' bounding boxes are within the viewport.
- **Fonts loaded**: `document.fonts.check(...)` for the brand fonts (no FOUT/FOIT).
- **Reduced motion respected**: assert animations are gated behind `prefers-reduced-motion`.

## Console and network (paginated)

- `list_console_messages({pageSize: 50, types: ["error","warning"]})` - the makeover must not introduce new errors. Investigate any.
- `list_network_requests({pageSize: 50, resourceTypes: ["image","font","stylesheet"]})` - confirm new assets load (no 404s), fonts arrive, images are reasonably sized (perceived snappiness).
- Optionally run a Lighthouse/performance pass on key pages for an objective a11y/perf score.

## The gate

Iterate surface-by-surface until:

- Every surface looks cohesive and on-theme in light and dark, at every breakpoint.
- Before/after pairs show clear improvement with zero lost functionality.
- No new console errors, no failed asset loads, no contrast failures, no layout shift.
- /audit and /polish both pass cleanly as the closing gates.

Only then is the surface "done". When in doubt, look again - squint at it, use it yourself, and ask the user for a gut check on anything subjective.
