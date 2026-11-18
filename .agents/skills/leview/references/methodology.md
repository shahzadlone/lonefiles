# Leview methodology

Use this reference for full reviews and re-reviews. The `SKILL.md` rules take precedence.

## Contents

1. Recon without comment contamination
2. Exact diff and worktree isolation
3. Independent reviewer brief
4. Present the independent passes
5. Cross-review
6. Orchestrator adjudication
7. Evidence and reproduction
8. Two-clean-round convergence
9. Re-review, delivery, and housekeeping
10. Multi-PR and stacked review desks

## 1. Recon without comment contamination

Fetch only PR metadata, the PR description, linked issue descriptions, and an optional provider diff
preview during finding discovery. Do not open the target PR page; use description-only endpoints.
PR comments, reviews, bots, CodeRabbit, and superseded PR discussions can anchor reviewers and must
remain unread until the finding set is frozen. A provider diff is recon only, never canonical
`source.diff`. Use the mapped historical corpus in `submitted-style.md` as Leview's tone authority. Do not
inspect comments on the current target for style merely because they are available. Only when the
user explicitly asks to create or refresh a reusable tone corpus, inspect that user's attributable
historical comments and map them to saved drafts. A style-only task needs no fresh PR discovery.
During an active PR review, wait until independent findings are frozen and adjudicated;
exclude unrelated comments, other authors, bots, and review noise. A substantive issue noticed then
reopens validation and resets convergence rather than entering the copy silently. Never treat an
arbitrary prior review as a general tone corpus.

Capture:

- title, state, owner/repository/number, base ref and remote base-tip SHA, head ref/SHA;
- additions, deletions, and changed-file count;
- linked issue requirements;
- remote/fork topology;
- comment-delivery capability, checked separately without reading comments.

Prefer public GitHub API description endpoints when unauthenticated. Retain the exact target values
in `target-metadata.md`. This is a human projection rather than a portable provider attestation.
Complete `build` and `validate` acquire the pull metadata again from the exact HTTPS GitHub REST
endpoint and compare `base.repo.full_name`, number, HTML URL, base/head SHAs, and all three diff
counts. They select the first present key (`GH_TOKEN`, else `GITHUB_TOKEN`) from process environment;
an empty selected value is malformed and never falls through, while absence of both makes the
request unauthenticated. They accept only printable ASCII of at most 4,096 characters. The default
opener uses no proxy and loads trust only from OpenSSL's absolute compiled CA file, never its lazy
compiled CA directory, and ignores proxy and `SSL_CERT_*` environment controls. The resolved CA file
and every ancestor must be neither current-identity-owned nor effectively/group/other writable.
Injected openers retain their existing behavior. Neither
credentials nor the provider response are retained. Public failures discard raw exception chains,
request/header state, response bytes, decoded source, full metadata, and sensitive traceback locals.
Do not guess after a failed request: redirect, transport, authorization, status, parse, size, or
parity failures keep the review `draft`. The request obtains PR metadata only and never calls
comments, reviews, or issue-comment endpoints.

## 2. Exact diff and worktree isolation

Never improvise a fetch. Prepare a GitHub PR only with:

```bash
python3 "<skill-dir>/scripts/github_pr_worktree.py" prepare-github-pr \
  --root "/absolute/path/to/repo" --slug "<slug>" \
  --pr "https://github.com/<owner>/<repository>/pull/<number>"
```

