## Review workflow

### 0. Multi-PR and stacked mode

When the user supplies two or more PRs, switch to multi-target mode before preparing any worktree.
Normalize every URL, preserve the requested list, and fetch description-only metadata for every PR.
Do not read comments or reviews on one PR to seed another. Use exact live base/head SHAs to build a
small directed graph: an edge `A -> B` exists when B's base tip equals A's head tip. Use PR body
language, base branch names, linked issues, and the graph to explain inferred stack edges, but never
let a branch name replace a SHA pin. If the graph is ambiguous or cyclic, preserve the user's input
order, mark the relationship as unlinked in the aggregate manifest, and disclose the ambiguity.

Prepare all helper worktrees independently with unique `pr<N>` slugs. Audit in topological order when
the graph is clear, starting with the earliest layer; retain every PR's own two-dot `base..head`
diff and metadata. A descendant review may read earlier reviewed source and package conclusions for
stack orientation only after its own discovery pass is frozen. Test both the isolated PR behavior and
the cumulative top-of-stack behavior where the finding depends on inherited code.

Each PR has its own first-pass participants, reproduction evidence, cross-reviews, adjudication, and
two consecutive clean rounds. Run independent PRs in parallel only when that cannot leak findings or
mutable worktree state. A dirty round or newly accepted issue resets the clean counter for that PR,
not for unrelated PRs; the aggregate is complete only when every listed package is complete.

After each package's first-pass set is frozen, compare findings across adjacent layers. If the same
behavior is inherited, attribute it to the earliest PR that introduced it and mark later occurrences
`PRE-EXISTING` or `RESIDUAL` with a link to the earlier package. If a later PR changes severity,
reachability, or mitigation, retain a separate later finding and explain the delta. Never silently
deduplicate away a package-local regression. Final aggregate counts are the sum of package comments,
while cross-PR duplicate references are called out separately in the aggregate description.

Build the aggregate only after all packages pass `validate`:

```bash
python3 "<skill-dir>/scripts/leview_multi.py" --root "." \
  --title "<repository> stacked PR review" \
  --artifact lreview/pr<N> --artifact lreview/pr<M>
python3 lreview/server.py
```

Pass artifacts in any order; the command derives SHA-linked stack order unless
`--preserve-input-order` is explicitly needed for an ambiguous graph. Smoke-test `/`, every
`/pr<N>/` package index, representative evidence and Markdown routes, traversal rejection, search,
verdict filters, keyboard `/`, reduced-motion CSS, and nested index content type. Report the single
aggregate URL plus each package's direct path, and state the exact port selected by the server.

### 1. Recon and isolation

