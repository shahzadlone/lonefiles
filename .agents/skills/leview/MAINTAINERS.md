# Maintaining Leview

Keep this skill self-contained and compatible with both the personal Claude skill collection and
Codex discovery. Claude skills are invocable by default, and the description carries the trigger
and argument guidance. Keep frontmatter limited to keys accepted by the generic Codex skill
validator. `agents/openai.yaml` supplies Codex UI metadata.

## Invariants

- Every durable review lives under repository-root `lreview/<slug>/`; re-reviews use immutable sibling
  slugs and never mutate or nest inside the prior package.
- `review.json` is canonical; optional manifested `author-replies.json` and draft
  `evidence/source-context.json` are validated viewer inputs. Original quoted comments are preserved
  as inert text, separate from researched assessments and copy-ready replies. Presentation-only
  refreshes retain their actual research dates and do not certify a fresh review.
  Conversation schema 2 requires per-thread execution research. Behavioral claims cannot bypass
  execution with `not-applicable`; blocked runs stay provisional. Exercised and blocked claims
  retain manifested SHA/thread-bound command/exit/output records through the same bounded reader.
  Schema 1 remains historical compatibility, not the authoring contract for new research.
  Nonempty schema-2 desks bind two final clean reply audits to the full sidecar/evidence digest.
  Blocked copy text includes the required provisional notice. Historical schema-1 rendering
  discloses that the execution-first workflow has not been established.
  Generated Markdown, HTML, `server.py`, and review-local license copies
  must be deterministic. On POSIX, `server.py` is exactly mode `0755` and every other generated
  output, including licenses, exactly `0644`; retained final-state validation includes mode.
- CLI artifact normalization is lexical only. `build` and `validate` perform the one authoritative
  selection by opening the repository path component-by-component from a filesystem-root descriptor,
  then `lreview/<slug>` relative to it. They retain/recheck every ancestor binding, never follow a
  symlink, and fail closed without secure directory-relative primitives; pathname preflight is not a
  trust boundary.
- Complete-review Git validation supports ordinary repositories and linked worktrees. It retains
  stable identity/state for a regular `.git` pointer file or a descriptor for a `.git` directory,
  descriptor-binds the resolved Git/common-directory component chains and common `objects`
  directory, and rechecks every binding around Git-backed validation.
- Main-validator Git execution is POSIX-only in v1. Resolve `git` from the import-time fixed system
  path, then require the absolute resolved binary and every ancestor to be neither current-identity-
  owned nor writable by the effective identity, group, or other. Root is intentionally unsupported. Git children receive a
  fresh locale-pinned allowlist environment, never inherited PATH/loader/proxy/HOME/XDG/credential
  state; provider credentials remain confined to the separately injected HTTP client mapping.
- Complete GitHub PR `build` and `validate` perform one live point-in-time request to the hardcoded
  HTTPS `api.github.com/repos/{owner}/{repository}/pulls/{number}` endpoint, reject redirects, and
  send `Accept: application/vnd.github+json` and `X-GitHub-Api-Version: 2026-03-10`, and compare
  repository/number/URL, base/head SHAs, and counts before certification. The bounded client requests
  no comments or reviews, selects the first present key (`GH_TOKEN`, else `GITHUB_TOKEN`) from the
  narrow environment mapping, rejects an empty selected value rather than falling through, accepts
  only printable ASCII of at most 4,096 characters, and never retains or logs credentials
  or the provider response. Public provider failures contain no raw exception chain, request/header
  state, response bytes, decoded source, full metadata, or sensitive traceback locals.
  The default opener installs an empty proxy map and an explicit TLS-client context whose trust is
  loaded only from OpenSSL's absolute compiled CA file, never its lazy compiled CA directory; the
  resolved file plus every ancestor is neither current-identity-owned nor effectively/group/other
  writable. Ambient proxy and `SSL_CERT_*` controls are ignored.
  Injected opener behavior remains unchanged.
  `target-metadata.md` remains a human
  projection rather than a portable provider attestation; unavailable live verification keeps the
  artifact `draft`. Provider clients must remain injectable through validation, loading, build, and
  generated-output validation so tests never use the network and no nested path bypasses the gate.
