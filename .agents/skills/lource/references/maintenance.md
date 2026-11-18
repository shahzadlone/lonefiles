# Refreshing lource without losing older conversations

The archive and installed rules are separate. A complete download is not a
complete interpretation; a high PR number proves neither. Store private state
under `LOURCE_DATA_DIR` (default `~/.local/share/lource`). Any AI or equivalent
read-only tooling may perform this workflow. In the commands below,
`<skill-dir>` is the shared lource directory and `<data-dir>` is the private
data directory. Store derived rules, ledger entries, snapshots and reviewer
notes under `<data-dir>/references/`.

## Collection

The optional helper is `python3 <skill-dir>/scripts/sync.py`. It supports
environment GitHub credentials or an authenticated `gh` as an adapter. A full
recheck uses `--full`. A client without these tools may import equivalent
normalized JSONL into `scripts/archive.py import` and retain collection coverage.
Imports retain a source/hash/scope manifest; claimed completeness is recorded
as a claim and never sets the API-reconciled checkpoint. The normalized archive
schema is documented in portability.md.

Collect every API-visible open, closed and merged PR description; conversation
comments; inline review comments including replies; review bodies/states;
repository commit comments; and reachable commits on the default/branch/PR refs.
Repository-wide comment endpoints must be filtered against the PR inventory so
ordinary issue comments do not masquerade as PR comments. Read review bodies
separately; inline comments alone do not contain them. Fully paginate every
listing, including per-PR reviews. Do not rely on search's 1000-result cap.

Pin source content by object identity and content hash, preserving previous
versions. Reconcile PR conversation/inline comment counts against individual PR
details and record every missing/failed request. Tombstone a disappeared object
only after a complete successful listing of its scope; retain its old version.
REST does not expose every resolved/outdated thread property, unsubmitted
reviews or previously deleted content. Record those limitations rather than
inventing completeness of inaccessible history.

The helper revisits each selected PR's conversation/inline comment listings as
well as reviews. It confirms a missing object through an individual HTTP 404
before tombstoning; a shifted page alone is insufficient. Mismatched final
counts trigger bounded affected-PR rechecks. Repeated repository activity can
still leave a partial run rather than an atomic snapshot. Transient transport
failures have bounded retries honoring Retry-After; longer limits return saved
progress. After a failed full scan, `sync.py --resume` reuses verified closed
PR scopes while rechecking changed/open scopes. `--full` starts a fresh scan.

Relevant ordinary issue comments may be retained as explicit context using
`issue_number` and `pr: null`. Selected issue numbers in `context_issues` are
revisited separately; they never count as PR conversations. Current advertised
Git refs and their tips are retained in `git_reference_inventory`; unreachable
commits become inactive while their earlier messages/versions remain archived.

## Incremental updates

- Start from the last successful collection cutoff with a 24-hour overlap for
  comment deltas. Deduplicate by object identity and version, not title or text.
- Enumerate the full PR inventory again, so older PRs with new activity remain
  discoverable. Revisit changed PRs and all open PRs.
- Revisit an additional rolling set of the oldest verified PRs (50 by default),
  regardless of PR number or updated timestamp. This catches old review-body
  edits and deletions that may not advance a comment stream timestamp.
- Periodically run a full recheck. Rolling verification means some edits can
  remain undetected until that PR is revisited; do not claim instant detection.
- Compare current refs and context/source pins; inspect changed shared guidance
  even if its filename changed. Extract changes into the data directory's references instead
  of adding a dependency on the old live file or anchor.
- Advance the collection cutoff only after all required pages, review scans,
  comment-count reconciliation and Git-history collection succeed. Partial
  runs save their evidence/progress but never replace a successful cutoff.

The checkpoint should expose repository, collection start/end, highest PR seen,
PR inventory count, review coverage, count mismatches, per-PR verification age,
reachable commit cutoff and blind spots. The helper retains per-PR verification
state and a last-attempt report. Use `archive.py status` for current counts.

## Interpretation and rules

Read every new/changed substantive human body fully, with the surrounding thread
needed to understand replies and retractions. Account for all records: interpreted,
exact duplicate linked to an interpreted source, non-substantive, automation
excluded as policy authority, or unread. Merely hashing or keyword-scanning a
body does not count as interpreting it. Keep automation in the raw archive;
read it when human replies rely on it. Scan every PR and unique reachable commit
message for explicit agreements as well as comments, with duplicates accounted.