- Fetch PR metadata/body and linked issue bodies without comment endpoints. For a GitHub PR retain owner/repository/number, remote base-tip and head SHAs, diff counts, and exact `target-metadata.md`. Complete `build`/`validate` performs one live point-in-time `GET https://api.github.com/repos/{owner}/{repository}/pulls/{number}` and compares provider repository/number/URL, base/head SHAs, and counts; missing network/private-repository authorization, malformed or mismatched data, and redirects keep it `draft`. Credentials select the first present key (`GH_TOKEN`, else `GITHUB_TOKEN`); a selected value must be nonempty printable ASCII of at most 4,096 characters, and absence of both alone permits a public request. The default token-bearing opener disables proxies and loads trust only from OpenSSL's absolute compiled CA file, never the lazy compiled CA directory, and ignores proxy and `SSL_CERT_*` environment controls; the resolved file and ancestors must be neither current-identity-owned nor effectively/group/other writable. Injected test clients are unchanged. Provider failures discard exception chains, request state, and raw response data before raising a public error. The Markdown record is a human projection, not a portable provider attestation; no comments or reviews are requested.
- Save the authoritative diff as `lreview/<slug>/source.diff` with the exact helper invocation
  below. Do not use the hosting provider's `.diff`, a three-dot range, user-configured formatting,
  or a post-processed copy as the canonical artifact:

  ```bash
  python3 "<skill-dir>/scripts/leview.py" source-diff \
    --root "<repo>" --base "<40-sha>" --head "<40-sha>" \
    --output "lreview/<slug>/source.diff"
  ```

  The helper validates both lowercase 40-character commit IDs and lexically parses repository/output
  coordinates. It retains one authoritative descriptor-bound `ArtifactDirectory` selection through
  inspection, Git generation, validation, and publication, with no path-check/preopen/reopen gap. An
  attribute-isolated temporary bare Git metadata directory runs the canonical diff from the original
  repository object store with inherited Git controls cleared. Temporary Git metadata and expected-diff scratch ignore `TMPDIR`/`TEMP`/`TMP` and use a retained descriptor for a verified fixed system temp root. Private metadata/`refs`/`HEAD` are created and rechecked descriptor-relatively with no-follow semantics, Git receives the inherited metadata fd path, and bounded selector-driven stdout enforces the aggregate deadline before retaining bytes.
  `source.diff` publication is strict create/no-clobber: the destination must be absent, and the
  helper refuses every existing entry, including a regular file. It publishes through a native
  exclusive rename, so an entry that appears during generation wins; it never atomically replaces
  an existing destination. All destination traversal is descriptor-relative and no-follow, and the
  repository/artifact inode bindings are reverified around Git generation, validation, and
  publication. A generation or publication failure, including a lost publication race, may retain
  the hidden random temporary file rather than risk unsafe check-then-unlink cleanup. Move or remove
  an old `source.diff` or retained temporary explicitly only after verifying its identity.
  Caller-side piping, filtering, normalization, or replacement with provider/derived bytes is not
  permitted. Verify file/addition/deletion counts after creation; PR-wide NUL numstat output is streamed to its 64 MiB ceiling before parsing and the child is terminated and reaped on limits, timeout, or interruption. Every present `source.diff`, including
  in a draft, requires two Git commit pins and byte equality with the regenerated canonical diff.
- Resolve the real upstream base with the narrow helper; never trust a stale branch or provider clone URL. Run `python3 "<skill-dir>/scripts/github_pr_worktree.py" prepare-github-pr --root "/absolute/path/to/repo" --slug "<slug>" --pr "<canonical-PR-URL>"`. `--root` must be canonical, concrete, non-root, absolute, and free of symlinked components; relative `.` is rejected. It permits only `https://github.com/<owner>/<repository>.git`, `refs/heads/<validated-base>`, and `refs/pull/<number>/head`; `.github` is valid. Git comes only from the fixed absolute system search, with its resolved file and ancestors neither current-identity-owned nor effectively/group/other writable; root is unsupported. A fresh bounded/timeout `--exec-path` probe has no inherited Git/PATH/loader/proxy/HOME/credential controls. The canonical non-root exec directory is descriptor-enumerated twice, each snapshot under a 4,096-entry ceiling: every root regular/symlink leaf and every regular/symlink script in the sole supported `mergetools/` subtree has a stable lexical binding and a trusted resolved regular target/ancestor chain; symlinks must point directly to that canonical target, while unexpected directories, special entries, mutation, and excess fail closed. Exact executable checks remain mandatory for every required fixed/implicit program, especially `git-remote-https` and `git-ls-tree`. Every invocation pins `--exec-path` and uses that directory as its entire child `PATH`. Its private `0700` bare repo has empty templates/HOME/hooks, scrubbed controls, HTTPS only, redirects off, and never executes source-repository config. Exceptional cleanup signals the private group TERM then KILL while the leader remains unreaped, retries two bounded waits, then polls and preserves the primary `BaseException` with cleanup notes. It verifies both API tips before exposing a worktree. V1 is Linux-only with usable `/proc/self/fd`, this validated Git runtime, ordinary and linked SHA-1 format-v0 source worktrees without config includes, current-UID source object/pack directories and retained files with no group/other write bits, and anonymously fetchable public GitHub.com objects; unsupported runtime/layout or shared-writable storage remains `draft`. Regular source `.git` pointer and `commondir` records, when present, are limited to 4 KiB; those records and the common `config` must be current-UID-owned, single-linked regular files. `config` must be UTF-8 and at most 1 MiB.
- Capture status only through `worktree-status --worktree "<exact-helper-path>"`. Before source-object import or checkout, preparation runs pinned `git ls-tree -r -z --format=%(objecttype)%x00%(path) <head>` under a 64 MiB output bound and parses raw NUL-framed `blob|commit`/path pairs without UTF-8 decoding. It rejects malformed, duplicate, conflicting, absolute, empty/dot, or `.git` components, derives unique parent prefixes, and counts unique leaves plus parents plus root `.git`; explicit empty trees intentionally vanish. Blob parents and commit/gitlink directories may be at most 64 levels deep, the exact count may be at most 16,384, and the materialized snapshot count must match. Preparation then freezes a state-v2 descriptor-relative worktree-layout snapshot: root plus every directory identity, and every raw relative path/kind, including empty directories and ordinary symlink leaves, feed an exact count and digest under a 16,384-entry/64-level ceiling. Root `.git` is the sole permitted `.git` entry; nested `.git` (including materialized submodules), FIFOs, sockets, devices, and other special entries fail closed. Cleanup only through
  `cleanup-github-pr --worktree "<exact-helper-path>"`; it refuses dirt, identity/ref/layout drift, missing
  state, and ambiguity. It atomically publishes a base-level retirement ledger, makes status/completion reject retiring runs, and removes the exact worktree/run with a deterministic descriptor-relative explicit postorder stack. Traversal charges the global entry budget at discovery and reopens identity-verified ancestor chains while retaining only bounded temporary descriptors, so deep trees do not depend on Python recursion or one descriptor per level. It idempotently removes exact present `.keep` files; after a keep is absent, its pack/index may disappear through ordinary Git GC. Retry the same cleanup command after interruption, even after source-config changes. A crash before ledger publication may leave a harmless hidden random temporary ledger sibling for explicit inspection. Cleanup requires no concurrent mutation by another process with the same effective UID; Linux cannot make final unlink conditional on inode identity, so that race is outside v1's trust boundary. The recorded refs belong to private run metadata, not the source repository.