`--root` must be a canonical, concrete, non-root absolute repository path with no symlinked
component; relative forms such as `.` are rejected. The helper accepts no arbitrary URL, ref,
remote, Git executable, helper, or flag. It validates the
exact ASCII PR URL and live API response, then constructs only
`https://github.com/<owner>/<repository>.git`, `refs/heads/<validated-base-branch>`, and
`refs/pull/<number>/head`; the pull ref comes from the base repository even for forks. A repository
such as `.github` is valid, while traversal/encoding aliases are not. Deterministically derived,
create-only refs below `refs/leview/<slug>/<run-id>/` live in a helper-owned private bare repository,
not the source repo. Retained state intentionally makes the same repository/slug/PR coordinates
collide on retry until that exact run is safely cleaned up.
Git is found only through the main validator's fixed absolute system search. The resolved executable
and every ancestor must be neither current-identity-owned nor effectively/group/other writable;
root is unsupported. A fresh, bounded, timeout-limited `git --exec-path` probe inherits no
Git/PATH/loader/proxy/HOME/credential controls. Its canonical non-root directory is enumerated twice
through a retained descriptor, each snapshot under a 4,096-entry ceiling. Every regular/symlink root leaf and each
regular/symlink script in the sole supported `mergetools/` subtree has a stable lexical binding and a
trusted resolved regular target/ancestor chain; symlinks point directly to that canonical target.
Unexpected directories, special entries, mutation, or excess fail closed. Exact executable checks
still cover each required fixed/implicitly spawned Git program, especially `git-remote-https` and
`git-ls-tree`. Every
Git invocation pins that canonical directory with `--exec-path` and uses it as the entire child
`PATH`, with no `os.defpath` fallback. The remaining shell-free environment has a private empty HOME/hooks directory,
system/global config disabled, inherited Git/proxy/CA/SSH/askpass controls scrubbed, HTTPS as the
sole protocol, redirects off, empty Git templates, and no filters, fsmonitor, credentials, or submodule recursion. It compares fetched commit tips
byte-for-byte with the live API and computes the merge base. Before source-object import or checkout,
trusted pinned `git ls-tree -r -z --format=%(objecttype)%x00%(path) <head>` runs under a 64 MiB output
ceiling. Its raw NUL-framed `blob|commit`/path pairs are parsed without UTF-8 decoding; malformed
framing, duplicates, leaf/parent conflicts, absolute paths, empty/dot components, and every `.git`
component fail closed. Preparation derives unique parent prefixes and counts unique leaves plus
parents plus root `.git`; explicit empty trees vanish. Blob parents and commit/gitlink directories
are limited to depth 64, the total may not exceed 16,384, and the materialized count must match.
On any exceptional exit after spawn, helper cleanup keeps the leader unreaped while signaling its
private process group with TERM then KILL, makes at most two bounded wait attempts, polls once, and
preserves the initiating `BaseException` while recording cleanup faults or persistent reap failure.
V1 requires Linux directory-fd/no-follow/native-no-replace primitives, usable `/proc/self/fd`, a
canonical nonsymlink ordinary or linked source worktree using SHA-1 format-v0 Git config without includes, and public
GitHub.com objects available through anonymous direct HTTPS. The source `objects`/`pack` directories
and every retained pack/index/keep must be current-UID-owned with no group/other write bits;
shared-writable object stores remain `draft`. Regular source `.git` pointer and `commondir` records,
when present, are limited to 4 KiB; those records and the common `config` must be current-UID-owned,
single-linked regular files. `config` must be UTF-8 and at most 1 MiB. Metadata sends the first present
key (`GH_TOKEN`, else `GITHUB_TOKEN`), rejects an empty selected value, and is unauthenticated only
when both are absent; object fetch stays
anonymous. Bare source roots, SHA-256/config-include layouts,
GitHub Enterprise, custom remotes/protocols, redirects, proxies, custom CAs, untrusted or incomplete
system Git runtimes, macOS, and Windows fail
closed and keep the package `draft`. Imported verified pack/index files remain in the source object
store and become ordinary Git-GC candidates after cleanup removes only the owned mode-`0600`
`.keep`. State is self-authored, not cryptographically authenticated against a malicious same-UID
actor. Cleanup requires no concurrent mutation by another process with the same effective UID;
Linux cannot make final unlink conditional on inode identity, so that race is outside v1's trust
boundary. Cleanup atomically publishes a base-level durable retirement ledger before it retires the
exact worktree/run through a deterministic descriptor-relative explicit postorder stack. Enumeration
charges its global budget at discovery and identity-verified ancestor reopening retains only bounded
temporary descriptors, so depth consumes neither Python recursion nor one descriptor per level;
status and completion reject the ledger. Retrying the
same exact command resumes after process interruption or ordinary source-config drift. Each exact
present `.keep` is removed idempotently; once absent, its pack/index may also be absent through Git
GC. A crash before ledger rename may leave a harmless hidden random temporary ledger sibling for
explicit inspection.

Create the durable raw diff only from the two validated lowercase 40-character commit SHAs with
this exact helper invocation:

```bash
python3 "<skill-dir>/scripts/leview.py" source-diff \
  --root "<repo>" --base "<40-sha>" --head "<40-sha>" \
  --output "lreview/<slug>/source.diff"
```