- Remote preparation is available only through `scripts/github_pr_worktree.py`. Its GitHub.com-only
  `prepare-github-pr` accepts a canonical, concrete, non-root absolute repository `--root` with no
  symlinked component, `--slug`, and one canonical `--pr` URL; it derives the literal
  base-repository HTTPS URL, validated base branch, and `refs/pull/<number>/head`. `worktree-status`
  and `cleanup-github-pr` accept only the exact helper-created `--worktree`. The helper uses a private
  `0700` bare repository, empty HOME/hooks, scrubbed Git/proxy/CA/SSH controls, fixed HTTPS-only
  no-redirect argv, explicitly empty Git templates, and no source-repository Git execution. It reuses the fixed-path absolute Git
  trust resolver, rejecting root plus any current-owned or effectively/group/other-writable resolved
  executable/ancestor. A fresh bounded/timeout `--exec-path` probe has no inherited
  Git/PATH/loader/proxy/HOME/credential controls; its canonical non-root directory is descriptor-
  enumerated twice, each snapshot under a 4,096-entry ceiling. Every regular/symlink root leaf and regular/symlink
  `mergetools/` script has a stable lexical binding and trusted direct canonical target/ancestor chain;
  other directories, special entries, mutation, and excess fail closed. Exact executable checks for
  all required fixed/implicit programs, especially `git-remote-https` and `git-ls-tree`, remain mandatory. Every invocation pins that exec path
  and uses it as the entire child `PATH`, with no system-path fallback. Exceptional cleanup keeps
  the private-group leader unreaped through TERM then KILL, retries at most two bounded waits, polls,
  and preserves the primary `BaseException` while accounting cleanup/reap failure. V1 is Linux-only and requires usable
  `/proc/self/fd`; it supports ordinary and linked SHA-1 format-v0 source worktrees without config includes and anonymously fetchable
  public GitHub.com objects. Source `objects`/`pack` directories and retained pack/index/keep files
  must be current-UID-owned with no group/other write bits; shared-writable stores remain draft.
  Regular source `.git` pointer and `commondir` records, when present, are limited to 4 KiB; those
  records and the common `config` must be current-UID-owned, single-linked regular files. `config`
  must be UTF-8 and at most 1 MiB.
  Bare roots, private object fetch, SHA-256/includes, enterprise/custom
  hosts or transports, redirects, proxies/custom CAs, macOS, and Windows remain draft. A
  dot-prefixed repository such as `.github` is valid; path aliases are not. Imported verified
  pack/index files remain GC-eligible after exact owned `.keep` removal. Cleanup first atomically
  publishes a base-level durable ledger, rejects retiring runs from status/completion, and retires the
  exact worktree/run with a deterministic descriptor-relative explicit postorder stack. Enumeration
  charges one global budget at discovery; identity-verified ancestor reopening retains only bounded
  temporary descriptors, so depth consumes neither Python recursion nor one descriptor per level. It resumes exact present `.keep` removal after process
  interruption or source-config drift; an absent keep permits its pair to have been collected by
  Git GC. A crash before ledger rename may retain a harmless hidden random temporary ledger sibling
  for explicit inspection. State is not a cryptographic same-UID attestation. Cleanup requires cooperative exclusion from concurrent
  same-effective-UID mutation; Linux has no inode-conditional unlink, so that final-name race is
  outside v1's trust boundary.
  Complete validation calls the helper's ownership verifier directly and exact-compares the
  recorded namespace, refs, and SHAs before rerunning final tracked-only status. It also rechecks helper state,
  the source/imported-pack bindings, and worktree identity; the live payload must match the recorded
  final `<clean>` payload, and separate `status --short --ignored=matching --untracked-files=all
  --ignore-submodules=none` stdout must be empty. Before importing into the source object store or
  materializing a checkout, pinned `git ls-tree -r -z --format=%(objecttype)%x00%(path) <head>` has a
  64 MiB output ceiling and must return raw NUL-framed `blob|commit`/path pairs. Parsing does not decode
  UTF-8 and rejects malformed framing, duplicates, leaf/parent conflicts, absolute paths, empty/dot
  components, and every `.git` component. Preparation derives unique parents and counts unique leaves
  plus parents plus root `.git`; explicit empty trees vanish. Blob parents and commit/gitlink directories
  are limited to depth 64, the total may not exceed 16,384, and the post-checkout snapshot count must
  match. State v2 freezes a deterministic descriptor-relative
  worktree-layout count/digest after preparation: the root and every directory contribute device/inode,
  and every raw relative path contributes its kind. Empty directories and ordinary symlink leaves are
  inventoried; nested `.git` entries/materialized submodules and special entries fail closed. After
  both status calls, completion and cleanup exact-compare that snapshot before certification, ledger
  publication, retirement, or deletion. The worktree and bare-manifest ceilings are independently
  16,384 entries; cleanup admits their sum plus 64 fixed run-layout entries. Directory identity changes,
  including rebind or mount changes, and added/missing/type-changed entries fail closed. V1 rejects
  `complete` for branch and commit-range targets.