- For every review, run shell-free `git grep` against the pinned base and a direct two-dot diff
  between the pinned revisions to detect already-landed, redundant, or mis-scoped changes.

A complete brief begins with one substantive H1, then this metadata exactly once and in order:

```text
# <substantive review brief title>
- Base: `<review.base>`
- Head: `<review.head>`
- Ref namespace: `refs/leview/<slug>/<run-id>/`
- Base ref: `<namespace>base`
- Head ref: `<namespace>head`
- Expected base ref SHA: `<review.target.github.base_tip_sha>`
- Expected head ref SHA: `<review.head-40-SHA-digest>`
- Owned worktree: `<canonical-concrete-absolute-non-root-path-with-no-dot-components>`
- Status command: `git -c color.status=false -c core.quotePath=true status --short --untracked-files=no --ignore-submodules=none`
```

It also contains `## Initial git status` and `## Final git status`, each followed by exactly one
`text` fence and no surrounding prose. Preserve the exact tracked-only porcelain output. Represent
empty stdout as the literal line `<clean>`; both snapshots must be `<clean>` before status may be
`complete`. A dirty starting tree, even if unchanged later, remains `draft`; never clean user work.
During every complete build or validation, Leview authenticates the recorded namespace, refs, SHAs,
run state, imported object pack, `.keep`, source object-store binding, and exact helper-owned
worktree, then reruns the canonical final tracked-only status in the helper's neutral environment.
The live payload must byte-match the recorded final `<clean>` payload. Separate `status --short
  --ignored=matching --untracked-files=all --ignore-submodules=none` stdout must also be empty. After both status calls, completion and cleanup exact-compare the frozen layout before certification, ledger publication, retirement, or deletion; added/missing/type-changed entries, directory rebinds/mount changes, and Git-invisible empty trees fail closed. The cleanup enumeration ceiling is the independent 16,384-entry bare-manifest allowance plus the 16,384-entry worktree allowance and 64 helper-owned overhead entries. Stale, fabricated, cleaned-up, missing, rebound, or dirty runs fail closed. This live certificate is available only for
