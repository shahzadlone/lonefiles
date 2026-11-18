# Testing discipline - max effort, never descoped

The user's hardest rule: testing is never cut for time. Every feature, however small, gets automated tests AND its manual checklist items, with edge cases reasoned about before AND after building. This file is the method.

## The three layers (all required, every stage)

1. **Automated unit + integration tests** - written in the same stage as the feature. Unit tests for logic; integration tests for seams (API+DB, component+store, service+queue). This is non-negotiable for every feature "no matter how small."
2. **Property / golden tests where they fit** - property-based tests (hypothesis / fast-check) for pure functions, math, parsers, schema round-trips. Golden files for any output whose stability is a contract (CI asserts byte-identical re-runs; catches silent drift, the worst class of bug).
3. **Manual `TESTING_CHECKLIST.md`** - human verification after each committable stage, IN ADDITION to the automated tests. Confirms the feature works end-to-end in the real app and that nothing prior regressed - especially the things automation is bad at (visual/UX, cross-device, cross-browser, real network conditions, feel). Automating parts of THIS manual walk (a sweep script) is a convenience on top of layers 1-2; it never replaces the unit + integration tests, which always exist for every feature.

## Edge cases - the method

Think of edge cases at two moments: BEFORE building (in the Frame step, they shape the design and become tests) and AFTER building (implementation reveals new ones). Run through this checklist for every feature and write a test or a checklist item for each that applies:

- **Emptiness:** empty input, null/undefined, zero, empty list, missing optional fields.
- **Boundaries:** min, max, off-by-one, overflow, very large inputs, exact threshold values.
- **Malformed:** wrong type, bad encoding, injection payloads, truncated data, duplicate keys.
- **Concurrency:** double-submit, race conditions, simultaneous edits, idempotency of retries.
- **Failure:** slow network, failed network, partial failure, timeout, dependency down, fail-closed behavior.
- **Identity/authz:** unauthenticated, unauthorized, wrong owner, expired session.
- **Internationalization:** unicode, RTL text, long strings, locale formats, timezones, DST.
- **State/navigation:** back button, refresh mid-flow, deep link, stale cache, offline.
- **Scale:** large lists (virtualization), pagination boundaries, rate limits.

Domain-specific edge cases matter most - reason about what is unique to THIS feature (e.g. for prayer times: high latitudes where the sun never sets, antimeridian crossing, polar day/night fallback methods).

## Coverage and budgets

- Aim for meaningful coverage of branches and edge cases, not a vanity percentage. A test that would have caught a real bug beats ten that wouldn't.
- **Performance budgets** are real NUMBERS set at Bootstrap (e.g. mobile LCP < 2.5s, INP < 200ms, CLS < 0.1, JS bundle < N KB gzipped, backend op p95 < M ms), written into `docs/SPEC.md` or `docs/planning/`, and enforced in CI (pytest-benchmark, bundle-size checks, Lighthouse CI on previews). A budget with no number is not a budget. Failures gate the merge.
- **Accessibility** is a measured bar for any UI, not an aspiration: WCAG 2.1 AA (target 2.2 AA) on the touched surface - keyboard-only path, focus order + visible focus, accessible names/roles, contrast, reduced-motion. Run an automated a11y check (axe-core / Lighthouse a11y / pa11y) in CI that gates the merge, AND do manual keyboard + screen-reader + reduced-motion verification as checklist items (use the /audit and /harden skills). See `references/engineering-gates.md` sections 8-9.

## Cross-device / cross-browser (for web)