The helper parses repository/output coordinates lexically, then creates exactly one authoritative
descriptor-bound `ArtifactDirectory` selection and retains it through destination inspection, Git
generation, validation, and publication. It never trusts a path check/preopen followed by a reopen.
It creates an attribute-isolated temporary bare Git metadata directory backed by the original
repository object store, clears inherited Git controls, and runs the canonical diff. Ambient
`TMPDIR`/`TEMP`/`TMP` never choose Leview temporary storage: a descriptor-retained, verified fixed
system temp root (`/tmp`, or `/private/tmp` on Darwin) contains the current-UID `0700` metadata
directory and `refs`; exact single-link `0600` `HEAD` is created no-follow. Their bindings and
states are rechecked, Git uses the inherited descriptor path, and cleanup never follows a retargeted
name. Expected-diff scratch uses the same retained root and trusts its opened file descriptor. It requires
`source.diff` to be absent and refuses every existing entry, including a regular file. It
publishes an absent destination through native exclusive rename; an entry that appears while the
diff is generated wins, and the helper never atomically replaces it. Destination operations are
descriptor-relative and no-follow, with repository/artifact inode bindings reverified around Git
generation, validation, and publication. A generation or publication failure, including a lost
race, may retain the hidden random temporary file to avoid unsafe check-then-unlink cleanup. Move or
remove an old destination or retained temporary only after verifying its identity. Do not pipe,
filter, normalize, or replace that file afterward with provider/derived bytes. A provider `.diff`,
three-dot range, user Git configuration, or post-processed copy is not equivalent. A draft may omit
`source.diff`; whenever it is present, the validator requires two available 40-character Git commit
pins, regenerates the bounded diff through the same helper contract, and compares raw bytes.

Complete-review Git checks anchor discovery to the opened repository instead of mutable path
rediscovery. They retain stable identity/state for a regular `.git` pointer file or a descriptor for
a `.git` directory, descriptor-bind the resolved Git/common-directory component chains and common
`objects` directory, and recheck every binding around Git calls. Ordinary repositories and linked
worktrees follow the same fail-closed contract and have end-to-end prepare, main-verifier, and
cleanup coverage.

Main-validator Git execution is POSIX-only in v1. It ignores inherited `PATH`, resolves `git` from
the fixed system search path captured at import, and requires the absolute resolved executable and
every resolved ancestor to be neither current-identity-owned nor writable by the effective
identity, group, and other. Root is
therefore intentionally unsupported. Every Git child receives a fresh `C`-locale allowlist with the
required isolation variables only; loader/proxy/HOME/XDG/provider/cloud credentials are excluded.
Canonical diff and PR-wide NUL numstat capture share a selector-driven streaming runner. It reserves
the aggregate Git deadline before spawn, checks the 64 MiB ceiling before accumulation or writes,
and promptly terminates/reaps the isolated child process group on limit, timeout, or `BaseException`.
Reject more than 256 findings before Git work. Cache blob sizes, line counts, and changed ranges for
repeated immutable anchors, and cap a validation at 2,048 Git children and 120 aggregate seconds.

The local statistics must match the PR. The full `git diff --numstat -z` stream is bounded before
parsing, never collected through `capture_output`, and uses only trusted absolute Git plus the exact
allowlist environment. Completion rechecks that the remote commits exist locally,
the review head equals the remote head, the review base is `merge-base(remote base tip, remote
head)`, and changed/addition/deletion counts match. It also repeats the exact live GitHub PR metadata
request and requires provider parity. This point-in-time request binds the declared owner/repository
and PR number; offline artifacts remain readable but their self-authored metadata cannot recertify
that identity. If any local or live check is unavailable or differs, repair the selection or remain
`draft`. Use a separate shell-free three-dot diff/stat from remote base tip to head for analytical
PR-scope checks; never substitute it for canonical `source.diff`. For every review, run shell-free `git grep`
against the pinned base plus a direct two-dot diff between pinned revisions to determine whether
behavior is already landed and whether the change is redundant or mis-scoped.

Use the exact helper-created detached worktree. Never delete a broad or unresolved path. Keep build
caches and experiments outside it. Obtain both snapshots only through `worktree-status --worktree
"<exact-helper-created-path>"`; the helper runs the recorded canonical status command in its neutral
environment.
The two `-c` settings disable configured status color and force stable C-style path quoting so
byte-for-byte provenance is independent of local color and `core.quotePath` configuration;
`--ignore-submodules=none` includes tracked submodule state. A complete `brief.md` begins with one
substantive H1, followed by these lines exactly once and in order:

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