- Every present `source.diff` is generated only through the canonical `leview.py source-diff`
  helper and validated against two available 40-character Git commit pins; drafts may omit it,
  while complete reviews require it.
  Repository/output coordinates are parsed lexically, then exactly one authoritative
  descriptor-bound `ArtifactDirectory` selection is retained through destination inspection, Git
  generation, and publication; no pathname check/preopen followed by reopen is trusted. The helper
  uses an attribute-isolated temporary bare metadata directory backed by the original object store.
  All main-validator temporary allocation ignores `TMPDIR`/`TEMP`/`TMP`: it descriptor-opens and
  verifies a fixed system temp root (`/tmp`, or `/private/tmp` on Darwin), creates a private random
  metadata directory plus `refs` and exact `HEAD` descriptor-relatively/no-follow, retains and
  rechecks their identity/state, and gives Git the inherited `/proc/self/fd` or `/dev/fd` path.
  Expected-diff scratch uses the same retained root and trusts its returned file descriptor.
  Canonical diff and PR-wide `--numstat -z` stdout share a selector/deadline streaming runner. It
  checks the byte ceiling before accumulation/writes and terminates and reaps the isolated process
  group on limit, timeout, or any `BaseException`; commands use trusted absolute Git and the exact
  fresh environment allowlist.
  Publication is strict create/no-clobber: every existing destination is refused, and an absent
  destination is published with a native exclusive rename so a racing entry wins. The helper never
  atomically replaces an existing `source.diff`. A generation or publication failure,
  including a lost race, may retain the hidden random temporary file rather than perform unsafe
  check-then-unlink cleanup. Caller-side post-processing/replacement is forbidden. It is the sole
  raw/possibly-non-UTF-8 review artifact and is limited to 64 MiB; authored/generated review text is
  ASCII/LF and limited to 8 MiB.
- `init` component-opens the repository from the filesystem root, retains every ancestor binding,
  then uses descriptor-relative no-follow staging and native atomic exclusive rename on Linux and
  macOS (`RENAME_EXCL | RENAME_NOFOLLOW_ANY`, `0x14`, on Darwin). It fails closed elsewhere or when the filesystem does not support the
  primitive, never replaces an existing slug, and never falls back to check-then-replace
  publication. Enumeration stops at its cap before sorting. Immediately before exclusive rename,
  after publication, and after post-publication sync/byte checks it boundedly enumerates
  the whole no-follow tree and requires the exact expected root/child entry set and unchanged stable
  snapshot. Extra, missing, symlink, special, and changed entries fail; every traversal descriptor
  closes on `BaseException`. It also validates each staged file's exact bytes and mode. A pre-publication
  failure retains the hidden complete or partial staging directory rather than recursively cleaning
  it up. A post-publication mismatch fails and leaves the destination in place for manual
  inspection. It syncs the repository parent when creating/publishing `lreview`; namespace operations
  are atomic, while filesystems that reject directory `fsync` receive no power-loss durability claim.
