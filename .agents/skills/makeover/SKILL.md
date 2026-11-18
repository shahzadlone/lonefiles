---
name: makeover
description: 'Run a complete visual and brand redesign: design direction, tokens, assets, interface changes and live verification. Use for a substantial makeover, rebrand or broad UI redesign.'
user-invocable: true
argument-hint: '[target page/route/component, or blank for the whole platform]'
---

## MANDATORY PREPARATION

Read the `frontend-design` skill first - it carries the design principles, the AI-slop anti-patterns, and the **Context Gathering Protocol**. Follow that protocol before any design work: if no Design Context exists yet (not in your instructions, not in `.impeccable.md`), read and follow the `teach-impeccable` skill NOW. Do not infer brand or audience from code - code says what was built, not who it is for or how it should feel.

**Visual choice is the default, not a text questionnaire.** Use the user's brief and established context for the first pass. For broad aesthetic exploration, build a browsable gallery of **25+ distinct, complete visual candidates** (30 is a useful default), drawing from the bundled palette library and the live design library when available. Include expressive, playful, illustrated, geometric, editorial, retro, light, and dark options suited to the product; do not default to a small set of subdued corporate themes. Vary composition, typography, imagery, and visual metaphor, not just color. Give the gallery thumbnails, clear names, filters, and direct links to complete previews. Serve everything on localhost, verify the actual pages, and share working URLs plus screenshots when available. Every candidate must demonstrate the full look with actual project content and relevant states; names, prose, swatches, isolated banners, and wireframes are not substitutes. For a README, render the entire proposed README with its real assets in a GitHub-like layout. Use polished illustrations, diagrams, and recognizable product/provider icons when they explain the concept. Ask the user to choose only after the complete requested set is reviewable, and apply the final design only after selection. Respect an explicitly chosen theme, a narrower maintenance task, or a request for a different number of candidates; those do not require 25 new designs. Ask earlier only for genuinely blocking product constraints, not to choose colors or a vibe. If localhost cannot run, explain the limitation and provide complete rendered artifacts before requesting the choice.

This skill runs at the **flagship quality bar**: deep, end-to-end, do not cut corners. It is the heavyweight orchestrator that the smaller action skills plug into.

**Shared dependencies.** Resolve companion skills from the current catalog or
`~/.agents/skills/<name>/SKILL.md`, then read the resources that skill requires.
This orchestrator uses the shared library rather than bundled duplicate copies.
The catalog in `references/composed-skills.md` records when each skill applies.
If a required skill is unavailable, identify it before depending on its output.

**External, optional tools (not vendored - use when present, degrade gracefully, NEVER block on them).** Each needs its own runtime so it cannot live in the bundle; treat them like the Chrome DevTools MCP. Which one applies to which stack is governed by **Stack-aware tooling** below.

- **/ui-ux-pro-max** - design knowledge base: 50+ styles, 161 color palettes, 57 font pairings, product-type and chart references; ships a `uipro` CLI and a shadcn/ui MCP integration. Theme/palette/type brain in Phases 2-3, UI-pattern reference in Phase 5. Stack-agnostic. Absent -> fall back to impeccable.style + designmd.app.
- **Chrome DevTools MCP** - the *primary* browser verify tool (Phase 6 and the per-step gate). Web targets only. Crash-safe rules live in references/verify.md.
- **Playwright MCP** - *cross-engine* browser verify: WebKit (Safari/iOS) and Firefox, plus scripted interaction flows. Web targets only; it complements Chrome DevTools, never replaces it. Absent -> verify in Chrome DevTools alone and note the unchecked engines.
- **shadcn MCP** - accessible component primitives plus search/examples. React/Next + Tailwind ONLY. Absent, or any non-React stack -> build components by hand against DESIGN.md.

---

## What this skill does

A makeover is not a coat of paint. It is: lock an aesthetic direction, write it down as the source of truth (DESIGN.md), rebuild the design-system foundation, regenerate the full brand and asset set, redesign every surface, and then actually look at it in a real browser until it is beautiful in both light and dark. You orchestrate the focused design skills (typeset, colorize, arrange, animate, overdrive, polish, harden, adapt, distill, bolder, delight, normalize, extract, optimize, audit, and critique as the closing judgment gate) as the tools for each surface, rather than redoing their thinking inline.

## Three rules that override everything else

