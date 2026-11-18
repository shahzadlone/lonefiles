# GitHub delivery and LGTM

Read when drafting an overall review or preparing external delivery. Review quality, comment style,
and permission to send are separate decisions. Local artifacts always come first.

## Choose the review outcome

Use the adjudicated disposition, not how gently a comment is phrased:

| Local outcome | GitHub action when authorized | Natural review body |
|---|---|---|
| Complete, no findings or remaining concerns | `APPROVE` | `LGTM` |
| Complete, only optional improvements | `APPROVE` if approval is the adjudicated verdict | `LGTM, just one suggestion below.` |
| Complete, genuine clarification needed | `COMMENT` | Ask the specific remaining question. |
| Complete, blocking findings remain | `REQUEST_CHANGES` | Briefly name the remaining problem and refer to the inline comments. |
| Draft, stale head, or material verification blocked | No approval; local provisional recommendation, or a clearly qualified `COMMENT` if requested | Name the actual limitation. |

Do not infer approval from silence, resolved thread flags, a green CI badge, or a casual posting
label. A direct `todo` still blocks even if the selected body says `question`. If discussion genuinely
changes that disposition, re-adjudicate it and update the package before delivery. Do not say LGTM
while requesting a merge-blocking change. Do not add boilerplate praise or a report of internal
audits to a clean review. An optional suggestion can accompany an approval; do not invent one to
make an empty review look substantial.

## Authorization

An ordinary review request authorizes a local review desk. "One day we can post automatically"
describes a future capability, not permission to post now. Skill editing never authorizes a GitHub
mutation. Publishing a comment, reply, or approval requires an explicit delivery instruction for
the target, or an already-given standing instruction in the active session that clearly covers it.
Record the applicable instruction and scope; do not ask again when that authorization already
exists. Authentication, an available button, or an access fix is not authorization.

Before asking for any still-needed permission, finish a concrete delivery plan: exact PR, reviewed
head SHA, selected style, exact overall body, review action, and every inline location/body. Present
it through the local review desk. User approval is the last step; do not ask to approve an unwritten
review. Missing delivery access is a delivery limitation, not permission to mark the review approved
or to fabricate a posted link.

## Delivery records and frozen reviews

Store transport plans, exact outgoing payloads, and delivery receipts separately under a unique
repository-root `lreview/delivery-<unique-slug>/` directory. These are transport logs, not a new PR
review package: do not create a fake `review.json` or add them to the aggregate review manifest.
Bind the source package path and exact `review.json` SHA-256, target URL, base/head pins, selected
bodies/style/action, and applicable authorization. Retain response IDs, URLs, state, and reviewed
commit there after a send. This keeps the same lifecycle for immediate and later delivery.

An instruction to post a previously handed-off review does not reopen its immutable folder. Never
append receipts there, rewrite its manifest, or rebuild its old output to make transport logs fit.
Revalidate the source package and live target first. If the old package cannot currently validate,
including because its helper-owned worktree was retired, prepare and validate a refreshed sibling
review before sending. Never restore or fabricate old helper ownership metadata. If pins or findings
changed, bind the delivery plan to the new validated sibling and reconcile prior comments again.

## At an authorized send

1. Validate the complete package and select one style per finding, Casual by default unless the user
   chooses otherwise. Use only exact adjudicated bodies, never raw independent-reviewer output.
2. Re-read the live PR identity, open state, base/head SHAs, diff counts, and relevant discussions.
   This is after independent findings are frozen. Reconcile existing user comments and author fixes
   to avoid duplicates and stale objections. A changed reviewed head/base requires a sibling refresh
   and renewed validation; do not transplant the old approval to a new commit.
3. Check the final action against all blockers and material limitations. Pin GitHub `commit_id`
   explicitly to the reviewed head and use current changed-line anchors (`path`, `line`, `side`).
   Map review-level findings to the overall body, not an arbitrary source line.
4. Prefer one coherent review submission with the selected inline comments and overall body, using
   an available GitHub connector or structured API arguments. A `gh` fallback uses a request file,
   avoiding shell interpolation of Markdown. Do not send all three styles or scatter a repeated
   approval and duplicate top-level comments.
5. Retain the exact sent payload, response IDs/URLs, state, and commit in the separate delivery
   record described above. If a request times out or the response is ambiguous, read back the reviews/comments to
   determine whether it succeeded before any retry. Never blindly retry a notification-producing
   write. Report partial delivery honestly and send only the confirmed missing portion.

Do not implement a background posting daemon or broaden standing permissions as part of a wording
update. A future explicit "review and post" request can run this workflow without a redundant
confirmation. Keep authentic technical verification as strong as before; casual prose does not
weaken the completion gates.

The REST API supports `APPROVE`, `REQUEST_CHANGES`, and `COMMENT`, and accepts an explicit
`commit_id` and inline comments in a review submission. See the
[GitHub review endpoint](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request).