It then records `## Initial git status` and `## Final git status`, each with exactly one `text`
fence, no surrounding prose, and the exact tracked-only porcelain snapshot. Use the literal line
`<clean>` for empty stdout. Completion requires both snapshots to be exactly `<clean>`; a dirty
initial tree remains draft even when the same paths are dirty later. Never clean user work.
Complete build/validation also reopens the exact helper state, authenticates its namespace, refs,
SHAs, source-object/imported-pack bindings, and worktree identity, and reruns the canonical final
tracked-only status in the helper's neutral environment. The live payload must equal the recorded
final `<clean>` payload. Separate `status --short --ignored=matching --untracked-files=all
--ignore-submodules=none` stdout must also be empty. Preparation records a state-v2, deterministic,
descriptor-relative worktree-layout snapshot: root and every directory identity plus every raw
relative path/kind, including empty directories and ordinary symlink leaves, feed an exact count and
digest. The snapshot is limited to 16,384 entries and depth 64; root `.git` is the only allowed
`.git`, while nested `.git`/materialized submodules and FIFOs, sockets, devices, or other special
entries reject. Completion and cleanup exact-compare it after both status calls and before
certification, cleanup-ledger publication, retirement, or deletion, catching added, missing,
type-changed, rebound, or mount-changed directories that Git status can omit. The independent bare
manifest and worktree ceilings are each 16,384 entries; cleanup admits their sum plus 64 fixed
helper-layout entries. Missing, stale, fabricated, cleaned-up, rebound, or dirty helper state fails
closed. V1 certifies only helper-backed GitHub.com PR targets as `complete`; branch and commit-range
targets remain `draft`.
`Owned worktree` is a canonical concrete absolute path other than a
filesystem root and contains no `.` or `..` path components. Non-clean snapshots contain only
tracked-entry lines possible from the exact status command; `??` and `!!` entries are invalid
because `--untracked-files=no` excludes them. Parse complete C-quoted and rename/copy path syntax;
retain genuine ` A` plus tracked-gitlink ` m`, ` ?`, and `M?`. ` ?` reports untracked content inside
a tracked submodule and is distinct from invalid outer `??`. Reject duplicate path identities or
Windows-normalized aliases, including case-folded duplicates, reserved devices, alternate data
streams/backslashes, and trailing dot/space components. Every status operand must round-trip canonical Git C-quoting and be a
nonabsolute worktree-relative path without empty, `.`, `..`, or trailing components; rename/copy
source and destination differ. A complete review pins both revisions to available
40-character Git commits and pins `review.base` to the actual merge base. Store durable diffs,
briefs, reviews, evidence, tone adjudications, and every round record below `lreview/<slug>/`, not in
scratch. List every authored durable file once in sorted `review.artifact_manifest`; generated/core
files and `source.diff` are excluded. Bounded descriptor-relative enumeration stops at its cap before
sorting and rejects symlinks,
special/unknown entries, unmanifested files, and unstable snapshots. Canonical `source.diff` is the
sole raw/possibly-non-UTF-8 review artifact, is limited to 64 MiB, and is validated whenever present.

## 3. Independent reviewer brief

Send the same complete brief to at least two isolated first-pass reviewers. Include:

- repository, target, intent, base/head SHAs, worktree, and exact `source-diff` helper invocation;
- explicit prohibition on PR comments and other reviewers' notes;
- read-only/scratch rules;
- relevant checklist sections;
- required finding fields and severity scale;
- a requirement to distinguish PR-introduced from pre-existing behavior;
- permission and expectation to run targeted tests/probes;
- a requirement to identify clean categories, not manufacture padding.

Each saved first-pass artifact uses exact ordered `## Scope`, `## Findings`, `## Clean categories`,
and `## Limitations` sections. Use this finding shape under `## Findings`:

```text
### F1. <short title>
- Severity: Critical | High | Medium | Low | Nit
- Status: NEW | RESIDUAL | PRIOR-UNADDRESSED | RESOLVED-CONFIRMED
- Scope: PR-INTRODUCED | PRE-EXISTING | UNCLEAR
- Location: <file>:<line> | REVIEW-LEVEL
- Side: BASE | HEAD | N/A
- Verification: REPRODUCED | TEST-BACKED | SOURCE-VERIFIED | NOT-REPRODUCED
- Finding: <observable behavior>
- Impact: <concrete consequence>
- Evidence: <trace, command, or artifact>
- Fix direction: <concrete>
- Regression: <what fails before and passes after>
```

Use raw exact `None.` for a clean `## Findings` section; only empty lines introduced at section
boundaries may surround it. Case variants, a missing period, padding, emphasis, and links are not
aliases. Otherwise continue `F2`, `F3`, ... with no gaps or
leading zeroes and keep every field in the shown order. `Status` is optional for ordinary reviews;
when present for a re-review, it immediately follows `Severity`. Titles and all field values are
substantive.

Structured records reject raw HTML/comments outside code and require matched backticks. Their one
substantive H1 is first substantive content; declared canonical metadata follows it before the first
required H2. Outside code and escaped syntax, accept adjacent inline links with supported titles,
full/collapsed/shortcut references backed by exact single-line definitions with optional supported
titles, and HTTP(S) angle autolinks. Validate every definition destination, count only active uses for
tone parity, and feed the same parse to rendering. Inline/reference display labels are single-line
and visibly nonempty under that renderer; CR/LF, renderer-empty labels, and empty-label
definition-shaped lines are invalid. Reject duplicate normalized definitions and
empty/whitespace/relative/non-HTTP(S), malformed/unconsumed, or next-line destinations. The
supported renderer alone supplies visible text for substantive/disclosure, canonical `None.`, and
verdict-coherence checks. Canonical metadata, enum tokens, and fence language/indentation preserve
exact raw spelling and layout; normalized aliases are invalid.