- A successful `build` write publishes each generated file atomically and writes `index.html` last;
  the whole generated set is not a transaction. A failed per-file write may retain its hidden
  random temporary output. `validate` deterministically detects partial or stale output as drift.
- Every successful descriptor open or duplicate establishes explicit ownership before any fallible
  identity/`fstat` work. Every abnormal exit attempts every owned close without masking the initiating
  exception, using APIs compatible with Python 3.10 and later.
- Complete `brief.md` records the exact ordered canonical base/head, owned namespace/ref/SHA/worktree,
  status-command fields, and exact initial/final tracked-only status snapshots required for safe
  cleanup and provenance. Both snapshots must be exactly `<clean>` for completion. The owned worktree path is canonical, concrete, absolute, non-root, and
  contains no `.`/`..` components. Outer `??`/`!!` are invalid, while tracked-gitlink ` m`, ` ?`, and
  `M?` are valid; ` ?` records untracked content within a tracked submodule.
  Every status operand must round-trip canonical Git C-quoting and be a nonabsolute worktree-relative
  path with no empty, `.`, `..`, or trailing component. A rename/copy source and destination differ.
  On Windows-style worktrees reject case-folded duplicates, reserved device names, alternate data
  streams/backslashes, and components ending in dot or space.
- A complete package contains both independent reviews, adjudication, evidence, and per-auditor
  records for two consecutive clean whole-review rounds. It contains both cross-reviews, or only an
  eligible skip record when the final finding list and both primary-reviewer candidate lists are
  empty.
- Every active auditor must be clean in both final rounds; one new validated issue resets everyone.
- Every declared first-pass reviewer/specialist remains active in both rounds with stable declared metadata.
- Primary reviewers share the exact requested/selected orchestration-surface model declaration and
  `xhigh`-or-stronger effort. These author-recorded values are not provider-signed and do not attest
  backend routing; generated Markdown/HTML always disclose that completion certifies workflow and
  artifact consistency only. Supplemental specialists and
  the orchestrator may use an exact provider-specific effort slug, including `not-applicable` when no
  knob exists, but never recovery prose; the recorded value remains stable across rounds.
- Complete model and reasoning-effort identifiers are exact lowercase productions, substitution uses
  the exact lowercase sentinel `none`, and round focus starts with exact lowercase `whole diff:`;
  case normalization is never an alias.
- New schema-7 findings have Direct, Question, and Casual Markdown; schema-6 compatibility preserves
  original two-tone validation and generated bytes. Each alternative retains every
  direct code-span occurrence and active inline, HTTP(S) angle-autolink, or reference-link target;
  definitions without active uses are validated but do not affect tone parity. Individual copy
  controls return the exact source Markdown.
- Complete reviews pin two available 40-character Git commit SHAs, with `base` equal to their actual
  merge base. Inline locations resolve to a changed line on their declared `base` or `head` side.
- Reproduced/test-backed findings carry exact fenced command/output evidence. Between optional
  boundary blank lines, `## Exit status` contains only contiguous raw ``- Command N: `<status>` ``
  lines with consecutive unpadded `N` and unpadded decimal status `0`-`255`. Schema 7 retains material
  limitations in every body without requiring research narration. Schema 6 retains its original
  source-only/observed evidence disclosure checks. Three-style tone adjudication binds the Casual
  hash plus `Claim kind` and compares evidence certainty/classification in `## Evidence basis`.
  Non-behavioral prose/policy findings omit irrelevant runtime disclaimers; behavioral findings retain
  them. This is a claim classification, not a filename-based exception.