For each advice item retain a stable ID, actionable paraphrase, original author,
source object/URL, short exact evidence quote, scope, classification, rationale,
adoption status, related replies, and supersession/contradiction links. Classify
as explicit policy, preference, scoped advice, one-off defect, historical or
context. A high-frequency suggestion, resolved thread, approval or merge does
not automatically establish policy or implementation on main.

Verify quotes against the archived exact body and verify source URLs/IDs. Check
the latest relevant code before treating a historical implementation diagnosis
as still present. Explicit current Rust house rules outrank older mechanisms.
Keep rejected advice and retractions searchable. Source author statements may
describe draft/proposed architecture; a PR merged into a stack branch is not
proof it shipped on main. State that distinction in the ledger.

Apply current evidence to the private rules and ledger without introducing a new sign-off
gate. If actual sources conflict, preserve the conflict and follow the user's
instruction hierarchy; ask only if the conflict changes a necessary decision.
Update the short daily digest, comprehensive notes and machine-readable ledger
together. Keep generic advice and one-off bug inventories out of the daily digest.

Record exact source-body hashes in analysis receipts. Import verified receipts
with `archive.py receipt <file>`, using `records` entries containing `key`,
`body_sha256` and a disposition. A changed body invalidates its old analysis
receipt. Separately reevaluate context-sensitive claims when head/anchor changes
even if the comment text is unchanged. Report that review explicitly; a body
receipt alone does not attest current code correctness.

Use `archive.py pending` and `archive.py changes` for the durable backlog,
including edits captured in a failed earlier run. `archive.py versions <key>`
exposes earlier payloads and transition history. A normal body receipt clears
matching created/body events. Metadata, reactivation and tombstone events need
explicit context review: a receipt with matching `object_sha256` and
`context_reviewed: true`, or `archive.py ack <event-id> --reason <review-result>`.
Acknowledging a context event does not create a body-read receipt.

Claims retain source-body, title, object and supporting-context hashes. Run
`scripts/ledger.py --strict` after changing the ledger. `rules.py` reports
current/changed/inactive/missing/unverified evidence; `--current-only` filters
historical or unverifiable sources. Preserve changed claims as history until
they are reread and corrected; do not silently replace their expected hashes.
Generated Markdown notes and coverage.json are dated snapshots. Live
`archive.py status` reports current body/context gaps and flags stale stored
checkpoints. Regenerate coverage with
`archive.py coverage --output <data-dir>/references/coverage.json` after review.

Completed receipt dispositions are `interpreted`, `non-substantive-read`,
`automation-excluded`, `structural-excluded`, and `duplicate-of-interpreted`.
The duplicate form must identify an already interpreted identical body through
`duplicate_of`. Unread/pending/metadata-only rows are never completed receipts.
Status distinguishes all accounted bodies from actual interpreted bodies and
reports legacy incomplete receipt rows without counting them as coverage.
Automation exclusions require a recorded bot or a recognized Git bot author;
nonempty structural exclusions require the verified `generated-merge-heads-only`
reason and matching generated text. Exclusion reasons, duplicate links and the
receipt file's SHA256 are retained.

The initial public corpus also has a separate text-collection checkpoint:
review text for PRs beyond the anonymous REST quota was collected from public
conversation pages. Those records are marked `body_format: rendered_text`,
with strike-through and link destinations retained. They are usable evidence,
but do not establish byte-identical original Markdown, all empty-review states,
or REST count reconciliation. Keep that text checkpoint separate from the
stronger API-reconciled collection cutoff; never silently promote one to the
other. An authenticated full refresh can reconcile the latter later.
Ten inline-derived summaries were subsequently verified empty through REST and
corrected, retaining their original versions and canonical inline sources.
Collection corrections are not evidence that an author edited or retracted a
statement. Keep the correction basis separate from actual source edit history.

## Source portability and audit

Maintain extracted source snapshots/pins for the Go contribution baseline, Rust
working agreement, and upstream standup behavior. The standup source may be read
from a local checkout; no live private-repo dependency is required to invoke it.
Future AI/session adapters emit the neutral records in portability.md and must
preserve the same facts, privacy, time boundaries and coverage disclosures.

Retain actual model-review artifacts when another model participated. Record
the requested model/effort and successful provider-reported model use. Failed,
rate-limited or empty calls are not completed consultations or analysis. Model
choice is an implementation detail of upkeep, never a dependency for lource use.