Reviewers form their own opinion. Do not seed one with another's findings. Continue useful local
orientation while reviewers run in parallel.

Prefer two isolated `gpt-5.6-sol` reviewers at `xhigh` effort. If that exact model is unavailable,
use the newest available GPT-5.6+ coding model at the strongest practical effort before substituting
another family, and disclose the exact substitution. Additional Claude Opus/Fable, Kimi K3, Astra,
or newer frontier auditors are useful supplements when accessible, but model diversity is not a
blocker and no unavailable model may be claimed. When the user requests using a supplemental model
through its remaining session or token allowance, continue substantive audits until convergence or
the provider explicitly reports exhaustion. Quota exhaustion is a limitation, not a clean result.
If the Kimi CLI fails only because its default share/log directory is read-only, give that process
an exact private mode-`0700` scratch directory through `KIMI_SHARE_DIR`. This repairs local logging
only; it does not supply network access or authentication. Retain an actual model response before
declaring Kimi participated, and remove the exact scratch directory after its durable output is saved.

Every declared first-pass reviewer or specialist remains in the active set through both final clean
rounds. If a participant genuinely cannot continue, the review remains draft; do not erase its
first-pass record to certify completion.
The two primary reviewers share the same requested/selected model declaration exposed by the
orchestration surface and `xhigh`-or-stronger effort. Model, effort, and substitution values are
author-recorded, not provider-signed; completion certifies workflow/artifact consistency, not actual
backend routing. Generated Markdown/HTML always show this disclosure. Supplemental
specialists and the orchestrator may record an exact provider-specific reasoning-effort slug,
including `not-applicable` when their provider exposes no effort knob. That value is declared metadata, not
free-form explanation: never use recovery/unknown prose, and retain it unchanged across rounds.
Complete model and reasoning-effort identifiers use exact lowercase productions without case
normalization; the no-substitution sentinel is exactly `none`.

Treat each agent's final completion result as its canonical review; do not inspect raw transcripts
or internal traces. If it is malformed, ask the same agent to reformat it without changing any
substantive finding. Avoid repeated polling while continuing useful local orientation.

## 4. Present the independent passes

Before cross-review, present both saved reviewer outputs plus the orchestrator's verified scope and
convergence notes. Keep the passes distinct. This is a checkpoint for visibility, not an invitation
to stop the evidence, cross-review, adjudication, or clean-round workflow.

## 5. Cross-review

Relabel Reviewer A's `F1..Fn` as `A1..An` for Reviewer B, and Reviewer B's `F1..Fn` as `B1..Bn`
for Reviewer A. Inline the opposing pass into the prompt and state that it is the other reviewer's
work. Save Reviewer A's grading of B as `cross-review-a.md` and Reviewer B's grading of A as
`cross-review-b.md`. Ask the original reviewers to grade the other set in parallel:

```text
### A1. <optional short restatement>
- Verdict: AGREE | PARTIALLY AGREE | DISAGREE
- Factual reasoning: <substantive>
- Severity reasoning: <substantive>
- Scope reasoning: <substantive>
- Evidence still needed: <substantive>
```

Each cross-review has exact ordered `## Verdicts`, `## Most valuable`, and `## Drop or downgrade`
sections. Verdict IDs are consecutive and unpadded, every metadata key occurs once in the shown
order, and every reasoning value is substantive. Use `None.` under `## Verdicts` exactly when the
opposing first pass has no findings, under the same raw-sentinel rule above.

Point directly at meaningful disputes: confidentiality versus availability, reachable versus
theoretical, receiver-side defense versus authoritative gate, data loss versus presentation drift,
and PR-introduced versus pre-existing. Require concrete scenarios and willingness to concede.

A complete review contains both `cross-review-a.md` and `cross-review-b.md`, or one mutually
exclusive validated `cross-review-skip.md`. Skip only when the final finding list is empty, both
primary-reviewer `## Findings` sections are `None.`, the passes already converge, and the
orchestrator independently verified every load-bearing claim. A rejected or merged primary
candidate still requires performed cross-review. Record `## Reason`, `## Convergence`,
`## Orchestrator verification`, and `## Offer`. Never skip when any finding remains, including any
direct `todo:`.

## 6. Orchestrator adjudication

The orchestrator reads the full diff and surrounding code, verifies contested and load-bearing
claims, and owns the final decision. Do not vote-average agents.

For every accepted finding confirm:

1. The cited behavior is real.
2. The location is current and in a changed file/hunk when an inline anchor is required.
3. The impact matches the reachable behavior.
4. The severity and repository label are honest.
5. The PR scope is known.
6. The fix/test direction is actionable.
7. It is not a duplicate of another finding.

