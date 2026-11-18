# Leview viewer design

The generated viewer is a focused internal review desk, not a generic dashboard. Keep its visual
language consistent when changing `scripts/leview.py`.

When several PR packages are reviewed together, the aggregate desk is the navigation layer, not a
replacement for any package. Keep each package's exact evidence and copy controls intact, and make
the aggregate page useful before a user opens a detail page.

## Direction

- Concept: editorial redline desk on warm technical paper.
- Mood: rigorous, calm, precise, and a little tactile.
- Composition: sticky utility masthead, narrow review index, oversized report title, and gapless
  comment surfaces.
- Density: compact navigation and evidence metadata; generous space around findings.
- Motion: one restrained entrance and short copy feedback only. Respect reduced motion.

## Tokens

- Light canvas: `#e8eae3`; paper: `#f6f5ef`; ink: `#292a27`.
- Dark canvas: `#191a18`; paper: `#222320`; ink: `#f0efe8`.
- Redline accent: `#c4122c` light and `#ff6d80` dark. These retain WCAG AA contrast for
  small accent text on the canvas and paper surfaces.
- Collaborative accent: `#1d665d` light and `#79cbbb` dark.
- Display stack: Charter, Iowan Old Style, Palatino; body stack: Avenir Next, Gill Sans, Trebuchet;
  code stack: Berkeley Mono, Cascadia Code, SFMono, Consolas.

Use system-resident stacks so every report remains offline and self-contained. Do not introduce
external fonts, JavaScript, images, icon kits, blended color gradients used as decoration, floating
card grids, or generic product-dashboard chrome. CSS gradients may draw one-pixel redline/paper
rules; they must not become glossy color effects. Emit an explicit data-URI favicon so a fresh
browser does not request `/favicon.ico` or log a missing-resource error.

## Interaction contract

- A skip-to-report link is hidden visually until keyboard focus, then becomes clearly visible.
- Schema-7 Casual is the default; All styles, Direct, and Question remain one click away.
  Schema-6 pages retain the original side-by-side default.
- Every variant has its own copy button and copies the exact Markdown source, including backticks.
- If both clipboard APIs fail, reveal and select the exact raw Markdown in an accessible manual-copy
  dialog; never tell the user to select a rendered preview that omits literal backticks.
- Copy-all actions include location headings with the inline `BASE`/`HEAD` side so the result remains
  attributable; review-level findings remain clearly distinct.
- Search covers every available variant, title, location, and evidence; filters include every
  phrasing label, including `casual_label` in schema 7.
  Omit scope groups with no visible findings and show an explicit no-filter-results state when no
  finding matches the current query/filters.
- Search placeholder text uses the opaque muted token and retains at least 4.5:1 contrast against
  the paper token in both light and dark themes.
- Finding metadata shows the canonical verification state and retained evidence record without
  replacing the evidence-status disclosure inside each copy-ready comment.
- Every complete inline finding shows a self-contained pinned code preview: the exact review-side
  commit's anchor line plus one available line before and after it, with original line numbers. Keep
  the anchor visually highlighted and expose the full 40-character SHA, path, side, and line range so
  a reviewer can map the snapshot to a later-moving PR. This context is visual-only and must never
  be added to the copy-ready Markdown. Drafts without a 40-character commit pin may omit the preview.
- HTML and generated Markdown expose the same ordered verification commands, evidence record, and
  supplemental artifact links. Long commands and artifact names wrap on narrow screens without
  changing the exact copied comment source.
- Generated Markdown backslash-escapes every ASCII punctuation character in evidence record and
  artifact link labels while preserving their displayed text. Inputs are canonical forward-slash
  review-relative paths; percent-encode and confine each destination independently.
- A finding-free review shows an intentional empty state, returns empty copy-all sources, and
  disables copy-all controls instead of presenting a blank report or copying a newline.
- Theme preference is best-effort and must not break the viewer when browser storage is unavailable.
- Reject raw HTML tags/comments outside code spans/fences and unmatched Markdown backtick
  delimiters before rendering; do not attempt browser-side recovery of malformed review Markdown.