GitHub.com PR targets in v1; keep branch and commit-range targets `draft`.
`Owned worktree` must already be canonical and concrete:
an absolute path other than a filesystem root, with no `.` or `..` components. A non-clean snapshot
may contain only tracked-entry lines possible from the exact status command; reject `??` and `!!`
because `--untracked-files=no` excludes them. The two `-c` settings disable configured status color
and force stable C-style path quoting so byte-for-byte provenance is independent of local color and
`core.quotePath` configuration; `--ignore-submodules=none` includes tracked submodule state. Accept
genuine ` A` intent-to-add plus tracked-gitlink ` m`, ` ?`, and `M?` records; ` ?` reports untracked
content inside a tracked submodule, unlike invalid outer `??`. Parse full Git C-quoting and
rename/copy arrows. Every operand round-trips canonical Git quoting and is a nonabsolute,
worktree-relative path without empty, `.`, `..`, or trailing components; rename/copy source and
destination differ. Reject duplicate identities, `!!`, and Windows-normalized worktree aliases.

### 2. Orient independently

Read the full diff and surrounding source yourself. Build a threat/correctness model: invariants,
ownership, lifecycle, concurrency, data fidelity, authorization, errors, compatibility, build and CI
coverage. Record questions for reviewers without seeding them with unverified conclusions.

### 3. Run independent first-pass reviewers

Run at least two isolated reviewers in parallel with the same brief and no access to each other's
work. Establish the active auditor set before the clean loop:

1. Reviewer A: `gpt-5.6-sol` (or a newer top Codex coding model) at `xhigh` or the strongest
   available effort.
2. Reviewer B: a second isolated instance of that same top Codex model and effort, as required by
   the source methodology.
3. If that exact model is unavailable, use the newest available GPT-5.6+ coding model at `xhigh`
   before considering another family, and disclose the exact substitution.
4. When accessible, add independent frontier auditors from other families, such as Claude Opus or
   Fable, Kimi K3, Astra, or a better successor. They supplement the two primary reviewers; they do
   not replace either while a GPT-5.6+ coding model is available. If the user asks to use a model through its remaining session or token allowance, keep dispatching substantive audits until convergence or the provider reports exhaustion; record exhaustion as a limitation, never as a clean result.
5. Add specialist auditors for high-risk surfaces such as FFI/ABI, security, concurrency, database
   correctness, frontend accessibility, or build/release behavior.

Model diversity is preferred, not a blocker. Disclose exact substitutions and proceed with the best
available models. Never fake a model or audit that the environment cannot run.

When the user explicitly requests a named cross-review family or model for every PR, dispatch that
cross-review independently for every package and retain one clearly named artifact per family (for
example `cross-review-claude-opus.md`). Do not run one cross-review over a combined diff and project
its verdict onto all PRs. A model/session exhaustion is a limitation for the affected package, never
evidence of convergence.

Record each first-pass participant with the exact requested/selected model and effort exposed to the orchestrator, substitution (or `none`), `primary`, role, and artifact. Complete provenance tokens are raw lowercase productions: model and effort are not case-normalized, the no-substitution sentinel is exactly `none`, and round focus starts exactly `whole diff:`. These are author-recorded surface declarations, not provider-signed backend attestations. Complete status certifies workflow/artifact consistency, not backend routing; generated output always discloses this. A historical `not-retained` value stays `draft`.
The primary `reviewer-a` and `reviewer-b` use the same `xhigh`-or-stronger effort. A supplemental
specialist or orchestrator may instead record its exact provider-specific effort slug, including
`not-applicable` when that provider exposes no reasoning knob; never substitute recovery prose or an
unknown placeholder, and keep the value stable across its round records.
Every declared first-pass reviewer and specialist is active: keep the same participant and declared
metadata through both final clean rounds. Do not silently drop a difficult or unavailable
specialist to make convergence pass.

Require the exact ordered sections `## Scope`, `## Findings`, `## Clean categories`, and
`## Limitations`. A clean `## Findings` is the raw exact sentinel `None.` with only extraction-introduced empty boundary lines; case variants, a missing period, whitespace padding, emphasis, or links are invalid. Otherwise it contains consecutive, unpadded `F1..Fn` blocks in
this exact shape:

```text
### F1. <substantive short title>
- Severity: Critical | High | Medium | Low | Nit
- Status: NEW | RESIDUAL | PRIOR-UNADDRESSED | RESOLVED-CONFIRMED
- Scope: PR-INTRODUCED | PRE-EXISTING | UNCLEAR
- Location: <file>:<line> | REVIEW-LEVEL
- Side: HEAD | BASE | N/A
- Verification: REPRODUCED | TEST-BACKED | SOURCE-VERIFIED | NOT-REPRODUCED
- Finding: <substantive observable behavior>
- Impact: <substantive concrete consequence>
- Evidence: <substantive trace, command, or durable artifact>
- Fix direction: <substantive action>
- Regression: <substantive before/after check>
```

`Status` is optional, but when used it immediately follows `Severity`; all other fields are
mandatory and remain in the shown order. `Side` is `HEAD` or `BASE` for inline findings and `N/A`
for review-level findings. Save final outputs verbatim and ASCII-sanitize only typography, without
changing substance.

### 4. Present the independent passes

Before cross-review, show the user both saved independent reviews plus the orchestrator's verified
scope and convergence notes. This is a review checkpoint, not permission to stop the workflow. Keep
the two finding sets visibly distinct and do not present raw internal traces.

### 5. Reproduce and verify

For every candidate:

- Confirm it against surrounding source and the exact diff.
- Check the base branch to determine whether the PR introduced it.
- Prefer a minimal manual reproduction, targeted unit/integration test, compile/link probe, race or
  static analyzer, platform-specific build, or revert/mutation experiment in scratch space.
- Save commands, relevant output, and limitations in `evidence/`.
- For every `reproduced` or `test-backed` finding, save one finding-specific structured evidence
  record with exact `## Commands`, `## Exit status`, `## Output`, `## Observation`, and
  `## Limitations` sections. Use one allowed fence per numbered command/output subsection and exact
  JSON commands. After optional boundary blank lines, exit statuses are contiguous raw lines exactly
  ``- Command N: `<status>` ``, with unpadded consecutive `N` and decimal status `0`-`255`; retain probe
  source separately.
- Classify verification as `reproduced`, `test-backed`, `source-verified`, or `not-reproduced`.
- Retain exact evidence status, commands, outputs, and limitations internally. In schema 7, public
  comments state the supported behavior directly; routine probe/test narration is optional. Keep
  material setup/platform limits and source-only runtime limitations in every copied variant. Do
  not turn a reproduced failure into a guess or imply a run that did not happen.
- Do not publish `not-reproduced` hypotheses as `todo:` blockers. Resolve them, downgrade them to a
  genuine clarification question, or omit them.

Reproduction is not permission to edit tracked source. Use a scratch copy or detached temporary
worktree for destructive probes and remove it afterward.

### 6. Cross-review and adjudicate

Give each original reviewer the other review, relabeling IDs so findings cannot be confused. In
`cross-review-b.md`, Reviewer B grades Reviewer A's `F1..Fn` as consecutive `A1..An`; in
`cross-review-a.md`, Reviewer A grades Reviewer B's candidates as consecutive `B1..Bn`. Both files
use exact ordered `## Verdicts`, `## Most valuable`, and `## Drop or downgrade` sections. Each
`## Verdicts` block is `None.` when the opposing pass is clean, or uses this exact ordered structure
for every opposing candidate:

```text
### A1. <optional short restatement>
- Verdict: AGREE | PARTIALLY AGREE | DISAGREE
- Factual reasoning: <substantive>
- Severity reasoning: <substantive>
- Scope reasoning: <substantive>
- Evidence still needed: <substantive>
```

Run both reviews in parallel. A complete package contains both cross-review records or one mutually
exclusive validated skip. Skip only when the final finding list is empty, both primary-reviewer
`## Findings` sections are `None.`, both passes converge, and the orchestrator independently
verified every load-bearing claim. A rejected or merged primary candidate still requires performed
cross-review. Record reason, convergence, verification, and an explicit offer to run it in
`cross-review-skip.md`. Never skip when any finding remains. The orchestrator then writes one
consolidated adjudication with exact ordered `## Accepted findings`,
`## Rejected or merged`, `## Issue accounting`, and `## Merge recommendation` sections. Issue
accounting contains one ordered line per final finding:

```text
- R001: `2` - <substantive consolidation rationale>
```

Every count is positive, every final `Rnnn` appears exactly once, and the counts sum exactly to
`review.validated_issues`. Use only `None.` when both findings and validated issues are zero.

### 7. Run the clean-round loop

Freeze the current validated issue baseline, then run fresh whole-diff audits that ask only for new
issues. Vary the focus between rounds while preserving full-diff coverage.

- A round is clean only if the orchestrator and every active reviewer/specialist report zero new
  actionable issues against the same baseline.
- Require two clean rounds in a row from each active auditor.
- A duplicate or disproved candidate leaves the next baseline unchanged; record the adjudication.
- An accepted issue forces the immediately following baseline strictly higher and resets the shared
  counter. Baselines never decrease; the last equals issue accounting. Every auditor then completes two fresh clean rounds.
- Missing tools/platforms are limitations, not automatic cleanliness. State them.

Pair every `### Candidate N` in `## Candidates` with `### Candidate N` in `## Adjudication`. The
adjudication has ordered `- Verdict: ACCEPTED | REJECTED | DUPLICATE | MERGED` and
`- Reason: <substantive>` fields. An `ACCEPTED` candidate forces a dirty round, while a dirty round
requires at least one accepted candidate. When the candidate count is zero, both sections contain
exactly `None.`; do not hide an unnumbered candidate in prose.

Record each participant's result under `rounds/` and encode every round chronologically in `review.json`.
Each record names model, reasoning effort, exact substitution (or `none`), whole-diff focus,
baseline issue count, known-comment count, candidates, candidate adjudication, result, and
limitations. Focus begins exactly `whole diff:`, names at least three comma-separated positive axes,
and never narrows the sweep with negation. Between the two final rounds, each auditor replaces at
least two prior axes with at least two new axes. Do not reuse one record for multiple auditors or
rounds. Every declared first-pass reviewer/specialist must appear in both final rounds, and every
active auditor keeps identical declared model/effort/substitution metadata across them.

### 8. Draft three comment styles

New reviews use schema 7 and provide three semantically equivalent comments per finding:

- `direct`: precise, declarative, and action-oriented.
- `question`: collaborative, opening with a genuine, specific question.
- `casual`: natural inline-review wording learned from Shahzad's posted edits; no required opening
  template or research preamble. Prefer this for new viewer pages and authorized delivery.

Read `references/comment-style.md`, `references/tone-playbook.md`, and
`references/submitted-style.md`. State the trigger, behavior, consequence, and useful change. Keep
full experiment provenance in evidence. Public text need not say "I probed", "retained probe", or
"pinned source"; preserve material limitations and certainty. Do not feign uncertainty about a
verified failure. Write a concise direct version first, then retain its technical code spans and
active links naturally in both alternatives.

Record schema-7 `verification.claim_kind` as `behavioral` or `non-behavioral`; pure prose/policy
feedback needs no runtime disclaimer, while claims about execution/build behavior retain their
material limits regardless of file type. Bind the classification in the tone preamble and explain
it in `## Evidence basis`. Do not use it to bypass verification of a runtime claim.

Record `label`, `question_label`, and `casual_label` separately. The direct label remains the
adjudicated disposition: a softer posting label does not permit approval of an unresolved blocker.
No alternative may harden a nonblocking label to `todo`; none may use `todo` for `not-reproduced`.
Complete schema-7 findings bind all three exact strings in `tone/<id>-tone-pair.md`, adding the
`Casual SHA256` and `Claim kind` preamble fields and substantive `## Evidence basis` section. Mechanical parity is
not proof of meaning. Keep schema-6 historical packages unchanged and readable under their old
contract. Do not publish multiple styles of one comment.

### 9. Build and validate the review package

Create the canonical JSON, then run:

```bash
python3 "<skill-dir>/scripts/leview.py" build "lreview/<slug>"
python3 "<skill-dir>/scripts/leview.py" validate "lreview/<slug>"
```

Keep `review.json` and every manifested/generated review-text artifact at or below 8 MiB, ASCII-clean, and LF-only. On POSIX, generated `server.py` must be exactly mode `0755` and every other generated output, including license copies, exactly `0644`; validation retains and rechecks mode state. Bundled server/license inputs are likewise opened no-follow through the exact retained skill root and size-checked before reading. Bounded enumeration rejects symlinks, special/unknown entries, unstable snapshots, and inexact manifest coverage. Leview requires Python 3.10+ and secure POSIX descriptor-relative/no-follow primitives.
`source.diff` is the sole raw exception: it may contain non-UTF-8 bytes, is capped at 64 MiB, and must match the canonical pinned Git diff byte-for-byte.
Reject more than 256 findings before Git work. One validation caches repeated immutable anchors and permits at most 2,048 Git children within a 120-second aggregate deadline.
Git is resolved only from the fixed POSIX system path into an absolute executable whose file and every resolved ancestor are neither current-identity-owned nor writable by the effective identity, group, or other; inherited `PATH`, credentials, loaders, proxies, locale, and HOME/XDG controls never enter Git children.
This makes root execution intentionally unsupported and fail-closed. The validator also bounds JSON nesting, individual comment length, Markdown structural tokens, per-finding evidence lists, and
aggregate unique referenced-text work; retain only bounded relevant evidence.

`build` and `validate` normalize a folder or trailing `review.json` CLI input lexically, then perform
the only artifact selection component-by-component from an opened filesystem-root descriptor. They
retain/recheck every ancestor, repository, `lreview`, slug, and opened `review.json` binding/state and do
all no-follow I/O from those descriptors through completion; pathname preflight is never a trust boundary. Per-file writes are atomic,
`index.html` is last, failed
writes may retain private temporaries, and `validate` detects partial/stale output as drift.

Generated `review-comments.md` backslash-escapes every ASCII punctuation character in evidence
labels while encoding confined destinations separately. The viewer exposes a skip-to-report link on
focus, omits empty scope groups, and states when filters match nothing. Its print control is labeled
as a full-review export because print intentionally ignores search, filters, and tone view; it shows
all findings, every available variant, and closed evidence, then restores prior disclosure state.
For every complete inline finding, the viewer also embeds a frozen source window from the exact
review-side commit: the anchored change line plus one available line before and after it, each with
its original line number. The preview displays the file, BASE/HEAD side, full pinned commit SHA, and
the highlighted anchor line. It is derived during `build` and `validate` from the authenticated
40-character pins and is not fetched by the browser, so the generated HTML remains a point-in-time
visual record when a PR receives later pushes or GitHub renumbers lines. The preview is UI context
only; copy controls and `review-comments.md` continue to contain the exact comment Markdown.
At file boundaries, the window contains only the lines that exist. Source bytes that are not safe
ASCII viewer text are rendered as explicit `\xNN`, `\uNNNN`, or `\UNNNNNNNN` escapes without
changing the canonical `source.diff`.

For multi-PR output, run `scripts/leview_multi.py` only after each package's `validate` succeeds.
The aggregate manifest is deterministic for a given package set and uses exact SHA links to infer
stack order. Its root server is the same hardened server asset used for a package, rooted one level
higher; it must render nested package `index.html` files as HTML without making arbitrary artifact
files executable. The aggregate landing page is a navigation aid and must expose every package,
verdict, count, and direct link even when filters are active.

Every built artifact also contains byte-identical `licenses/BSL.txt` and `licenses/APL.txt` copies.
Keep them with `server.py` when moving or archiving a review; a script-only artifact is incomplete.

To scaffold a new artifact:

```bash
python3 "<skill-dir>/scripts/leview.py" init \
  --root . --slug pr5099 --title "DefraDB PR #5099 review" --target-kind github-pr --repository "sourcenetwork/defradb" --target-url "https://github.com/sourcenetwork/defradb/pull/5099"
```