Classify impact before assigning severity: confidentiality/security bypass, data integrity,
defense in depth, availability/liveness, test adequacy, or process/framing. Receiver acceptance
alone does not prove that an attacker can read protected data. Record how each dispute resolved and
why, including any concession or changed severity.

Consolidate related symptoms when one underlying fix owns them, but retain distinct findings when
they have independent causes or fixes. Record validated-issue count separately from final-comment
count when consolidation makes them differ. `adjudication.md` uses exact ordered
`## Accepted findings`, `## Rejected or merged`, `## Issue accounting`, and
`## Merge recommendation` sections. Its issue-accounting section binds every final finding in order:

```text
- R001: `2` - <substantive consolidation rationale>
```

Each count is positive, each final `Rnnn` occurs exactly once, and the counts sum exactly to
`review.validated_issues`. When the finding list and validated count are both zero, use only raw
exact `None.` under the same boundary-only rule.

Present the consolidated, line-numbered handoff as Must-fix, Should-fix, Low/follow-up, Nits, and
Confirmed-resolved as applicable. Revise the merge recommendation if a downgraded finding invalidates
an earlier stance. Include exact fix code and a before/after verification test for the highest-value
items when useful.

For a complete review, enforce verdict coherence both ways: any direct `todo:` requires
`request-changes` or `blocked`; either verdict requires at least one direct `todo:`; and zero
findings requires `approve`.

## 7. Evidence and reproduction

Empirical evidence outranks argument. Choose the lightest decisive probe:

- exact unit or integration test;
- a minimal standalone reproducer;
- compile/link/ABI/symbol inspection;
- race detector, sanitizer, static analyzer, or linter;
- controlled fault injection or allocation/error-path probe;
- before/after base comparison;
- a source trace with explicit call chain when runtime execution is unavailable.

Put each reproduced/test-backed finding's commands, per-command exit statuses, bounded relevant
stdout/stderr, observation, and limitations in one structured finding-specific `.md` or `.txt`
record at a canonical `evidence/...` path. Its ordered sections are `## Commands`, `## Exit status`,
`## Output`, `## Observation`, and `## Limitations`.

For each JSON command, use a matching `### Command N` subsection containing exactly one standalone
fence. Command fences may be unlabeled or `bash`, `console`, `sh`, or `shell`; the payload must equal
the JSON command exactly. The matching output subsection contains exactly one unlabeled, `console`,
`log`, or `text` fence with bounded observed output. After optional boundary blank lines, exit status
contains only contiguous raw lines exactly ``- Command N: `<status>` ``, with consecutive unpadded
`N` and unpadded decimal status `0`-`255`; visible/rendered Markdown is not the grammar. Fence
language and indentation likewise use the exact raw accepted form; trimming, case-folding, or
reindenting does not make an alias valid. Output and observation must be finding-specific, not
placeholders such as `clean`, `done`, `passed`, `reproduced`, `success`, or `tested`. Keep probe/test
source in `artifacts`, separate from the evidence `record`.

Retain any small test or probe source required to make the command reproducible. Avoid secrets,
machine-specific credentials, huge logs, and unrelated output. `review.json` and every authored,
manifested or generated review-text artifact are limited to 8 MiB, ASCII-clean, and
LF-only. `source.diff` is the sole raw exception: it may contain non-UTF-8 bytes and is capped at
64 MiB. A manually reproduced finding should name the observed result, not only the command that
was attempted.

Bundled server/license inputs use the same preallocation boundary: open them no-follow through the
exact retained skill-root chain, require a stable regular file no larger than 8 MiB before reading,
perform a bounded read, and recheck the file state, selected name, and ancestor bindings.

Use these final verification states:

- `reproduced`: a minimal manual operation showed the behavior.
- `test-backed`: an existing/new test or deterministic tool showed the behavior.
- `source-verified`: the complete reachable path proves it, but runtime reproduction was impractical.
- `not-reproduced`: still a hypothesis or blocked by missing evidence. Do not emit as `todo:`.

Document platform/tool limitations. Do not claim a runtime, architecture, browser, or operating
system was tested when it was only reasoned about.
For schema 7, retain evidence status and full execution provenance internally. Public comments
state the supported behavior directly without a mandatory probe/test preamble. Source-only runtime
claims disclose what was not exercised, and every version retains material setup/platform limits.
Set schema-7 `verification.claim_kind` to `behavioral` or `non-behavioral`. Pure prose/policy/intent
findings make no execution claim and need no runtime disclaimer; they still need source evidence
or a clearly stated unresolved premise. A runtime or build claim stays behavioral regardless of
file type. Bind this classification in the tone preamble and justify it in `## Evidence basis`.
Do not turn reproduced behavior into a guess, invent a personal test history, or drop evidence that
the author needs to assess the defect. Schema 6 keeps its historical disclosure checks.