- Render the shared parser's adjacent inline links with supported titles,
  full/collapsed/shortcut references backed by exact single-line definitions with optional supported
  titles, and HTTP(S) angle autolinks. Validate every definition destination, use active targets for
  parity, and reject duplicate definitions after trimming, whitespace-collapsing, and case-folding
  their labels. Inline/reference display labels must be single-line and visibly nonempty under the
  same supported renderer; reject CR/LF, renderer-empty labels, and empty-label definition-shaped
  lines. Reject empty/whitespace/relative/non-HTTP(S), malformed/unconsumed, and next-line
  destinations before rendering. The renderer is also the sole source for substantive/disclosure,
  canonical `None.`, and verdict-coherence checks. Code/escaped syntax stays literal; generated
  relative links remain confined to validated evidence.
- The viewer remains usable by keyboard at narrow mobile widths, in dark mode, with reduced motion,
  and when printed to PDF. Label the print control as a full-review export: print intentionally
  ignores active search, filters, and tone view so every finding and every available variant appear, expands
  evidence disclosures that were closed, and afterward recloses only those disclosures.
- Leview's Python tooling requires Python 3.10 or newer and secure POSIX descriptor-relative/no-follow
  primitives. The local server binds `127.0.0.1:0`. First import lexically opens the absolute review root
  component-by-component, no-follow from the filesystem root, and retains and rechecks every binding
  in one private startup anchor until interpreter exit. Reload or re-execution raises a fail-closed
  `RuntimeError` before any module or anchor mutation and requires a new process; the anchor is never
  replaced or retired in-process. Before socket initialization, each constructed `ReviewServer`
  privately owns one duplicate root descriptor and captures bounded, stable index bytes and
  metadata. One outer owning `try/finally` closes the socket and descriptor on every
  post-construction exit. Root viewer requests use that immutable snapshot; other requests duplicate
  from the same owner, and attached handlers without the relevant accessor fail closed. Every
  successful descriptor open/dup establishes ownership before fallible identity/`fstat` work and
  closes on abnormal exit. Traversal, directory-index replacement, raw-FD/file-object transfer, and
  returned-source handoff retain one deduplicated owner; cleanup attempts every distinct close
  without masking an initiating `BaseException`. Recheck bindings, traverse no-follow, and fail closed. The
  server requires `dir_fd`, `O_DIRECTORY`, `O_NOFOLLOW`, and `O_NONBLOCK` and fails closed when they
  are unavailable, including on Windows.

## Conversations and replies

Use `references/conversation-desk.md` for the data and research contract. The generated PR page
includes a first-class `#author-replies` section when `author-replies.json` is manifested. Match the
warm paper, serif headings, red/teal roles, and compact source metadata of the review. Put the
recorded thread beside the recommendation/evidence; stack these on narrow screens. Preserve full
original quotations and authorship. Copy reply copies only the exact recommended Markdown.
Provide separate conversation search/status filters, visible capture date and checked SHA,
per-thread anchors, original comment links, explicit no-reply states, and print-all behavior.
Header/rail and aggregate card links must open HTML conversations, never a Markdown-only page.
Conversation schema 2 shows execution state/reason and an expandable command list linked to the
retained output record. Visibly distinguish an exercised behavior from an execution blocker or a
non-behavioral exception; copy text must retain any limitation that changes its conclusion.

## Aggregate desk behavior

Use `scripts/leview_multi.py` for a multi-PR review. It reads only already validated per-PR
`review.json` files, derives stack order from matching exact base/head SHAs (with stable input-order
ties), and writes `lreview/index.html`, `lreview/aggregate.json`, and a hardened root `server.py`.
The command must never merge source diffs into one synthetic review or overwrite a package artifact.

- Lead with totals for PRs, validated issues, copy-ready comments, and verdicts.
- Show the inferred stack as an arrowed breadcrumb, with each node linking to its package and each
  card exposing short base/head SHAs and branch refs for orientation.
