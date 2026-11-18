# Palette library - vetted color schemes with matched motion

A curated set of real, named website color schemes (exact hex codes), each paired
with a suggested background animation and a one-line design-inspiration note. Use
these in Phase 2 to build complete visual candidates, serve their previews on
localhost, let the user choose, then map colors onto DESIGN.md's roles (canvas / ink /
primary / accent / semantic) and wire the suggested motion as the signature.

Use palettes to build complete localhost previews before asking for a choice; do not present swatches or descriptions as a substitute for the full look. Honor the user's requested number of candidates and use the library's playful and high-color directions when restrained defaults miss the brief.

ASCII-only. Each palette lists colors as `#HEX` with a role hint. "Animation" is
the background/signature motion that fits that scheme; "Inspiration" is the layout
character to borrow (not copy).

Rendering note: all the animations below are cheap Canvas 2D loops (drifting
radial-gradient blobs, layered sine waves, rotating rays + breathing glow,
hex-grid cell pulses, RGB-split glitch slices, twinkling sparkles, rising geo
confetti, drifting dot/line grids). Only animate the visible surface; honor
`prefers-reduced-motion` (draw one static frame).

---

## Cool / trustworthy

### Better Energy (teal + warm accents)
Colors: `#11ABC1` teal (primary), `#DF3062` pink, `#F5B935` amber, `#4BAC3F` green.
Animation: the four colors as soft drifting light-blobs behind a clean split layout.
Inspiration: full-bleed photo half + solid-color panel half; giant section numeral; white text on teal.

### Awink (graphite + web-blue + indigo)
Colors: `#212221` graphite, `#1181B2` blue (primary), `#DDEDF4` pale blue, `#44449B` indigo.
Animation: blue + indigo blobs drifting behind hard-edged panels.
Inspiration: three hard vertical panels (black / blue / white); oversized watermark letterform; big bold headings.

### Kaloya Blues (7-shade monotone blue)
Colors: `#150734` `#0F2557` `#28559A` `#3778C2` `#4B9FE1` `#63BCE5` `#7ED5EA` (indigo-black -> pale cyan). Use ALL seven.
Animation: seven layered blue sine-waves flowing slowly (light to dark).
Inspiration: monotone hero built from soft overlapping blue wave gradients; minimal type.

### Fintech-style navy + green
(see the fintech direction) `#0A1220` navy, `#10A05F` growth-green.
Animation: quiet plotted grid + a subtle rising line.
Inspiration: numbers-forward, tabular numerals, credible and calm.

## Warm / craft / luxury

### Novecento (noir + one warm orange)
Colors: `#191919` noir, `#FAB162` warm orange.
Animation: soft orange glow that breathes + fine rotating rays (atelier).
Inspiration: dark craft site; warm-orange serif display; photo card carousel; thin underline accents.

### ORKEN (orange + white + charcoal)
Colors: `#FF6B01` orange (primary), `#FFFFFF` white, `#353535` charcoal.
Animation: bold orange light sweeping over charcoal.
Inspiration: high-contrast cinematic key-art; brush/graffiti logotype; ruthless three-color contrast.

### Tappezzeria warm serif (see Novecento)
Pairs a single warm accent with near-black for an artisanal, hand-made feel.

## Editorial / minimal

### Gabrielle (Editorial Minimal + bright red)
Colors: `#E8EAE3` light gray, `#373833` off-black, `#FA2742` bright red.
Animation: barely-there drifting dot field; the red is the only pop.
Inspiration: gray-white-bright editorial; giant serif letterform in the accent color; B/W photo; magazine layout. (A variation of Editorial Minimal.)

### Deduxer (gray + purple, classic)
Colors: `#F2F2F2` light gray, `#A5A5A5` gray, `#6552D0` purple, near-black ink.
Animation: soft twinkling sparkles / faint connector lines (constellation).
Inspiration: timeless black-and-gray minimal; big clean grotesk headline; 3D render subject; pill nav.

## Bold / high-color

### Igor (black + white + yellow)
Colors: `#000000` black, `#FEFEFE` white, `#FDEE30` electric yellow.
Animation: fine perspective rays converging (yellow on black / ink on white).
Inspiration: architectural dark-photo hero; thin yellow line motifs; outlined nav; rounded techy logo.