- First-pass findings use exact ordered `F1..Fn` blocks, and performed cross-reviews use exact
  opposing `A1..An`/`B1..Bn` verdict blocks. Every clean sentinel in first-pass findings,
  finding-free issue accounting, zero-opponent verdicts, and zero-candidate round sections is raw
  exact `None.` with only section-extraction boundary empty lines; formatting, links, case aliases,
  whitespace padding, and a missing period are invalid.
- Structured records reject raw HTML/comments outside code and require matched backticks. The H1 is
  first substantive content; canonical metadata follows it before the first H2. Outside code and
  escaped syntax, the shared parser accepts adjacent inline links with supported titles,
  full/collapsed/shortcut references backed by exact single-line definitions with optional supported
  titles, and HTTP(S) angle autolinks. It validates all definition destinations, counts active uses
  for tone parity, rejects duplicate definitions after trimming, whitespace-collapsing, and
  case-folding their labels. Inline/reference display labels must render visible text and stay in
  one block without CR/LF; empty-label definition-shaped forms are invalid. The supported renderer
  alone supplies visible text for substantive/disclosure, canonical `None.`, and verdict-coherence
  gates. Reject empty/whitespace/relative/non-HTTP(S), malformed/unconsumed, and unsupported
  next-line destinations before rendering. Canonical metadata, enum values, and fence spelling and
  indentation are exact raw grammar with no normalization aliases.
- Adjudication binds every final `Rnnn` exactly once to a positive issue-unit count and substantive
  rationale; counts sum exactly to `review.validated_issues`, or a finding-free review says `None.`.
- Complete verdicts are bidirectionally coherent with direct `todo:` findings, and a finding-free
  review approves.
- Every round focus begins `whole diff:`, contains at least three positive axes, and materially
  replaces at least two axes in each direction between the final rounds.
- Numbered round candidates have matching structured adjudications; an accepted candidate forces a
  dirty result, and a dirty result requires an accepted candidate. Accepted counts survive each
  round validation so chronological baselines never decrease, remain unchanged after no acceptance,
  and strictly increase in the next round after acceptance. The last baseline equals issue accounting.
- `review.json` and every required/referenced review-text artifact remain ASCII/LF and at or below
  8 MiB; every fully rendered Markdown/HTML/server output is checked independently after expansion,
  and `source.diff` is not treated as text. Authored review text also stays within the 200,000-line
  and 100,000-backtick-run/100,000-structural-token parser ceilings. Finding evidence lists and
  aggregate unique referenced-text work remain bounded. Reject more than 256 findings before Git;
  cache repeated immutable anchors and cap one validation at 2,048 Git children and 120 seconds.
  Every relative source/artifact path equals
  its canonical forward-slash serialization before prefix/duplicate checks; aliases fail.
- Load bundled `assets/server.py` and license inputs only through an exact retained skill-root
  descriptor chain. Refuse symlinks/non-regular files, preflight the 8 MiB asset size before any
  read, read at most the retained size plus one, and recheck file state, name, and ancestor bindings.
- The preparation helper owns deterministically derived, create-only refs below
  `refs/leview/<slug>/<run-id>/` in private run metadata, never the source repository. Reusing the
  same repository/slug/PR coordinates intentionally collides while retained run state exists. It
  compares fetched tips with the live API. Cleanup
  descriptor-verifies state and clean status, refuses ambiguity, and removes only that owned run.
- Generated evidence record/artifact Markdown link labels backslash-escape every ASCII punctuation
  character while their percent-encoded, validator-confined destinations are handled separately.
  The viewer exposes a visible-on-focus skip link, omits empty scope groups, and shows an explicit
  no-filter-results state. Its print control says it is a full-review export: print intentionally
  includes all findings and every available variant regardless of active search, filters, or tone view,
  expands closed evidence, and afterward recloses only disclosures that were previously closed.