- Provide search across PR number, title, branch, summary, and behavior, plus verdict filtering;
  keyboard `/`, an explicit zero-results state, visible focus, and a no-JavaScript-readable card list.
- Use the package's same warm paper/redline visual language, not a separate dashboard aesthetic.
  Keep the landing page responsive, dark-mode aware, print-safe, reduced-motion friendly, and free of
  network fonts or runtime requests.
- Nested package `index.html` routes served by the aggregate root are HTML; all evidence, source
  diffs, manifests, and Markdown remain inert text. The aggregate server must retain the same
  loopback, no-follow, descriptor-anchored path and Host-header protections as a package server.
- Add a manifest link and clear per-card links to the complete package. Do not hide a request-change
  verdict behind aggregate filtering, and do not make the aggregate page the only place where a
  finding can be copied.

## Verification gate

After a renderer change, rebuild a realistic long review and verify:

1. HTML structure and JavaScript syntax.
2. Copy fidelity for backticks, adjacent inline links and supported titles, full/collapsed/shortcut
   references, HTTP(S) angle autolinks, angle brackets, and a long multiline comment. Confirm the
   same active targets are validated, parity-counted, and rendered; malformed and duplicate
   normalized definitions fail.
3. All/Direct/Question/Casual modes (Both/Direct/Question for schema 6), search, filters, theme, and clipboard fallback. Confirm empty scope
   groups disappear and zero matches show the explicit no-results state. In print preview, confirm
   the full-review export includes filtered findings, every available tone variant, and closed evidence, then
   restores the prior evidence disclosure state.
4. Desktop, mobile, dark mode, skip-link/focus visibility, contrast, overflow, and reduced motion in
   a real browser when browser tooling is available.
5. No network requests, including an implicit `/favicon.ico` request, and no executable
   interpolation of review text.
6. For a complete inline finding, confirm the generated HTML contains the pinned path, BASE/HEAD
   side, full SHA, numbered anchor line, and one available neighboring line on each side. Change the
   live source or line numbers after the build and confirm the rendered preview remains unchanged;
   confirm copy controls and `review-comments.md` remain byte-identical comment text without the
   visual context.
7. Descriptor-anchored serving rejects reload/re-execution before any module or anchor mutation and
   directs the caller to start a new process. It keeps the first-import anchor until interpreter
   exit, rejects startup root/ancestor substitution plus symlinked root/intermediate/final/index
   paths, fails attached handlers without a duplicator, validates the index through the constructed
   server's exact private owner, and closes each per-server socket/snapshot on every
   post-construction exit.
8. Default serving binds loopback port `0`, reports the selected URL, and permits concurrent review
   viewers without a scan-then-bind port race. Accepted sockets receive a 15-second I/O timeout. A
   locked 32-slot lease closes overload before thread construction and releases each slot exactly
   once across thread-start handoff races, interruption, handler success, and handler failure.
9. Aggregate mode: build the manifest from deliberately shuffled input, confirm SHA-linked stack
   order, load `/` plus every `/pr<N>/` package index as HTML, load evidence as inert text, reject
   traversal and symlinked routes, verify verdict/search filters and keyboard focus, and confirm the
   aggregate server uses a free loopback port selected atomically by the OS.
10. Conversations: verify real thread attribution and parent order, snapshot SHA binding, exact
    reply clipboard text and denial fallback, literal-safe external quotations, mobile/dark layouts,
    filters and print output. Rebuilding must retain conversations and previews without hand edits.

## Schema-7 Casual style

New pages open with Casual selected and Copy all casual as the primary action. Keep Direct and
Question individually accessible and copyable, plus an All styles view. In that view, Direct and
Question share the existing two-column layout while Casual spans the row below; narrow layouts
stack all three. Each copy source contains only that exact body's Markdown. Empty reviews disable
all three copy-all actions. Searching and label filters consider Casual even while another style
is selected. Print exports every style and evidence regardless of active filters/view, then restores
prior disclosure state. Existing schema-6 rendering stays byte-identical for immutable packages.
