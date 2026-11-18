# Composed skills - the makeover toolbox and how to use each

This is the catalog of every skill `/makeover` orchestrates, grouped by the JOB it does,
with the concrete defaults worth folding in and exactly when/how makeover invokes it.

**Resolution rule:** use the current catalog or the canonical
`~/.agents/skills/<name>/SKILL.md`. Read companion resources relative to that
skill directory. This library shares each dependency once. Optional external
tools degrade gracefully as described in the main skill.

Many of these skills come from the same lineage (the "taste-skill" family, github.com/Leonxlnx/taste-skill):
`taste-skill` is the canonical brain; `design-taste-frontend` is its productized twin;
`gpt-taste`=gpt-tasteskill, `redesign-existing-projects`=redesign-skill, `stitch-design-taste`=stitch-skill,
`full-output-enforcement`=output-skill, `image-to-code`=image-to-code-skill, and `brandkit`/`imagegen-*`
are shared. Treat duplicates as one capability; do not run two that do the same thing.

---

## A. The decision brain - run FIRST, it drives every later phase (Phase 1-2)

| Skill | What it adds | How makeover uses it |
|---|---|---|
| **taste-skill** / **design-taste-frontend** | Brief-inference + the 3 dials + design-system routing + 100+ anti-AI-tells | Phase 1: write a one-line **Design Read** of the brief; set **DESIGN_VARIANCE / MOTION_INTENSITY / VISUAL_DENSITY** (baseline 8 / 6 / 4, adjust to brief). Phase 2: route to an official design system when one fits. Phase 6: run the AI-tells pre-flight. |
| **frontend-design** | Anti-slop principles + Context Gathering Protocol + AI Slop Test | Mandatory prep (already). The taste gate's qualitative half. |
| **teach-impeccable** | Establishes persistent Design Context | Run in prep if no Design Context exists. |
| **redesign-existing-projects** | 13-category audit of an existing codebase + priority fix order, non-destructive | Phase 1 (existing projects only): scan and list debt by category BEFORE redesigning; sequence Phase 5 work by its priority order (font -> color -> states -> layout -> components -> states -> polish). |

**The 3 dials (broadcast to all later phases):** VARIANCE 1=symmetric..10=chaotic; MOTION 1=static..10=cinematic;
DENSITY 1=airy..10=cockpit. Defaults 8/6/4. They gate later rules (e.g. "no centered hero when VARIANCE > 4").

**Design-system routing (taste-skill Sec 2):** Microsoft brief -> Fluent; Google -> Material 3; Shopify -> Polaris;
UK public sector -> GOV.UK Frontend; general SaaS -> shadcn/ui. Reach for the official kit before hand-rolling CSS.

---

## B. Brand + theme direction (Phase 2) and the DESIGN.md

| Skill | What it adds | How makeover uses it |
|---|---|---|
| **brandkit** | Brand-strategy inference + 8 visual-mode paradigms + logo conception | Phase 2: infer category -> audience -> emotional promise -> cultural position -> metaphor BEFORE any color/type. Phase 4: drives the logo system. |
| **ui-ux-pro-max** (external) | 50+ styles, 161 palettes, 57 font pairings | Phase 2: anchor each candidate direction; seed palette + type. Phase 3: OKLCH ramps into /colorize, pairing into /typeset. |
| **stitch-design-taste** | DESIGN.md 9-section structure + atmosphere dials + functional color naming + "NEVER DO" anti-pattern list | Phase 2: write DESIGN.md in its 9-section shape (Visual Theme, Color+Roles, Typography, Components, Hero, Layout, Responsive, Motion, Anti-Patterns). Name every color with hex + role ("Canvas White #F9FAFB - primary background"). |

### Theme kits - selectable named aesthetics (apply ONLY the one the user picks)

These are fixed looks. They are Phase-2 options, never all-on at once. Each carries exact tokens:

- **minimalist-ui** ("Editorial Minimal"): warm monochrome; off-black `#2F3437`/`#111`, card border `1px solid #EAEAEA`,
  radius 8-12px, muted pastels (red `#FDEBEC`/`#9F2F2D`, blue `#E1F3FE`/`#1F6C9F`, green `#EDF3EC`/`#346538`),
  button solid `#111` hover `scale(0.98)`, entry `translateY(12px)+opacity` 600ms `cubic-bezier(0.16,1,0.3,1)`.
  Bans: Inter, Lucide, gradients, heavy shadows, pills on containers, emojis.