- Leview's Python tooling requires Python 3.10 or newer and secure POSIX descriptor-relative/no-follow
  primitives; it fails closed when they are unavailable. The server binds loopback port `0`. Its first import lexically opens the absolute review root
  component-by-component, no-follow from the filesystem root, and retains and rechecks every binding
  in one private startup anchor until interpreter exit. Reload or re-execution raises a fail-closed
  `RuntimeError` before any module or anchor mutation and requires a new process; the anchor is never
  replaced or retired in-process. Before socket initialization, each constructed `ReviewServer`
  privately owns one duplicate root descriptor and captures bounded, stable index bytes and
  metadata. The owning `try/finally` closes its socket and descriptor on every post-construction
  exit. Root viewer requests use that immutable snapshot; other requests duplicate from the same
  owner. Attached handlers without the relevant accessor fail closed, retained bindings are
  rechecked, and request traversal is no-follow. Traversal, directory-index replacement, and
  raw-descriptor/file-object transfers retain one deduplicated ownership set; cleanup attempts every
  distinct close without masking an initiating `BaseException`. The generated server requires `dir_fd`,
  `O_DIRECTORY`, `O_NOFOLLOW`, and `O_NONBLOCK` and fails closed when they are unavailable, including
  on Windows. Accepted sockets use a 15-second timeout; a 32-slot
  bounded lease rejects overload before thread creation and releases exactly once through thread-start
  handoff races and every worker exit.
- Authored skill prose/code and generated review text remain ASCII-clean. Verbatim bundled license
  texts retain their upstream legal typography and are not rewritten merely to satisfy that style
  rule.
- The installable skill and every generated artifact are self-contained and include
  `licenses/BSL.txt` and `licenses/APL.txt`; executable headers and bundled license terms remain
  synchronized.

## Change checklist

1. Update `references/artifact-schema.md` and bump `SCHEMA_VERSION` for an incompatible JSON change.
2. Keep validation, Markdown rendering, HTML rendering, and examples in sync.
   Preserve the visual and interaction contract in `references/viewer-design.md`.
   Keep the canonical `source-diff` helper invocation identical in code, tests, `SKILL.md`,
   `CONTEXT_REVIEW_STYLE.md`, and the methodology/schema references.
3. Add an adversarial regression to `scripts/test_leview.py` for every generator or server defect.
   Update `CONTEXT_REVIEW_STYLE.md`, `SKILL.md`, and the relevant references when a validator gate or
   canonical artifact name changes.
4. Run:

   ```bash
   PYTHONDONTWRITEBYTECODE=1 python3 scripts/test_leview.py
   PYTHONDONTWRITEBYTECODE=1 python3 scripts/test_reply_desk.py
   PYTHONDONTWRITEBYTECODE=1 python3 scripts/test_leview_multi.py
   PYTHONDONTWRITEBYTECODE=1 python3 "scripts/leview.py" validate "<repo>/lreview/<slug>"
   ```

   For a no-output syntax compile, call Python's `compile()` on each source in memory rather than
   `py_compile`, which writes cache files beside the skill.

5. Extract the generated inline script and run `node --check` when Node.js is available.
6. Confirm there are no `__pycache__` directories or non-ASCII authored text in the installable
   skill. Confirm all authored/generated review text is LF-only and no larger than 8 MiB; treat only
   canonical `source.diff` as the raw 64 MiB exception.
7. Confirm both license files exist in the skill and in the generated artifact, and that every
   installation/handoff copies the complete self-contained directory rather than selected
   executables. Verify exclusive destination creation, retain/report any partial failed copy for
   inspection, and confirm fresh-session discovery; retain `~/.claude/skills` as Claude's target.
8. Audit the complete package twice after the last fix; any new issue restarts the clean-round count.
