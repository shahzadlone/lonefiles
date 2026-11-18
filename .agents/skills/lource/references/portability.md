# Provider-neutral use

Use the canonical `lource` and `lource-standup` skills from the shared
library. A client can pass the requested mode and arguments through its native
UI or read the same guides directly. Private evidence stays in the data
directory. Preserve any independent review's discovery boundary across clients.

## Tools are adapters, not the workflow

Use available read-only GitHub tooling, a connector, an API client, or a local
export carrying equivalent evidence. The bundled client supports environment
tokens and optionally an authenticated `gh`; `gh` is not required for archive
queries or imported standup data. A client without shell access can work from
the Markdown references and a supplied export. Report the unavailable evidence
rather than inventing a tool result.

For local work, use whichever evidence the user actually has: any AI's session
exports, local Git activity, a work journal, pasted previous updates, task notes
or user-confirmed meetings/investigations. Optional provider-specific readers
must emit the same neutral records. Missing Claude or Codex history is normal;
never interpret it as no work or force the user onto either product.

## Neutral work-record format

An adapter or another AI may provide a JSON file with `schema_version: 1`,
`principal`, `window`, `records`, and `coverage`:

```json
{
  "schema_version": 1,
  "principal": {"display_name": "Shahzad Lone", "github_login": null},
  "window": {"since": "2026-10-26", "until": "2026-10-29", "timezone": "America/Toronto"},
  "records": [],
  "coverage": {"available_sources": [], "missing_sources": []}
}
```

Each record has a stable `id`, `kind` (`pr`, `review`, `issue`, `commit`,
`session`, or `manual`), a free-form `provider`, `repository` when known,
`title`/`summary`, `number` when applicable, `state`, an `occurred_at` timestamp
when available, `evidence_urls`, and `requires_confirmation` when the evidence
establishes intent or a candidate rather than completed work. Session providers
are not a fixed enum. Preserve Source-versus-personal classification and the
original evidence identity when transforming another provider's format.

Preserve attribution separately from the object's state. The bundled adapter
uses `role` values `author`, `reviewer`, and `requested-reviewer`; other adapters
may provide equivalent explicit relationships such as `commenter` or
`updated-only`. An `actor` identifies the person, commonly by GitHub login,
when it differs from or clarifies `principal`.
For a review, keep its submitted `verdicts`/`review_state` separate from the
underlying `pr_state`. A requested review is pending work, not a submitted
review. A merged PR does not establish that its reviewer authored it. Existing
adapters may encode the relationship in `kind` and activity `state`; preserve
that meaning rather than copying only the object's open/closed/merged state.
Keep `source_scope` (`source`, `personal`, or `unknown`) and explicit source-work
confirmation when available. Unclear attribution, updated-only activity or
unclassified work remains a candidate requiring confirmation, not a completed
standup bullet.

Do not fabricate timestamps, authors, completion, issue numbers or provenance
to fill the schema. Use null or omit an unknown optional field. A neutral
import is evidence supplied by that adapter/user, not an authenticated GitHub
attestation. The assistant still verifies scope and attribution before drafting.

Keep the original export window as `source_window` when selecting a different
period. Timestamp bounds use inclusive `since` and exclusive `until`; date-only
bounds include both calendar dates in the export's stated timezone. Without an
item timestamp, an export wholly inside the requested period can establish its
time scope. Exclude a disjoint export; overlapping or unknown bounds leave the
item's period unverified and require confirmation. Never relabel an old untimed
item as verified work from the requested week.

An item's `occurred_at` may be an offset-bearing timestamp or a calendar date
in the selected timezone. A naive/invalid timestamp remains an explicitly
reported candidate. Keep unknown manual/journal scope visible with its summary;
do not label it personal solely because it lacks a repository. Explicit
`source_scope: personal` or `unrelated` is excluded. `source_scope: source` or
`source_work_confirmed: true` conveys supplied Source-work classification.

Coverage keys are additive. Preserve adapter-specific evidence, and report
available/missing sources plus collected/not-collected categories explicitly.
The bundled helpers also report excluded periods, ambiguous scope/time and
import provenance. A review request is not period-bounded submitted activity;
GitHub search can lag and does not cover every contribution category.

## Privacy and upkeep

Store user-specific cache/checkpoint data under `LOURCE_DATA_DIR`, defaulting to
`~/.local/share/lource`, separately from reusable skill instructions. Keep it
private. Do not put credentials into the skill, source ledger, export or reply.
Only relevant Source work reaches a standup draft; no raw prompts or personal
activity. When adapting the skill to another client, preserve these boundaries
and the distinction between collection coverage and interpreted rule coverage.

## Neutral source-archive records

Work/activity records above are separate from normalized historical evidence.
For `archive.py import`, supply JSONL objects with:

- `key`: `<kind>:<GitHub numeric id>` for `pr`, `issue_comment`, `review_comment`,
  `review`, or `commit_comment`; `commit:<40-or-64-character hex SHA>` for Git.
- `kind` matching the key, string `body`, optional original `author`, `bot`,
  `url`, and original timestamps. Preserve unknowns rather than invent them.
- `repository`: `owner/name`, or a GitHub URL from which it can be inferred.
  Explicit repository/URL disagreement is rejected. Collection and tombstones
  remain scoped by repository.
- Positive integer `pr` for PRs/reviews/PR comments. A related ordinary issue
  comment instead uses `pr: null` and a positive `issue_number`; never label it
  a PR. Commit comments need no PR number.
- `body_format: rendered_text` for rendered evidence; preserve that distinction
  from original Markdown. Inline comments may retain path/line/diff-hunk,
  commit and reply identifiers; reviews retain their submitted state.

Imports are untrusted source claims with a retained manifest (input SHA256,
source, claimed scope/completeness and time). They do not confer API attestation
or semantic-read coverage. Source IDs and version hashes survive a move to a
different AI or collection tool; read receipts are separately verified against
the current body and preserve earlier versions.