- **industrial-brutalist-ui**: ONE substrate per project.
  - *Swiss Print*: bg `#F4F4F0`, text `#050505-#111`, single accent `#E61919`/`#FF2A2A`.
  - *Tactical Telemetry (CRT)*: bg `#0A0A0A-#121212`, text `#EAEAEA`, red accent, optional `#4AF626` on ONE element.
  - Macro-type `clamp(4rem,10vw,15rem)` ls -0.03..-0.06em lh 0.85-0.95 uppercase; data type mono 10-14px ls 0.05-0.1em;
    ZERO border-radius; grid `gap:1px` over contrasting parent for hairlines; CRT scanlines via `repeating-linear-gradient`.
- **soft-skill**: premium, calm, spacious, spring-motion aesthetic (the gentle counterpart to brutalist).
- **high-end-visual-design** archetypes: Vibe (Ethereal Glass / Editorial Luxury / Soft Structuralism) x Layout
  (Asymmetrical Bento / Z-Axis Cascade / Editorial Split) - see section D for its component grammar.

---

## C. Multi-variant generators - complete localhost previews (Phase 2, default)

For broad style exploration, the default is a **25+ option gallery of complete visual candidates served on localhost before asking the user to choose** (30 is a useful default). Use the palette library and live design library, actual
project content, and varied composition, typography, imagery, visual metaphor, and color. Include playful and expressive directions alongside restrained ones. Different engines can add variety; they are a means
to distinct results, not a reason to expand the requested scope. Verify the comparison page and individual full
previews, share their working URLs and screenshots where available, and keep the server running during selection.
Do not replace full previews with palette names, text descriptions, reference images, or isolated banners. Honor
an explicit theme, a narrower maintenance scope, or a requested number of variants. A settled theme does not require another gallery. Apply the chosen direction only after the user selects it.

| Engine | Distinct flavor it brings to a variant |
|---|---|
| **taste-skill** / **design-taste-frontend** | The "default-correct, anti-slop" direction at the chosen dials. |
| **high-end-visual-design** | The "$150k agency" direction: Variance Engine rolls a Vibe x Layout pair. |
| **gpt-taste** | The "Awwwards / motion-forward" direction: Python-seeded RNG forces non-default choices, mandates a `<design_plan>` pre-flight (proves hero is 2-3 lines via `max-w-6xl` + `clamp(3rem,5vw,5.5rem)`, gapless bento via `grid-auto-flow:dense`), GSAP ScrollTrigger motion. STACK NOTE: it prescribes GSAP - only offer it where GSAP fits; otherwise treat as inspiration, not literal. |
| **design-taste-frontend-v1** | The "Creative Arsenal" direction: 30+ advanced patterns + 5 Bento card archetypes + canonical GSAP scroll skeletons (sticky-stack, horizontal-pan). Use as a Phase-5 motion library for high MOTION_INTENSITY / dashboards. |
| a **theme kit** (B) | A committed fixed-aesthetic direction (e.g. "Brutalist Dark"). |

---

## D. Premium execution grammar - Phase 5 defaults

| Skill | Concrete defaults to bake in |
|---|---|
| **high-end-visual-design** | **Double-Bezel card**: outer `bg-black/5 ring-1 ring-black/5 p-1.5 rounded-[2rem]`, inner `shadow-[inset_0_1px_1px_rgba(255,255,255,0.15)] rounded-[calc(2rem-0.375rem)]`. **Button-in-Button CTA**: `rounded-full px-6 py-3` with trailing icon in its own `w-8 h-8 rounded-full bg-black/5 dark:bg-white/10` flush right. Section padding `py-24..py-40`. Motion easing `cubic-bezier(0.32,0.72,0,1)`; reveal `translate-y-16 blur-md opacity-0 -> 0 0 100` 800ms. Blur ONLY on fixed/sticky (never scrolling - GPU). |
| **imagegen-frontend-web** | **Anti-default hero**: list 8 alternatives before defaulting to left-text/right-image (centered-over-bg, bottom-left, bottom-right, top-left lead, stacked center, image-as-canvas, off-grid, mini-minimalist). **Per-section rhythm**: vary composition anchor + background mode + CTA style each section; NEVER repeat the same anchor twice in a row. Default section packs: 4 (hero/features/proof/CTA), 8, 12. Run its 20+ clarity checks. |
| the action skills | `/arrange /typeset /colorize /animate /overdrive /delight /bolder /distill /quieter /harden /adapt /optimize`, then `/normalize` + `/extract`, then `/polish` + `/audit`. (See SKILL.md Phase 5.) |

---

## E. Image-first pipeline - optional, for visual-quality-critical surfaces (Phase 5)

