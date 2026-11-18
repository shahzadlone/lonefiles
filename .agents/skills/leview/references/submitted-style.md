# Style learned from submitted reviews

Use for phrasing only. Historical defects, discussion outcomes, and approvals are not evidence
about a future PR. Do not read a current target's discussion during independent discovery.

## Corpus and attribution

The October 2026 refresh inventoried 39 saved review packages across 19 targets: DefraDB PRs 5097,
5099, 5109, 5119, 5136, 5137, 5143, 5144, 5145, 5146, 5147, 5189, 5194, 5235, 5251, 5318, 5326,
5339, and private testo.rs PR 1. It also compared the earlier `PR_REVIEW5097.md` draft and preserved
the original 51-item PR #5099 mapping. Attribution uses both GitHub login `shahzadlone` and numeric
user ID `30120428`, consistent with the saved corpus and local fork remote.

The retained snapshot contains 193 account-owned objects: 151 inline comments, 40 review events,
and 2 issue comments. Manual mappings cover 101 comparison units and 108 distinct posted bodies;
one body can combine findings. The remaining objects are accounted for as 16 conversation-context
items, 36 remarks without a confident saved-draft match, 26 empty review events, and 7 approval-voice
examples. These remaining objects do not establish additional draft transformations. Quoted author
text, other users, bots, and unrelated remarks are not Shahzad's own wording authority.

Scope limits matter: GitHub CLI was signed out, and anonymous repository-wide inline pagination hit
a rate limit after 46 full pages. A bounded replay also hit the limit. All permalinks in the retained
51-item mapping were present, and every public target's review-event endpoint completed, but the
inline collection is not certified complete. No posted objects were captured for 5189, 5194, or
5326; that is not proof none exist. Private testo.rs history, deleted comments, and earlier versions
of edited bodies were unavailable. Do not claim an account-wide or all-time exhaustive comparison.

Full snapshots, exact drafts, current posted bodies, per-target coverage, unmatched-object accounting,
and manual mapping decisions live in the originating workspace under
`lreview/leview-style-20261030/posted-to-draft-map.json` and `.md`, with `github-history.json` and
`local-drafts.json`. The reusable rules and linked examples below are self-contained; reading that
workspace is not required to use this skill. Do not mutate immutable historical reviews to update
their style.

## Representative paired changes

These are excerpts. The full mapping distinguishes exact original text from current edited bodies
and from polished, newly derived examples. Use the patterns, not typos, stacked labels, or stale
claims from a superseded PR head.

### Ask the semantic point directly

The PR #5099 draft described preserved legacy uniqueness, traced the C bridge, and narrated its
evidence. The submitted opening was:

> question: Should NewIndex preserve Ordered.Unique as the C bridge does?

[Posted comment](https://github.com/sourcenetwork/defradb/pull/5099#discussion_r4061901197)

The following sentence names the consequence for legacy callers. For new copy, restore code spans
and state the supported result plainly. A compact question and consequence can carry the issue
without a report of the experiment.

### Put the relevant branch before the research method

The PR #5146 draft began "Pinned source tracing shows" and ended with another source-only disclaimer.
The posted comment instead starts with the helper and failure branches:

> suggestion: looks like `getCollectionFromCollectionID` can fail while creating a transaction or reading collections

[Posted comment](https://github.com/sourcenetwork/defradb/pull/5146#discussion_r3874006865)

The question then asks that only typed not-found errors use `collectionNotFound`. Preserve any
material runtime limit, but remove redundant evidence preambles and do not ask to change "source
tracing" as though it were the application code.

### Keep a small comment small

The PR #5146 retained draft described raw-store authorization, ordinary insertion evidence, and
the unexercised ACP fixture. The posted comment kept just the requested boundary:

> question: Could `incumbentDocID` and `HeldBy` be gated by read authorization or limited to internal merge diagnostics?

[Posted comment](https://github.com/sourcenetwork/defradb/pull/5146#discussion_r3873509006)

Learn the economy, but do not discard the boundary or material untested authorization premise from
new copy. One more sentence can explain why a client-visible incumbent ID needs authorization.

### Ask one specific question, then explain

The PR #5235 draft used evidence/status language around legacy index reconstruction. The user
opened with the actual invariant:

> question: Could the legacy fallback preserve each field's Descending flag?

[Posted comment](https://github.com/sourcenetwork/defradb/pull/5235#discussion_r4041399465)

Keep the field-direction mismatch and fix/test direction. Natural wording does not need a second
copy of the opening request or a generic "is this correct?".

### Invite an intent decision where it exists

The older PR #5097 draft prescribed avoiding a document-read filter during administrative purge.
The posted body kept the authorization distinction and invited discussion of the intended use case.

[Posted comment](https://github.com/sourcenetwork/defradb/pull/5097#discussion_r3710811444)

For new copy, state the supported failure sequence first, then ask whether the extra authorization
is intended. Do not fabricate a lack of knowledge or turn an existing reproduction into an
instruction to "try a probe".

### Keep a verified observation without the ritual

Most revised comments drop procedural wording, but not all. On direct-merge accounting the user
kept a useful observation:

> I tried a manual direct-merge test it showed me a `chunkConflicts=5` but `chunkExhausted=0`

[Posted comment](https://github.com/sourcenetwork/defradb/pull/5146#discussion_r3873562587)

The useful public fact is the counter mismatch after exhaustion. A new version can say "After
direct retries exhaust, `chunkConflicts=5` but `chunkExhausted=0`." First-person wording remains
available when it helps; it is not mandatory. This refresh's explicit preference against routine
probe narration takes precedence over habits still present in some older posts.

### Preserve genuine questions and human replies

Some posts ask why a change is in scope or request an explanation, rather than alleging a defect.
Others acknowledge a clarification or accept a follow-up. Do not convert those into blocking
findings or automatically resolve a design question because a suggested implementation was added.

[Scope discussion](https://github.com/sourcenetwork/defradb/pull/5119#pullrequestreview-4987601863),
[accepted follow-up](https://github.com/sourcenetwork/defradb/pull/5145#discussion_r3848605801),
[clarification acknowledged](https://github.com/sourcenetwork/defradb/pull/5099#discussion_r3982704968).

## Approval voice

The actual submitted approvals include plain `LGTM` on
[PR #5136](https://github.com/sourcenetwork/defradb/pull/5136#pullrequestreview-4986675728),
[PR #5318](https://github.com/sourcenetwork/defradb/pull/5318#pullrequestreview-5697818153), and
[PR #5339](https://github.com/sourcenetwork/defradb/pull/5339#pullrequestreview-5697832744), and
`LGTM, thanks for the test :)` on
[PR #5137](https://github.com/sourcenetwork/defradb/pull/5137#pullrequestreview-4986758133).
That supports a short, ordinary approval when the completed review warrants it.

Some historical approvals call remaining items "todos" or ask for fixes before merge. Those are
examples of wording, not a rule for automatically approving unresolved blockers. Apply the current
adjudicated disposition and `delivery.md`; use a consistent approval or change request. Merely
learning this voice never authorizes an external write.