1. **Never break existing functionality, and never silently remove it.** A makeover changes how things look and feel, not what they do. Before touching a component, understand what it does (props, events, state, data flow, routes, handlers, tests). Restyle and restructure markup, but keep every feature, every interactive behavior, every route, every data binding working. If a redesign genuinely requires changing or dropping a behavior (for example a layout no longer has room for a control), STOP and ask the user first - present the tradeoff, never decide it unilaterally. Losing a feature to make something prettier is a failure, not a tradeoff.

2. **Work in small steps and verify each one in Chrome DevTools before moving on.** This is how rule 1 is actually enforced. Do the makeover as a chain of small, self-contained changes, and after EVERY step, double-check in a real browser (crash-safe, per your chrome-devtools config rules and references/verify.md) that the app still builds and renders and that every existing flow, control, route, and data binding still works - no new console errors, no failed asset loads. Only advance to the next step once the current one is verified clean. This keeps the makeover a sequence of solid, known-good states so any regression is caught the moment it appears, never discovered three steps later after it is hard to trace. If a check fails, fix it before continuing. Slow and provably-unbroken beats fast and hopeful.

3. **Collaborate out loud and let the user choose from working visuals.** Share progress and useful alternatives without interrupting routine work for approval. For taste decisions, build and serve the complete candidates first, then ask the user to compare the actual looks. Do not ask them to imagine a design from sentences. Raise scope-changing opportunities separately and preserve the requested deliverables.

## Stack-aware tooling (use each tool only on its stack)

Phase 1 detects the stack. From then on, **only invoke a stack-specific tool on a matching stack; otherwise use the stack-agnostic equivalent.** Never apply a React/Next tool to a Vue/Svelte/Astro/SolidJS/Angular/plain-HTML/SwiftUI/Flutter/etc. project - it will not fit and injects wrong idioms. When unsure whether a tool fits the detected stack, say so and take the stack-agnostic path.

- **Stack-agnostic (always apply):** /frontend-design, /teach-impeccable, /arrange, /typeset, /colorize, /animate (generic CSS / Web Animations), /delight, /bolder, /distill, /quieter, /harden, /adapt, /optimize, /polish, /audit, /critique, /normalize, /extract, /overdrive, and /ui-ux-pro-max (knowledge base).
- **React / Next ONLY:** /nextjs-animate (motion playbook), /vercel-react-view-transitions (route / shared-element / list-reorder transitions), and the **shadcn MCP** (additionally needs Tailwind). On any other web stack, substitute generic /animate, the native CSS View Transitions API, and the stack's own component system.
- **Browser-rendered web ONLY:** Chrome DevTools MCP (primary verify) and Playwright MCP (cross-engine verify). For native targets (SwiftUI, Flutter, React Native via /ui-ux-pro-max), the Phase 6 browser-verify loop does not apply - verify through the platform's own simulator/screenshots and skip the web-only tools.

## The makeover loop

Phases are a sequence, but stay fluid - loop back when something upstream needs to change, and check in with the user at each phase boundary.

### Phase 1 - Baseline and scope

- Detect the stack: framework, styling approach (CSS/Tailwind/CSS-in-JS/tokens), component library, build tool, asset directories, existing brand assets, favicons, fonts, design tokens or CSS variables already in use. Record it - it decides which stack-specific tools apply (see **Stack-aware tooling**): React/Next + Tailwind (enables /nextjs-animate, /vercel-react-view-transitions, shadcn MCP), another web stack (stack-agnostic skills + native CSS only), or a native target (no browser-verify loop).
- **Read the brief and set the dials (taste-skill / design-taste-frontend).** Write a one-line **Design Read** (page kind + audience + vibe direction), then set the three dials that broadcast to every later phase: **DESIGN_VARIANCE / MOTION_INTENSITY / VISUAL_DENSITY** (baseline 8 / 6 / 4, adjust to the brief). If this is an EXISTING project, also run the **redesign-existing-projects** 13-category audit and list the design debt by category before changing anything. (Details: references/composed-skills.md section A.)
- Inventory every surface in scope: routes/pages, key components, nav, modals, empty/loading/error states, marketing pages, docs, README. If `$ARGUMENTS` names a target, scope to that; otherwise it is the whole platform.
- **Capture a "before" baseline.** Run the app and screenshot every key surface in both light and dark via Chrome DevTools (see references/verify.md, crash-safe). These before/after pairs are how you and the user judge progress.
- Honor the scope, quality bar, and exclusions already stated by the user. Clarify only genuinely missing constraints; preparing reversible visual proposals is authorized by the makeover request.