| Skill | What it adds | How makeover uses it |
|---|---|---|
| **image-to-code** | Mandatory image-first discipline: generate reference image -> extract 30+ dimensions -> implement to match; **fresh-regenerate, never crop**; anti-drift (coded result must still look like the reference); strip micro-UI clutter (fake pills/version-footers/jargon). | Phase 5 option when a surface's look matters: generate a per-section reference, deep-extract type/spacing/color/components, build to match, verify no drift. |
| **imagegen-frontend-web** | Per-section website comps (see D). | Generate the reference comps the above analyzes. |

Image-gen depends on an available image-generation capability in the environment; if none, skip the
image-first path and design directly against DESIGN.md (degrade gracefully).

---

## F. Mobile app screens - Phase 5b (app targets only)

| Skill | What it adds | How makeover uses it |
|---|---|---|
| **imagegen-frontend-mobile** | Platform mode (iOS / Android / cross-platform), **Design Bible lock** (21 dims kept constant across screens), category bias templates (fintech/health/productivity/social/commerce/wellness), logical screen-flow check, fresh-regen-not-crop. | If the makeover target includes app screens, add **Phase 5b**: pick platform mode -> lock the Design Bible -> select the category template -> generate the screen flow -> anti-tells check -> implement. Do NOT treat mobile as shrunk web. |

---

## G. Verify + gates (Phase 6)

- **/critique** - UX-and-aesthetic judgment gate (hierarchy, IA, emotional resonance, cognitive load, personas).
- **/audit** + **/polish** - technical gates (a11y, perf, alignment, anti-patterns).
- **AI-tells pre-flight** (from taste-skill / design-taste-frontend / stitch-design-taste) - mechanical, repeatable:
  eyebrow count <= ceil(sections/3); hero fits initial viewport (headline <= 2 lines, subtext <= 4 lines/20 words, CTAs visible, `pt-24` cap);
  no duplicate CTA intent; button text fits one line; form contrast WCAG AA; `min-h-[100dvh]` not `h-screen`;
  banned: Inter-as-default, serif-as-default, AI-purple, beige+brass "premium" palette, 3 equal cards, centered hero when VARIANCE>4,
  fake numbers/names, "Elevate/Seamless" cliches, section-number eyebrows (`00 / INDEX`), em-dashes (ALSO our ASCII rule -> count must be 0).
- **Chrome DevTools MCP** (primary) + **Playwright MCP** (WebKit/Safari/iOS + Firefox). See references/verify.md.

---

## H. Global output discipline - ALL phases

- **full-output-enforcement**: **scope-lock** (count the distinct deliverables in the request, recount before finishing, fill any shortfall);
  **ban placeholders** (no `// ...`, `// rest of code`, `// TODO`, bare `...`, "for brevity", "the rest follows the same pattern", skeleton-only output);
  **token-limit = clean pause**, never compress: write to a clean boundary then `[PAUSED - X of Y complete. Send "continue" to resume from: <next>]`.
  A makeover that silently drops a surface or ships placeholder code has failed.

---

## I. Research reference

- `~/.agents/skills/design-taste-frontend/research/laziness/` - root causes of why AI-generated design looks generic, and remediation
  (reference prompts, parameter tuning, pattern library). Read it when you need to justify or deepen an anti-slop decision.

---

## Quick map: skill -> phase -> role

| Skill | Phase(s) | Role |
|---|---|---|
| taste-skill / design-taste-frontend | 1, 2, 6 | core brain (dials, routing, AI-tells) |
| frontend-design, teach-impeccable | prep | core |
| redesign-existing-projects | 1, 5 | core (existing projects) |
| brandkit | 2, 4 | core enrichment |
| ui-ux-pro-max | 2, 3, 5 | external knowledge base |
| stitch-design-taste | 2 | core (DESIGN.md structure) |
| minimalist-ui / industrial-brutalist-ui / soft-skill | 2 | selectable theme kit |
| high-end-visual-design | 2, 5 | core grammar + variant archetypes |
| gpt-taste | 2 | variant generator (GSAP-gated) |
| design-taste-frontend-v1 | 5 | motion library (high MOTION) |
| imagegen-frontend-web | 5 | core composition discipline |
| image-to-code | 5 | image-first option |
| imagegen-frontend-mobile | 5b | mobile (app targets) |
| action skills (arrange..extract) | 3, 5 | core tools |
| nextjs-animate / react-view-transitions | 5 | React/Next only |
| shadcn MCP | 5 | React/Next + Tailwind only |
| critique / audit / polish | 6 | gates |
| chrome-devtools / playwright MCP | 1, 6 | verify (web only) |
| full-output-enforcement | all | output discipline |