### Pittori di Cinema (yellow + black)
Colors: `#FDD935` yellow, `#000000` black.
Animation: subtle black dot grid drifting on yellow.
Inspiration: full-bleed yellow; heavy condensed/grunge black display type; corner labels. High-color minimalism.

### Pixel Pantry (purple + teal)
Colors: `#9E15BF` purple (primary), `#4AC6D2` teal.
Animation: purple + teal blobs slowly blending.
Inspiration: white space; bold dark heading; single vivid purple CTA; teal accent; scroll cue.

## Playful / social

### We (Heart) UX (pale blue + pinks)
Colors: `#E1F2F7` pale blue, `#EF0D50` pink-red (primary), `#EB3A70` pink, `#E5BACE` pale pink.
Animation: pink geometric confetti (diamonds/triangles) rising across the pale-blue field.
Inspiration: calm pale-blue canvas; low-poly pink art; funky geo shapes; trendy and fun.

### Croing / TikTok (black + cyan + red)
Colors: `#000000` black, `#74F0ED` cyan, `#EA445A` red-pink.
Animation: cyan + red RGB-split glitch slices jittering behind big outlined type.
Inspiration: black bg; outlined + glitch macro headline; pill CTA with icon; vertical "scroll to discover" label. Reads young / viral.

## Rich accent systems

### Distinction (noir base + rainbow accents)  [featured - full spec]
Colors (exact):
- Canvas `#0A0A0A`, surface `#181818`, surface-2 `#212121`, ink `#F2F2F2`, muted `#8A8A8A`, border `#242424`.
- Primary teal `#2CCCC3`; accents yellow `#FACD3D`, purple `#5626C4`, magenta `#E60576`.
- Light theme: canvas `#F5F5F4`, surface `#FFFFFF`, ink `#141414`, border `#E4E4E2`, teal darkened to `#0E9B93` for AA text.
Animation: **honeycomb hex-grid** where cells softly light up in the four accents and fade (see exact recipe below).
Inspiration: all-black base; hex texture; grotesk + serif-italic headline with colored underlines. Assign one accent per tool/content category so users learn the section by color.

### Atlanta Brewing (red + cream + navy + accents)
Colors: `#E40C2B` red (primary), `#1D1D2C` navy, `#F7F4E9` cream, `#3CBCC3` teal, `#EBA63F` amber, `#438945` green.
Animation: the four product colors drifting as warm light over cream.
Inspiration: cream + deep-navy base; dominant red; product/category panels in primary colors; retro-athletic script + badges.

---

## How to apply (Phase 2 -> 3)

1. For broad exploration, build a gallery of 25+ complete visual candidates (30 is a useful default), or the count the user requests. Use actual project content, typography, imagery, and composition; include expressive and playful options. Serve and verify the full looks on localhost, then ask the user to pick. Reuse an explicitly selected theme for narrower work.
2. Map the chosen scheme onto DESIGN.md color roles: pick the darkest for ink, lightest for canvas, the lead hue for primary, the rest for accents/semantic. Tint neutrals toward the primary.
3. Derive a dark theme: deepen the canvas to a tinted near-black, lift the primary/accents ~10-15% for glow, keep contrast AA.
4. Wire the suggested animation as the signature background (Canvas 2D, reduced-motion safe).
5. Two schemes combine well: use one as base identity and borrow a second's accent (e.g. Editorial base + one bright pop, or Deco/atelier base + a jewel primary).

---

## Animation recipes (exact) - Canvas 2D, reduced-motion safe

All render into a canvas sized to the surface (DPR-scaled). `time` is seconds. Draw one
static frame when `prefers-reduced-motion: reduce`. Colors below are the exact hex used.

### hex-grid  (Distinction signature)
Honeycomb of flat-top hexagons; a few cells pulse in the accent colors.
- Cell radius `s = 30`, `h = s*sqrt(3)`; columns step `1.5*s`, rows step `h`, odd columns offset `+h/2`.
- Stroke every hexagon: dark theme `rgba(255,255,255,0.09)`, light `rgba(0,0,0,0.06)`, 1px.
- Fill pulse: `p = sin(time*0.6 + cellIndex*1.7)`; if `p > 0.8`, fill with accent
  `colors[cellIndex % 4]` at alpha `(p-0.8)/0.2 * 0.55`.