Code spans and active links are mechanical parity checks, not proof of semantic equivalence. For
every complete finding, `tone/<id>-tone-pair.md` SHA-256-binds the exact direct/question strings,
plus Casual in schema 7, and records `EQUIVALENT`. Adjudicate behavior, impact, scope, fix, and
regression; schema 7 adds `## Evidence basis` for certainty and material limitations. Metadata may
not recur or conflict inside those sections. Changed copy invalidates the hashes.

## 8. Two-clean-round convergence

After adjudication, create an expanded known-issue baseline. Each new round receives the full
baseline and must hunt only for genuinely new issues while still sweeping the whole change.
Preserve every round and list it chronologically in `review.clean_rounds` despite that compatibility
key's name. Manifested `rounds/` files and JSON records match exactly, so a later dirty or accepted
candidate cannot be omitted. Preserve each round's accepted-candidate count while validating the
sequence. Baselines never decrease: the next round keeps the same baseline after no acceptance and
uses a strictly larger baseline immediately after any acceptance. The last baseline equals final
adjudicated issue accounting, and the final two clean rounds occur after every dirty round.

A clean round requires zero new actionable issues from:

- the orchestrator;
- both independent reviewers;
- every specialist assigned to the review.

Run at least two consecutive clean rounds. Each selected auditor must be clean in both. Every focus
starts exactly `whole diff:`, contains at least three distinct comma-separated positive axes, and
does not use `except`, `exclude`, `excluding`, `narrow`, `not`, `only`, or `partial` to narrow the
sweep. Between the final rounds, every auditor replaces at least two old axes with at least two new
axes, for example:

- Round A: `whole diff: semantics, data fidelity, authorization, error behavior, and tests`.
- Round B: `whole diff: ownership, concurrency, FFI/API, build, CI, and platform compatibility`.

A narrow test rerun is evidence, not a clean review round. If an auditor reports a candidate:

1. Validate it against code and base.
2. If duplicate or false, record why and keep the clean counter.
3. If real, add it to the baseline, reset the global counter to zero, and require every active
   auditor to complete two fresh clean rounds.

For every numbered round candidate, add the matching `### Candidate N` adjudication with ordered
`Verdict` and substantive `Reason` bullet fields. Use `ACCEPTED`, `REJECTED`, `DUPLICATE`, or
`MERGED`. An accepted candidate always makes that auditor's round dirty; a dirty result always has
at least one accepted candidate. With zero candidates, both `## Candidates` and `## Adjudication`
   say raw exact `None.` under the same boundary-only rule; unnumbered issue prose cannot certify a clean round.

Record auditor, role, model, reasoning effort, exact substitution (or `none`), focus, baseline issue
count, known-comment count, candidates, adjudication, result, and limitations in the unique
`rounds/round-<NN>-<auditor>.md`. Include a whole-diff sweep summary and enough candidate detail to
audit the clean/dirty decision; a retrospective placeholder is not proof of convergence.
All declared first-pass participants appear in both final rounds, and declared model/effort/substitution
metadata stays identical for every auditor across those rounds.

## 9. Re-review, delivery, and housekeeping

For a re-review, never reuse, mutate, or nest inside the prior package. Create an immutable sibling
slug such as `pr5099-r2` or `pr5099-20260808-05bb6e1`, reference the prior sibling read-only, and
compute the delta with validated prior/current 40-character SHAs passed as separate
arguments to a shell-free `git log --oneline` call. Recompute the base when a base-branch merge
inflates the apparent diff. Map new commits to prior findings, but verify at current HEAD whether
each claimed fix is complete, residual, redundant, or regressed; neither an intermediate commit nor
its message is proof.

Check repository contribution/review rules before choosing labels. Test GitHub delivery capability
early, but only post after the final baseline and two clean rounds under explicit applicable delivery
authorization. Follow `delivery.md`; prior scoped authorization in the active session remains valid.
Publish one selected style, Casual by default for new reviews. Prefer inline comments on exact
changed lines; use review-level comments for genuinely cross-cutting issues.