`init` component-opens the repository from the filesystem root, retains/rechecks every ancestor, and
stages below its opened `lreview` descriptor with no-follow operations. It uses native exclusive
rename (`RENAME_EXCL | RENAME_NOFOLLOW_ANY`, `0x14`, on Darwin); it fails closed elsewhere and never
replaces a slug. Before rename, after publication, and after final sync/byte checks it requires the same exact bounded no-follow whole-tree snapshot, rejecting extra/missing/special entries and closing on `BaseException`.
It verifies every file's bytes/mode. A pre-publication failure retains the hidden complete/partial
staging directory; a post-publication mismatch fails and leaves the destination for manual
inspection. Repository/artifact bindings are reverified around publication; the repository parent is
synced where supported, without promising power-loss durability when directory `fsync` is rejected.

The builder deterministically produces `review-comments.md`, `index.html`, a standalone
`server.py`, and the two review-local license copies. Serve any review with:

```bash
python3 "lreview/<slug>/server.py"
```

The server binds loopback port `0`, so the OS atomically selects a port and prints the URL. The generated server requires `dir_fd`, `O_DIRECTORY`, `O_NOFOLLOW`, and `O_NONBLOCK`; it fails closed when they are unavailable, including on Windows. Use
`--port <N>` only when requested and `--open` to launch it. The first import lexically opens the
absolute review root component-by-component, no-follow from the filesystem root, and retains and
rechecks every binding in one private startup anchor until interpreter exit. Reload or re-execution
raises a fail-closed `RuntimeError` before any module or anchor mutation and requires a new process;
the anchor is never replaced or retired in-process. Before socket initialization, each constructed
`ReviewServer` privately owns one duplicate root descriptor and captures bounded, stable
`index.html` bytes and metadata. `main` validates that exact immutable snapshot, then keeps all
post-construction work inside the owning `try/finally` that closes the socket and descriptor. Root
viewer requests use the immutable snapshot; other requests duplicate from the same server owner.
Attached handlers fail closed without the relevant accessor. Descriptor traversal, index selection,
and file-object handoffs use one deduplicated owner; cleanup attempts every close without masking an initiating failure, while retained bindings are rechecked and traversal remains no-follow.
Accepted sockets receive a 15-second I/O timeout. At most 32 requests own worker slots; overload closes before thread creation, and a locked lease transfers each slot exactly once across handoff races and every exit.

For a multi-PR desk, serve `lreview/server.py` after `scripts/leview_multi.py` rather than one
package's server. It binds the same loopback dynamic port and exposes the aggregate root plus nested
package pages. Do not use a generic `python -m http.server` fallback for a complete artifact; if the
hardened server cannot run, report the viewer as unavailable and retain the packages locally.

### 10. Deliver

- Follow repository-specific labels first. Otherwise use `thought:`, `question:`, `nitpick:`,
  `suggestion:`, and `todo:` as described in `references/comment-style.md`.
- Put concrete findings inline on an exact changed line. Put genuinely cross-cutting findings in the
  review body.
- Pin complete-review base/head values to exact 40-character Git commit SHAs and pin `base` to the
  actual merge base of `base` and `head`. For each inline finding, identify whether its anchor is on
  the pinned `base` or `head`; verify that file and line is changed on that side rather than trusting
  a stale working tree.
- Keep the complete verdict coherent both ways: a direct `todo:` requires `request-changes` or
  `blocked`, those verdicts require a direct `todo:`, and a finding-free review uses `approve`.
- If and only if the user explicitly requested GitHub delivery, post only validated, deduplicated
  comments and only the selected tone variant. Otherwise stop at paste-ready local artifacts.
- If authentication or network delivery fails, keep the exact paste-ready artifacts, provide the
  local viewer command, and explicitly say comments were not posted.
- Report the final issue/comment counts, two-clean-round status, tests/reproductions, limitations,
  merge recommendation, artifact path, and source-tree cleanliness.
- For multi-PR delivery, report the stack order, per-PR verdict and comment count, aggregate totals,
  any inherited/duplicate finding links, the exact aggregate command, and one served URL. State
  explicitly that the URL is a local loopback viewer unless the user authorized another host.