When the product must work on "all media consumption devices," that is a testing requirement, not a hope. The manual checklist includes the device/browser matrix the project commits to (phones, tablets, desktops; the browsers in scope). Use the /adapt and /harden skills during build, and verify live (Chrome DevTools, crash-safe per the user's MCP rules) across breakpoints and both color schemes.

## The manual checklist file (living regression inventory)

`TESTING_CHECKLIST.md` is an append-only, living regression inventory (template in `references/scaffold.md`, modeled on a real project's checklist). Every feature, integration, and edge case lands as one entry and is never deleted. After EVERY committable stage you re-run the WHOLE checklist (all prior entries + the new ones), not just the touched part - that is how regressions in old features get caught.

Structure: a **global regression** section (critical flows, every stage), a **visual UI/UX** section (re-verified live in Chrome DevTools each stage), a **cross-cutting** section (device/browser matrix, slow-network/offline, refresh/back-button), and a **per-feature** section per shipped feature. Each item is concrete and observable ("Submitting the zakat form with 0 assets shows the empty-result explanation, not a crash"), never a vague "test zakat."

**Real timestamps, two independent runs.** Each entry carries two stamps - `Last run (builder)` and `Verified (reviewer)` - each a REAL wall-clock UTC time (`date -u`) of when that check actually ran, with evidence (counts, screenshot path, console-clean). The BUILDER runs the checklist and stamps `Last run`; the SECONDARY REVIEWER (see `references/audit-and-review.md`) independently re-runs it and stamps `Verified`. Never copy a stale stamp forward - a stamp that did not move this stage means the check was not run, and that is a gate failure. Status markers are ASCII (PASS | FAIL | PARTIAL | PENDING), not emoji (no-mojibake rule). A `## Last full re-run` log at the top records each full pass.

**Visual UI/UX items are re-resolved LIVE in Chrome DevTools every stage** - never assumed still-stable - following the user's global crash-safe Chrome DevTools rules: the `chrome-devtools` MCP runs with `--isolated`; use a filePath snapshot or a small `evaluate_script` JSON payload or a bounded `take_screenshot`; paginate `list_console_messages` / `list_network_requests`; NEVER inline a `take_snapshot`. Save a screenshot to `docs/qa/screenshots/` each run for visual-regression review. **Treat the DOM-level `evaluate_script` assertion (element rects, computed colors, `dir`, text) as the PRIMARY visual check, and always confirm a screenshot is non-blank before citing it as evidence** - in some environments (headless/software-GL, e.g. WSL2) the MCP `take_screenshot` silently returns blank rasters even though the page is painted; when that happens, capture real screenshots via the project's browser-automation tool (e.g. a Playwright `page.screenshot` / a `make shots` script) instead. A green "evidence: screenshot" that is actually blank is a worse failure than none.

**Keep it scalable so it stays honest - without weakening it:**

- **Automation is additional, never a substitute for the test suite.** Automate the repetitive checklist WALK where you can (a sweep script that drives the routes and asserts, like a ui-sweep) so re-running the whole checklist each stage stays cheap. That automates the manual end-to-end / visual walk ONLY - it NEVER replaces the automated unit + integration (+ property/golden) tests of layers 1-2, which exist for every feature regardless. Both always exist.
- **Always hand-test any UI element Chrome DevTools can exercise.** For every UI element or behavior Chrome DevTools can drive, ALWAYS attempt the live manual Chrome DevTools check (crash-safe) - the sweep script supplements hands-on UI verification, it does not replace it.
- **Run a full MANUAL pass on a cadence.** Even with a green sweep script, periodically (at minimum every phase/release boundary) do a complete by-hand run of the whole checklist - scripts rot, drift, and miss what a human notices. Never let the script become the only verification.
- **Every stage:** run P0 global-smoke + the touched area + ALL visual items by hand. If the manual portion grows so large that a full per-stage re-run is impractical, that is a signal to split into smaller stages/releases or automate more of the walk - never to silently skip items.
- **`not-run-with-reason` is tracked debt, surfaced and resolved SOON - never silently ignored.** Any item genuinely not re-run this stage is listed in the checklist's `## Not run this stage (warnings)` section with the reason and a target to resolve, mirrored into `docs/STATE.md`, and REPORTED to the user as a warning at the stage checkpoint. Resolve each as soon as possible (next stage at the latest, or a dedicated tracking stage); a growing not-run list is itself a gate concern, not background noise. Never let deferred checks pile up quietly.

## Flaky tests

Flaky tests are bugs, not nuisances. A test that fails intermittently is NEVER fixed by a blind retry to make the gate pass - find the race / timing / ordering cause. Tests must be deterministic: control clocks, seeds, and async ordering (the reproducibility discipline gives you the seeds). A flake that cannot be fixed now is a P1 finding: quarantine it EXPLICITLY (tagged, an owner, a tracking stage in `docs/STATE.md`, an expiry), keep coverage via an alternate check, and never delete or silently skip a test to go green. A green achieved by re-running a flaky test is a gate failure.

## Multilingual verification (cross-model)

For a multilingual product, EVERY feature/tool is verified in EVERY supported locale, and translation + i18n + language-SEO correctness is cross-checked by TWO independent strong models - e.g. Opus 4.8 (Claude) and GPT 5.5 (via codex) - then reconciled. This is the transparency/reconciliation principle applied to language. For each locale, both models verify:

- **Translation accuracy** - UI strings + content faithful to the source (and, for sensitive/religious/legal content, to verified authoritative sources), natural in the target language, terminology consistent with the project glossary.
- **Language SEO** - the localized title/meta/keywords use REAL per-locale search terms (not literal translations), with correct hreflang + per-locale canonical and sitemap entries.
- **Feature support per locale** - RTL layout where applicable, correct ICU plurals (e.g. Arabic's 6 forms), number/date formatting, font rendering, no truncation/overflow, no untranslated keys leaking.

Reconcile: where both models AGREE, treat as high-confidence; where they DISAGREE, that string is exactly where a human must look - flag it for native-speaker and (for high-stakes content) qualified-reviewer sign-off before publish. Two models are a strong pre-filter and uncertainty detector, NOT a substitute for native/expert review of high-stakes content. If only one model is available, say so (degraded) and lean harder on human review. Make this a standing per-locale, per-feature item in `TESTING_CHECKLIST.md` for every feature stage and every new tool.

## What "done testing" means

A stage's testing is done when: the automated suite is green including the new edge-case tests; the ENTIRE manual checklist has been re-run in the real app with fresh real-UTC `Last run (builder)` stamps + evidence; every visual/UX item was re-verified live in Chrome DevTools (crash-safe) with a saved screenshot; the secondary reviewer has independently re-run the checklist and added fresh `Verified (reviewer)` stamps (and confirmed the builder's stamps are genuine, not copied forward); and the reconciled audit (Codex + Claude) found no untested-path gaps. If any of those is false, testing is not done - and rule 2 says you may not advance by descoping it.