For `build` and `validate`, CLI normalization is lexical only; the one artifact selection opens each
component from a filesystem-root descriptor and retains/rechecks every ancestor, repository,
`lreview`, and slug binding. All later access is descriptor-relative/no-follow, pathname preflight is
not a trust boundary, and missing secure primitives fail closed. Run `init` before creating the slug
folder; it is the creator and refuses an existing destination. `init` component-opens the repository
and retains every ancestor. It uses native exclusive rename on Linux and macOS when available
(`RENAME_EXCL | RENAME_NOFOLLOW_ANY`, `0x14`, on Darwin), fails closed elsewhere, and never
replaces an existing slug. Enumeration stops at the cap before sorting. Immediately before rename,
after publication, and after post-publication sync/byte checks it boundedly enumerates
the entire staging tree through no-follow descriptors and requires the exact same expected root and
child entry snapshot: no extra, missing, symlink, special, or changed entry is allowed. Traversal is
descriptor-owned and closes on `BaseException`; files remain byte/mode-validated. A pre-publication failure retains its hidden complete
or partial staging directory; a post-publication mismatch fails and leaves the destination for
manual inspection. `init` syncs the repository parent around `lreview` creation/publication when the
filesystem supports directory `fsync`; namespace atomicity is not a power-loss durability promise
where it does not. A successful `build` write publishes each file atomically and writes
`index.html` last; the complete build is not transactional, and a failed per-file write may retain a
hidden random temporary output. On POSIX, `validate` requires exact mode `0755` for generated
`server.py` and `0644` for every other generated output, including license copies, and its retained
final-state checks detect mode mutation. After every successful descriptor open/dup, establish ownership
before fallible identity/`fstat` work and close it on every abnormal exit. Serve with generated
`server.py`, which binds loopback port `0`.
The first import lexically opens the absolute review root component-by-component, no-follow from the
filesystem root, and retains and rechecks every binding in one private startup anchor until
interpreter exit. Reload or re-execution raises a fail-closed `RuntimeError` before any module or
anchor mutation and requires a new process; the anchor is never replaced or retired in-process.
Before socket initialization, each constructed `ReviewServer` privately owns one duplicate root
descriptor and captures bounded, stable index bytes and metadata. One outer owning `try/finally`
closes its socket and descriptor on every post-construction exit. Root viewer requests use that
immutable snapshot; other requests duplicate from the same owner, and attached handlers without the
relevant accessor fail closed. Traversal, directory-index replacement, raw-FD/file-object transfer,
and response-source return use one deduplicated ownership protocol. Cleanup attempts every distinct
close without masking an initiating `BaseException`. Accepted sockets have a 15-second timeout; a locked 32-slot lease
closes overload before thread creation and releases exactly once across start handoff races and every
worker exit. Generated
`review-comments.md` backslash-escapes every ASCII punctuation character in evidence record/artifact
link labels while percent-encoding confined destinations separately. The viewer provides a
visible-on-focus skip-to-report link, omits empty scope groups, and shows an explicit
no-filter-results state. Its print control is labeled as a full-review export because print
intentionally includes all findings and every available tone variant regardless of active search, filters, or
tone view, expands closed evidence, and afterward recloses only the disclosures that were previously
closed.

Before handoff:

- run the Leview artifact validator;
- when distributing/installing the Leview skill itself, copy its whole self-contained directory and
  retain bundled `licenses/BSL.txt` and `licenses/APL.txt`, never only the executable files;
- confirm the generated `lreview/<slug>/` artifact also contains byte-identical
  `licenses/BSL.txt` and `licenses/APL.txt`; archive or move the complete directory, never a lone
  `server.py`;
- confirm all copied comments retain their Markdown backticks;
- confirm final counts and clean-round metadata;
- compare helper state with `brief.md`, run `worktree-status --worktree <exact-path>`, and stop rather
  than delete when dirty or ambiguous;
- if an explicitly owned scratch file lands inside the worktree, resolve and validate its exact
  path, then remove only that entry without a glob; stop when ownership is ambiguous;
- run only `cleanup-github-pr --worktree <exact-path>`; it descriptor-verifies private state/ref/SHA
  ownership and removes only the clean owned run without force. There are no source-repository refs;
- prove tracked source is pristine;
- preserve unrelated user changes and untracked files;
- state exactly what was and was not posted.

External delivery requires an explicit user request. A request to review, audit, or draft comments
does not by itself authorize posting, submitting a GitHub review, or mutating the PR. Without that
authority, generate the same validated paste-ready package and stop locally.

## 10. Multi-PR and stacked review desks

Treat a list of PRs as independent reviews plus one navigation layer. Fetch metadata and descriptions
for every PR, then build stack edges only from exact base/head SHA equality. Review the earliest layer
first when the graph is unambiguous, but keep each PR's two-dot diff, helper worktree, reviewer set,
evidence, cross-review, adjudication, and clean-round history separate. A combined diff is orientation
material only and is never the canonical source of a finding.

After each PR's independent finding set is frozen, compare adjacent layers for inherited behavior.
Attribute a duplicate to the earliest introducing PR and cross-link later packages as residual or
pre-existing; retain a later comment when the later change alters reachability, severity, or the
required fix. Cross-review every PR independently, including any explicitly requested named model or
family. The aggregate is complete only when every package is complete and the aggregate manifest
passes its own link, stack-order, count, and server smoke tests.