- **Accent cycle (exact):** `["#2CCCC3","#FACD3D","#5626C4","#E60576"]` (teal, yellow, purple, magenta).
- **Labelled cells (format names):** ANY cell can surface a name at its own pulse peak - when its
  `pulse = sin(time*0.6 + idx*1.7)` exceeds `0.93`, draw a supported file-format name centered in ink
  (`#F2F2F2` dark / `#141414` light), `700 10px` sans, uppercase, at **low opacity**
  `alpha = (light?0.16:0.22) * ((pulse-0.93)/0.07)`. Because each cell peaks at a different time, names
  fade in and out anywhere across the grid (not a fixed subset), and the low alpha keeps them as faint
  texture rather than a distraction. Format pool (rotate by `idx*13 % len`):
  `["PDF","JPG","PNG","HEIC","WEBP","MP4","GIF","SVG","DOCX","MP3","AVIF","TIFF","MOV","EPUB","XLSX","PPTX","WEBM","HTML"]`.
  Reuse the idea for any brand: swap the format pool for the product's key terms.

### glitch  (TikTok / Croing)
RGB-split horizontal slices behind big type. Cyan `#74F0ED`, red-pink `#EA445A`, base black `#000000`.
- 8 bands; each frame offset `dx = sin(time*3 + i*2)*12`; draw cyan rect at `+dx`, red rect just below at `-dx`,
  alpha 0.13 dark / 0.06 light.

### sparkle  (Deduxer)
Twinkling 4-point stars in the accent (purple `#6552D0` / dark `#8574E6`).
- Per particle: `tw = (sin(time*1.4 + phase*3)+1)/2`; size `(1.4 + r)*tw`; alpha `0.7*tw` dark / `0.5*tw` light.

### atelier  (Novecento; also the Deco x Editorial family)
Breathing radial glow + fine rotating rays. Novecento ray/glow `#FAB162` (dark) / ray `#E0913C` glow `#FAB162` (light).
- Glow: radial gradient at center, radius `max(W,H)*(0.55 + 0.05*sin(time*0.4))`, alpha 0.22 dark / 0.12 light.
- Rays: 40 lines from inner r=44 outward, rotate `time*0.02`, alpha 0.13 dark / 0.08 light.

### blobs  (Better Energy, Awink, Pixel Pantry, Atlanta, ORKEN, and the "satisfying" family)
N drifting radial-gradient blobs, one per stop color. Blob i center
`(0.5 + 0.34*sin(time*0.18+i*2))*W, (0.42 + 0.26*cos(time*0.15+i*1.7))*H`, radius `max(W,H)*0.55`,
global alpha 0.5 light / 0.42 dark. Stops per palette:
- Better Energy `["#11ABC1","#DF3062","#F5B935","#4BAC3F"]`; Pixel Pantry `["#9E15BF","#4AC6D2"]`;
  Atlanta `["#E40C2B","#3CBCC3","#EBA63F","#438945"]`; ORKEN `["#FF6B01","#FF9A4D","#353535"]`.

### waves  (Kaloya Blues - uses all 7)
3+ layered sine bands filled to the bottom, alpha ~0.15. For Kaloya use all seven blues as band colors:
`["#150734","#0F2557","#28559A","#3778C2","#4B9FE1","#63BCE5","#7ED5EA"]`.

### rise  (We Heart UX - geo confetti; Spring - reward)
Particles rising with a slight horizontal sway, fading near top/bottom. We-Heart-UX colors
primary `#EF0D50` + accent `#EB3A70` on canvas `#E1F2F7`.

### rays  (Igor - perspective lines)
Radiating lines from a top-center origin, slow rotation. Igor: dark theme rays `#FDEE30` on `#0A0A0A`;
light theme rays `#1A1A1A` on `#FAFAF5`.

### dots / grid  (Editorial, Pittori, Blueprint, Fintech)
Faint drifting dot field or hairline grid in the ink/primary color. Pittori: black `#0A0A0A` dots on
yellow `#FDD935`. Blueprint/Fintech add a slow sine "plot line" over the grid.

### chips  (Kinetic, Neobrutalism)
File-format label chips ("PDF","HEIC","MP4",...) drifting up with parallax, tinted in two brand colors.
