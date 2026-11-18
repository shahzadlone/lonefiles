# Theme direction and DESIGN.md

This is the heart of a makeover: pick one aesthetic direction the user loves, write it down, and make every later phase obey it. Do not skip the confirmation gate - the theme is the user's taste to decide, not yours to impose.

## Source material (fetch for freshness when online)

- **impeccable.style** and the impeccable frontend skill - the aesthetic philosophy and anti-AI-slop principles. The /frontend-design skill already encodes most of this; lean on it.
- **designmd.app/library** - a catalog of named, ready-made design directions. Browse it for candidates that fit the project. Each entry has a visual identity you can fetch or screenshot to show the user.
- **references/palette-library.md** - a vetted set of named color schemes (exact hex codes), each paired with a matched background animation and layout-inspiration note. Ready-to-pick palette candidates for Phase 2; map the colors onto the DESIGN.md color roles and wire the suggested motion as the signature.
- **google-labs-code/design.md** (github.com/google-labs-code/design.md) - the DESIGN.md convention this skill writes to. Fetch it if you want the latest canonical structure.
- **Vercel web-interface-guidelines** (raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md) - a sharp checklist of interaction/accessibility/craft rules. Adopt the durable ones into DESIGN.md and the build (keyboard access, focus management, hit targets, reduced motion, no layout shift, content-visibility, etc.).

When offline or to avoid a round-trip, the principles below plus /frontend-design are enough to proceed.

## Theme selection workflow

1. **Understand the project first.** What is it, who uses it, what feeling should it evoke (from the Design Context / `.impeccable.md`). A real-time trading or disaster-detection dashboard wants a different direction than a mango-export storefront.
2. **Build a gallery of 25+ complete visual candidates for broad style exploration** (30 is a useful default), or the count the user requests. Use the bundled palette library and the live design library where available. Include expressive, playful, illustrated, geometric, editorial, retro, light and dark looks that suit the product; avoid offering only subdued corporate palettes. Fill every candidate with actual project content and vary composition, typography, imagery, and visual metaphor, not just color. Serve a filterable thumbnail gallery with individual full previews on localhost; bind to loopback, verify the pages, keep the server running, and share working URLs plus screenshots. A README needs its entire proposed content rendered in a GitHub-like layout. Polished illustrations and recognizable product/provider marks should explain the concept where useful. Names, sentences, swatches, wireframes, isolated banners, and reference-site screenshots do not fulfill this step. Honor an explicitly selected direction, smaller requested count, and maintenance scope; do not reopen settled choices or expand a README task into an entire product build.
3. **Get explicit confirmation after the working visuals are reviewable.** Ask which full candidate the user prefers, using the served previews as the concrete choices. If none lands, iterate on those previews. Never pick the final theme unilaterally. Ask earlier only when a genuinely blocking product constraint is missing, not to collect aesthetic preferences that the candidates can demonstrate. If localhost is unavailable, explain why and provide complete rendered artifacts before asking.
4. **Pin down the specifics** once a direction is chosen: exact palette (light + dark), the display + body font pairing, motion personality (restrained vs lively), and the one memorable signature element that makes it unforgettable.

### A starting shortlist from designmd.app/library

Use these as conversation-starters; match to the project, do not default to them. Mix and remix.

- aurora-boreal-nordica - calm, cool, aurora gradients, nordic restraint
- aurora-ui - soft luminous gradients, modern product feel
- cyberpunk-neon-noir - dark, neon, high-contrast, edgy
- cyberpunk-dark-mode-flow - dark cyber with flowing motion
- hacker-aesthetic-crt-cli - terminal/CRT, monospace done well, retro-tech
- estilo-deep-learning-high-tech - technical, AI/ML, precise and high-tech
- futuristic-ui-glassmorphism - glass and depth (use purposefully, not everywhere)
- portfolio-dev-full-stack - clean developer-portfolio polish
- crypto-exchange-plataforma - dense, data-rich trading UI
- estilo-de-ecossistema-digital - broad digital-ecosystem system look
- manga-instructional-comic - illustrative, narrative, playful
- bento-dados-estruturados - bento-grid structured data layout
- fintech-plataforma-financeira - trustworthy fintech, numbers-forward
- gatsby-art-deco-noir - art-deco geometry, noir elegance

(The library is larger than this - browse it live for more.)

## DESIGN.md template

Write or update `DESIGN.md` at the repo root. If it exists, update sections in place rather than clobbering. Keep it ASCII-only. This is the contract every later phase and every subagent reads from.

```markdown
# DESIGN.md - <Project> Design System

## Overview / Vibe
One paragraph: the chosen direction, the feeling it should evoke, the single
memorable signature element. Name the designmd direction it descends from.

## Brand
- Personality (3 words):
- Voice and tone:
- What it should explicitly NOT look like (anti-references):

## Color
Define in OKLCH. Provide light AND dark. Tint neutrals toward the brand hue.
No pure #000 / #fff.
- Brand / primary:        oklch(...)
- Accent(s):              oklch(...)
- Background (l/d):       light-dark(oklch(...), oklch(...))
- Surface / elevated:
- Text primary/secondary/muted:
- Border / divider:
- Semantic: success / warning / danger / info
- Data-viz series (if charts): a cohesive ordered palette

## Typography
- Display font (+ weights, where loaded from):
- Body font (+ weights):
- Type scale: fluid clamp() steps from caption to display
- Line-height, measure (45-75ch body), letter-spacing rules

## Spacing and layout
- Spacing scale (e.g. 4-based), container widths, grid, radii, breakpoints
- Elevation / shadow tokens

## Motion
- Duration tokens, easing (exponential ease-out; no bounce/elastic)
- Signature moments (page-load reveal, theme transition)
- Reduced-motion behavior

## Components
Per key component: the redesigned look, states (default/hover/focus/active/
disabled/loading/error), and any do/do-not specific to it.

## Imagery and iconography
- Icon family/style, illustration style, photography/texture treatment

## Assets and brand kit
Pointer to the generated logo/favicon/social set and where files live.

## Do / Do not
The short list of rules specific to this brand (beyond the universal anti-slop ones).
```

## What to adopt from the references

- From **impeccable / frontend-design**: bold, intentional aesthetic direction; distinctive type; committed palette with dominant color + sharp accents; varied spatial rhythm; high-impact orchestrated motion; the AI Slop Test as the pass/fail gate.
- From the **Vercel web-interface-guidelines**: full keyboard operability, visible focus, 44px hit targets, optimistic UI, no layout shift, respects reduced motion, accessible forms and labels, fast perceived performance. Bake these into DESIGN.md's Do list so they survive into the build.
