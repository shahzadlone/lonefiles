# Branding and asset matrix

Generate a cohesive, HD brand kit. SVG-first for anything vector (logos, icons), high-resolution raster for raster. Every asset obeys DESIGN.md. Provide light and dark variants wherever an asset sits on a surface whose background can change. Keep filenames ASCII and kebab-case.

## Logo system

- **Icon mark** (standalone glyph) and **wordmark** (the name set in the brand type).
- **Lockups**: horizontal (icon + wordmark side by side) and stacked (icon over wordmark).
- **Color variants**: full-color, monochrome black, monochrome white, and a single-color brand version.
- **Theme variants**: a light-background version and a dark-background version (do not just invert - tune it).
- **Formats**: master SVG, plus PNG exports at @1x/@2x/@3x for each variant. Define clearspace (minimum padding) and a minimum size.
- Store under something like `assets/brand/logo/` (or the project's convention, e.g. `public/`).

## Favicon and app-icon set

| File | Size | Notes |
|------|------|-------|
| favicon.svg | scalable | modern browsers; embed a `prefers-color-scheme` swap if the mark needs it |
| favicon.ico | 16/32/48 multi | legacy fallback |
| apple-touch-icon.png | 180x180 | iOS home screen; opaque background, safe padding |
| icon-192.png | 192x192 | PWA |
| icon-512.png | 512x512 | PWA |
| maskable-512.png | 512x512 | Android adaptive; keep content in the safe circle |
| safari-pinned-tab.svg | scalable | monochrome mask |
| mstile-150x150.png | 150x150 | Windows tile (+ browserconfig.xml) |
| site.webmanifest | - | name, theme_color, background_color, icons array |

Wire `<link rel="icon">`, apple-touch, manifest, and the `theme-color` meta (one per scheme) into the document head.

## Share / Open Graph images

| Asset | Size | Notes |
|-------|------|-------|
| og-image.png | 1200x630 | default link preview; keep text in the centered safe area |
| twitter-card.png | 1200x630 | summary_large_image; can reuse OG |
| per-page OG (optional) | 1200x630 | article/product/profile variants where it helps |

Wire `og:*` and `twitter:*` meta tags.

## Social profile + banner matrix

Provide each profile image as **square AND rounded (circular-masked)** in HD, since platforms crop differently. Source masters at 1000x1000+ so every downscale is crisp.

| Platform | Profile (square master) | Banner / cover |
|----------|------------------------|----------------|
| GitHub | 1000x1000 (org/user avatar) | repo social preview 1280x640 (<1MB) |
| X / Twitter | 400x400 min (shown circular) | header 1500x500 |
| Facebook | 1080x1080 master (shown circular) | cover 1640x856 (safe ~820x312) |
| LinkedIn | company logo 300x300 | page cover 1128x191; personal banner 1584x396 |
| Discord | server icon 512x512 | invite splash / banner 960x540 |
| YouTube | channel icon 800x800 | banner 2048x1152 (safe area 1235x338) |
| Instagram | 320x320 (master 1080x1080) | - |

Generate rounded variants by applying a circular mask to the square master. Keep the mark inside a safe inset so circular crops never clip it.

## Animated brand assets

Introduce motion if there is none; keep it purposeful (DESIGN.md motion rules - exponential ease-out, no bounce, respect reduced motion).

- **Animated logo**: SVG SMIL/CSS or Lottie for in-app; GIF/WebM for places that cannot run vector (README, social).
- **Loaders / spinners / skeletons** that match the brand.
- **Live / moving widgets** where they add real value: status pulses, presence dots, real-time tickers, meaningful sparklines/mini-charts, progress and streaming indicators. (Especially relevant to real-time / trading / monitoring projects - tie these to actual data, never decorative.)
- **Formats**: prefer Lottie/SVG in-app (crisp, light); export GIF or, better, WebM/MP4 for demos and social. Provide a static poster fallback.

## Expanded menu - things easy to forget (pitch these proactively)

The user asked to be reminded of extra assets and UI pieces beyond the obvious. Skim this each makeover and surface the ones that fit, asking before any that widen scope.

### More brand / media assets
- Illustrated **empty states**, **404 / 500** pages, and error illustrations.
- **Onboarding / spot illustrations**, a custom **icon family**, and a consistent illustration style.
- **Background system**: subtle gradients/mesh, grain/noise texture, brand patterns.
- **Data-viz theme**: an ordered chart color series, axis/grid/tooltip styling (critical for dashboards/trading/analytics).
- **Splash / loading screen**, app-launch screen, PWA splash images.
- **Notification / badge icons**, status icons.
- **Social content templates**: announcement card, changelog/"what's new" card, quote card, feature card - sized per platform.
- **Device-framed marketing shots**: screenshots in browser/phone frames; brand-framed **demo GIFs/WebM** of real flows.
- **README / repo kit**: hero banner, badges/shields, an animated terminal demo (vhs / svg-term / asciinema) for CLI projects.
- **Email assets**: header, signature, transactional template styling.
- **Watermark** for shared screenshots; a **brand QR code**; optionally **pitch-deck / slide** theme, business card, letterhead, sticker sheet, simple merch mockups.
- **OG variants per content type**, animated favicon (rare - use sparingly), Apple touch startup images.

### More UI / UX upgrades
- **Command palette** (Cmd/Ctrl+K) with fuzzy actions.
- **Theme switcher** (light/dark/system) with a smooth **View Transitions** crossfade.
- **Keyboard shortcuts** + discoverable hints; full keyboard operability and visible focus.
- **Skeleton loaders / shimmer** instead of spinners; **optimistic UI**.
- **Scroll-driven** reveals and a scroll progress indicator; **page transitions** (View Transitions API).
- **Micro-interactions** on hover/focus/press; tasteful **celebration moments** (sparingly).
- Complete **empty / loading / error / success** states on every surface (use /onboard, /harden, /clarify).
- **Onboarding tour / coachmarks**, contextual tooltips.
- **Density modes** (comfortable/compact), optional **accent-color personalization**.
- **Search** with instant results; **breadcrumbs / wayfinding**; **contextual menus**; drag-and-drop affordances.
- **Marketing surfaces**: hero, social proof, pricing table, testimonials, FAQ, CTA, footer.
- **Accessibility**: skip links, reduced-motion paths, high-contrast support, AA+ contrast, 44px hit targets.
- **Responsiveness**: container queries, fluid type, real mobile adaptation (adapt, do not amputate).
- **Print stylesheet**; **i18n / RTL** readiness and overflow handling.

## Generating and optimizing assets

- **Vector**: author SVG directly (cleanest, smallest, themeable). Optimize with `svgo`.
- **Raster from vector**: rasterize SVG with `resvg`/`rsvg-convert`/`sharp`; resize/crop with `sharp` or ImageMagick. Apply circular masks for rounded profile variants. Compress PNG with `oxipng`/`pngquant`, JPEG/WebP/AVIF with `sharp`.
- **Motion**: export Lottie from source, or render WebM/MP4 with `ffmpeg`; build high-quality GIFs with `gifski` (or `ffmpeg` + palette). Always provide a static poster.
- Generate @2x/@3x for raster UI assets; prefer SVG to avoid the problem entirely.
- Keep file sizes honest: social previews under platform caps, OG under ~8MB (aim far lower), repo social preview under 1MB.

## Placement and consolidation

Consolidate everything you generate under a single **`assets/`** directory at the project root - one harmonious home, not files scattered across the repo. This keeps the brand kit discoverable and maintainable.

### Survey before you write

First inspect what the project (and any existing `assets/`) already contains. If an `assets/` directory already exists, integrate into it: match its existing structure and naming conventions rather than imposing a conflicting one. "Harmonious" means consistent with what is already there, not a second parallel system next to it.

### Never overwrite existing assets

Before writing any file, check whether something already lives at that path. Do NOT overwrite existing assets - they may still be referenced elsewhere, and a silent loss is the same class of mistake as losing functionality (skill rule 1). If a new asset would collide with an existing one:

- prefer a distinct, descriptive name, or place the new makeover set in a clearly named subtree; and/or
- preserve the old file by moving it into `assets/archive/<date-or-old>/` before introducing the replacement; and
- when it is genuinely ambiguous which should win, ask the user rather than deciding silently.

### A harmonious structure

Organize by purpose. Use this as the default tree, but adapt to the project's existing layout if it already has one:

```
assets/
  brand/
    logo/          # svg masters + png @1x/@2x/@3x, light/dark, lockups
    favicon/       # favicon.svg/.ico, apple-touch, 192/512, maskable, mask icon, manifest source
    social/        # per-platform profile (square + rounded) and banners/covers
    og/            # open graph / twitter share images
  icons/           # custom icon family
  illustrations/   # empty states, 404/500, onboarding, spot art
  backgrounds/     # gradients, mesh, noise/grain, patterns
  motion/          # lottie json, animated svg, gif/webm demos + static posters
  fonts/           # self-hosted font files (if any)
  data-viz/        # chart palette swatches / theme tokens (if used)
```

Keep a short `<project>/assets/README.md` (or a section in DESIGN.md) noting what lives where, so the structure stays legible as it grows.

### Reconcile with framework-served paths

Some files must be served from a fixed location to function (favicons, manifest, and OG images at the site root or `public/`; the repo social preview under `.github/`). Keep the organized master in `assets/` as the single source of truth, then place - or copy/symlink - the required export at the served path and wire it up. Do not let that requirement fragment the brand kit back into scattered files.

### Wire it in

Update the document head, the web manifest, and any theme config so the new assets are actually referenced - generating files without referencing them is a half-done job.