### Phase 2 - Theme direction and DESIGN.md

Read **references/design-md.md** for the full workflow. In short:

- **Brand strategy first (brandkit).** Before any color or type, infer the brand: category -> audience -> emotional promise -> cultural position -> symbolic metaphor, and lock one of brandkit's visual-mode paradigms. Code says what was built; this says who it is for. It grounds every choice below and feeds Phase 4.
- For broad style selection, develop 25+ distinct directions tailored to THIS project, or the count the user requests. Draw on the impeccable principles (impeccable.style), the designmd.app/library catalog, the bundled palette library, and - when available - **/ui-ux-pro-max** as the theme brain. Build each as a complete, content-filled preview before asking for a choice. Vary composition, typography, imagery, and visual metaphor as well as color. Reuse an explicitly selected direction instead of reopening a settled decision.
- Serve the comparison and every full candidate on localhost, bound to the loopback interface by default. Verify the actual pages, then share clickable URLs and screenshots where available. Keep the preview process running while the user decides. **Get the user to confirm before committing.** Ask for the choice only after the complete previews are reviewable; do not substitute reference-site screenshots or verbal descriptions for the project's actual proposed looks. If none lands, iterate on the working previews. Do not publish previews externally without authorization.
- **Directions can be a named theme kit or bespoke.** Candidates may be a theme kit (Editorial Minimal = minimalist-ui; Brutalist Dark or Swiss Print = industrial-brutalist-ui; Soft = high-end-visual-design; or a high-end-visual-design Vibe x Layout) or a bespoke direction. Complete visual alternatives are the default, even when the user does not explicitly say "show me options." Use different engines when they add meaningful variety, present the functioning candidates together, then apply the selected direction and useful details from the runners-up. (references/composed-skills.md sections B-C.)
- Once confirmed, write or update **DESIGN.md** at the repo root in the google-labs design.md convention (template in references/design-md.md): brand and vibe, color (OKLCH, light and dark), typography, spacing/scale, motion, components, imagery/iconography, voice and tone, and do/do-not. DESIGN.md is the single source of truth every later phase reads from. Use the **stitch-design-taste 9-section shape**, record the three dials at the top, name every color with hex + role ("Canvas White #F9FAFB - primary background surface"), and end with an explicit **"NEVER DO" anti-pattern list** for this brief.
- Also fold in the durable ideas from the Vercel web-interface-guidelines (referenced in design-md.md) where they fit.

### Phase 3 - Design-system foundation

- Implement design tokens: color (oklch, color-mix, light-dark() for one-definition dark+light), a fluid type scale (clamp), spacing scale, radii, shadows/elevation, and motion tokens (durations, exponential easings). When /ui-ux-pro-max is available, seed the color tokens from the palette confirmed in Phase 2 (its 161-palette set gives ready OKLCH ramps) and feed that into /colorize rather than hand-mixing from scratch.
- Wire **both dark and light variants** properly (respect `prefers-color-scheme`, give a theme toggle if the project benefits). Tint neutrals toward the brand hue; never pure #000/#fff.
- Typography: load a distinctive display + body pairing suited to the project. Avoid the overused defaults (Inter, Roboto, Arial, Open Sans, system) and lazy mono-for-"technical". Start from the pairing confirmed in Phase 2 (one of /ui-ux-pro-max's 57 font pairings when available), then use /typeset for the deep pass.

### Phase 4 - Branding and assets

Read **references/assets.md** for the full matrix, exact pixel sizes, and the consolidation rules. Generate everything in HD and consolidate it under a single `assets/` directory at the project root, organized harmoniously by purpose. If an `assets/` directory already exists, integrate into its structure and naming and NEVER overwrite prior assets (preserve or archive collisions, ask when ambiguous). Then wire each file in:

- **Logo system**: icon mark + wordmark, horizontal + stacked lockups, full-color + monochrome, light + dark variants, SVG-first with PNG @1x/@2x/@3x and defined clearspace - built with **brandkit's** logo-conception methods and the visual-mode paradigm locked in Phase 2.
- **Favicon / app-icon set**: favicon.svg (with light/dark), favicon.ico, apple-touch-icon, 192/512 + maskable PWA icons, Safari pinned-tab mask, MS tile, and the manifest.
- **Share images**: Open Graph and Twitter/X cards (per page-type where it helps).
- **Social profile + banner matrix**: GitHub, X, Facebook, LinkedIn, Discord, YouTube, Instagram - square AND rounded variants, all in HD, plus banners/covers at exact platform sizes.
- **Animated brand assets**: animated logo/loader, and live/moving widgets where they add value (status pulses, tickers, presence, meaningful sparklines) - SVG/Lottie/GIF/WebM as appropriate. Introduce motion if there is none.
- Then skim the **"Expanded menu"** in references/assets.md and proactively pitch the extra assets and UI pieces the user did not ask for but would benefit from (illustrated empty/404 states, command palette, social/changelog cards, device-framed demo GIFs, data-viz theme, and more).

### Phase 5 - UI/UX makeover (surface by surface)

Redesign each surface against DESIGN.md, orchestrating the action skills as the tool for the job - and running the Chrome DevTools per-step check after each change (rules 1-2, references/verify.md):

- **/arrange** layout, spacing, visual rhythm and hierarchy; **/typeset** type; **/colorize** strategic color; **/animate** orchestrated page-load reveals and micro-interactions (on React/Next stacks, **/nextjs-animate** is the deeper motion playbook and **/vercel-react-view-transitions** handles route changes, shared-element and list-reorder transitions); **/overdrive** as an opt-in "wow tier" above /animate (shaders, spring physics, scroll-driven 60fps) - it expands ambition and scope, so pitch it and get a yes before going all-out; **/delight** or **/bolder** for personality; **/distill** or **/quieter** when something is overcooked; **/harden** for edge cases, overflow, i18n, error states; **/adapt** for responsive across breakpoints; **/optimize** for snappiness and perceived performance; once several surfaces are done, **/normalize** to kill design-system drift back to DESIGN.md and **/extract** to consolidate repeated patterns into shared components and tokens; **/polish** + **/audit** as the closing gates.
- **Component primitives (React/Next + Tailwind ONLY, per Stack-aware tooling):** when building or replacing primitives (button, dialog, form, command palette, and the like), pull them from the **shadcn MCP** - accessible by default, with search and examples (/ui-ux-pro-max's shadcn integration helps choose) - then restyle to DESIGN.md tokens instead of hand-rolling. On any other stack, build to that stack's own component conventions.
- **Premium component grammar (high-end-visual-design), as defaults.** Use the Double-Bezel nested card and the Button-in-Button CTA, section padding `py-24..py-40`, motion easing `cubic-bezier(0.32,0.72,0,1)`, scroll reveals `translate-y-16 blur-md opacity-0 -> 0`, and blur ONLY on fixed/sticky elements (never scrolling - GPU). Exact recipes: references/composed-skills.md section D.
- **Per-section composition discipline (imagegen-frontend-web).** Never default every hero to left-text/right-image - choose from the 8 hero alternatives; vary composition anchor + background + CTA per section and never repeat an anchor twice in a row; honor the VISUAL_DENSITY dial; run its clarity checks.
- **Image-first option (image-to-code + imagegen-frontend-web/-mobile).** When a surface's look is critical and image generation is available, generate a per-section reference, deep-extract its 30+ design dimensions, build to match, and verify no drift - regenerate unclear sections as fresh images, never crop. Degrade to designing straight against DESIGN.md when no image tool exists.
- **Motion library for high MOTION_INTENSITY (design-taste-frontend-v1, gpt-taste).** For motion-forward or dashboard surfaces, pull the 5 Bento card archetypes and canonical GSAP scroll skeletons (sticky-stack, horizontal-pan). Stack-gated: offer GSAP only where it fits; otherwise use /animate + native View Transitions (plus /nextjs-animate, /vercel-react-view-transitions on React/Next).
- **Phase 5b - mobile app screens (imagegen-frontend-mobile), if the target has them.** Pick platform mode (iOS / Android / cross-platform), lock the 21-dimension Design Bible, select the category template (fintech/health/productivity/social/commerce/wellness), generate the screen flow checking each transition is believable, run the anti-tells check, then implement. Never treat mobile as shrunk web. (references/composed-skills.md section F.)
- Improve navigation, hero, the primary flows, and every empty/loading/error/success state. Add the higher-leverage UX upgrades from references/assets.md (command palette, theme switch with View Transitions, skeletons, scroll-driven moments) where they fit - ask first if they expand scope.
- Make it feel fast: optimistic UI, skeletons over spinners, no layout shift, 60fps transforms-and-opacity only.

### Phase 6 - Verify live (the loop that matters)

This is the comprehensive pass layered on top of the per-step checks from rule 2 - by now nothing should be broken; this is where you make it beautiful. Read **references/verify.md** and follow it strictly (it encodes your crash-safe Chrome DevTools rules). Walk every surface in light AND dark at mobile/tablet/desktop, capture "after" screenshots, diff against the "before", assert with small `evaluate_script` payloads (never an inline snapshot), check console and network (paginated), and check contrast/a11y. Chrome DevTools is the primary engine; when the **Playwright MCP** is available, also walk the key surfaces in **WebKit (Safari/iOS) and Firefox** - this is where the mobile/tablet pass earns its keep, since iOS Safari is WebKit and surfaces engine-specific layout/render breakage Chrome never shows (see references/verify.md). Run the **AI-tells pre-flight** (taste-skill / design-taste-frontend / stitch-design-taste): eyebrow count <= ceil(sections/3); hero fits the initial viewport (headline <= 2 lines, subtext <= 4 lines); no duplicate CTA intent; button text on one line; form contrast WCAG AA; `min-h-[100dvh]` not `h-screen`; em-dash count 0 (also the ASCII rule); and the banned-cliche sweep (no Inter/serif-as-default, no AI-purple, no beige+brass "premium" palette, no 3 equal cards, no centered hero when VARIANCE > 4, no fake numbers/names, no section-number eyebrows) - full list in references/composed-skills.md section G. Then run **/critique** as the judgment gate on every surface: score visual hierarchy, information architecture, emotional resonance, and cognitive load, and run its persona-based passes. /polish and /audit are the *technical* gates (alignment, spacing, a11y, performance, anti-patterns); **/critique is the *UX-and-aesthetic* gate that grades what those cannot.** Feed every critique finding back into the matching Phase 5 action skill (/arrange, /colorize, /animate, /delight, /distill, /clarify, and the rest) and re-verify, looping until the critique score clears a high bar on every surface. Iterate until it is genuinely clean and aesthetic - not "done", but beautiful. Re-confirm no functionality regressed.

### Phase 7 - Handoff

Summarize what changed with before/after screenshots, point to DESIGN.md as the living source of truth, list the asset inventory and where each file lives, and note any follow-ups or ideas parked for later.

## Operating principles

- **Do not cut corners.** Depth and cohesion over speed. If something looks AI-generated (apply the AI Slop Test from /frontend-design), redo it.
- **Cohesion above novelty.** Every surface and asset should feel like one brand. DESIGN.md is the contract.
- **Functionality is sacred** (rule 1). Pretty-but-broken is broken.
- **Verify as you go** (rule 2). After every step, prove in Chrome DevTools that nothing broke before continuing - the makeover advances only through known-good states.
- **Stay in dialogue** (rule 3). Ask, pitch, and confirm throughout.
- **For large platforms**, you may fan surfaces out to parallel subagents (each gets DESIGN.md + the verify protocol + the no-regression rule) to move faster - but keep one consistent direction and verify centrally.
- **Ship complete, never truncated (full-output-enforcement).** Scope-lock the deliverables up front and recount before finishing; never emit placeholder code (`// ...`, `// rest`, bare `...`, "for brevity", skeleton-only); on a token limit, pause cleanly (`[PAUSED - X of Y complete. Send "continue" ...]`) rather than compress. A silently dropped surface or a placeholder is a failed makeover.
- **ASCII only** in everything you write (the user's global no-mojibake rule): use ` - `, `->`, `+/-`, straight quotes; never em dashes, arrows, or smart quotes.

## References

- **references/design-md.md** - theme selection workflow, the designmd.app starting shortlist, the DESIGN.md template, and what to adopt from impeccable.style and the Vercel web-interface-guidelines.
- **references/palette-library.md** - vetted named color schemes (exact hex codes) each paired with a matched background animation and layout inspiration; ready-to-pick palette candidates for Phase 2.
- **references/assets.md** - the full branding/asset matrix with exact sizes, the expanded "things you forgot" menu of extra assets and UI pieces, generation tooling, and placement conventions.
- **references/verify.md** - the crash-safe Chrome DevTools visual-QA loop (your A and B rules), the Playwright cross-engine pass, before/after protocol, and the assertion patterns.
- **references/composed-skills.md** - the full toolbox: every composed skill, what it adds, and exactly when/how makeover uses it, with the harvested default values (dials, premium grammar, theme-kit tokens, AI-tells pre-flight, output discipline).
- [Attribution](references/attribution.md) retains notices from the former bundle.
