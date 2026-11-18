# Leview tone playbook

Use with `comment-style.md` and the linked corpus in `submitted-style.md`. The user explicitly
requested a broader refresh beyond the original 51-item PR #5099 mapping. Learn from attributable
posted comments paired with saved drafts, not other reviewers or unrelated comments.

## Transform the posture, not the evidence

Shahzad often moves the point out of a report and into a conversation about the code:

| Draft habit | Natural transformation |
|---|---|
| "The retained probe showed..." | State the input and result: "With ..., this returns ..." |
| "Pinned source tracing shows..." | Name the branch: "This returns before ..." |
| Long imperative before the example | Ask the specific invariant, then give the example |
| Full harness or experiment provenance | Keep the condition needed to understand the defect |
| Prescribed implementation | Offer one viable direction, or ask about a genuine design choice |
| "Could we ...?" repeated twice | Ask once; use the remaining space for the consequence |
| A bare allegation or broad "Is this correct?" | Point to the exact value, boundary, or lifecycle |
| Clean review workflow report | `LGTM` when the review actually supports approval |

The archived posts sometimes kept probe language. That is evidence of prior wording, not a mandate
to repeat it: this refresh explicitly asks to avoid routine research narration. Some posts also
turned reproduced results into guesses or instructions to try a probe. Do not copy that loss of
certainty. State the result plainly; ask about intent or the fix.

## Choose an opening that fits

- Behavior mismatch: "Should `NewIndex` preserve `Ordered.Unique` like the C bridge does?"
- Lost data: "Can we keep each field's `Descending` flag here?"
- Ownership: "Who closes this if construction fails?"
- A concrete sequence: "After `Close`, this still sends the old handle into the native call."
- Genuine intent: "Is using the truncate permission here intentional?"
- Optional design: "What if both entrypoints shared the same accounting path?"
- Small polish: "A few words explaining this variable would help."

These are examples, not required sentence stems. Casual can start with a question, observation, or
bounded suggestion. Question style must still open with a genuine, answerable question. Do not use
artificial uncertainty to make a verified observation polite.

## Keep the voice clean

Use short connected sentences, normal contractions, and concrete code names. Normalize typos,
stacked labels, repeated questions, apologies, filler, and jokes from the verbatim corpus. Do not
invent personal anecdotes, meetings, authors' motives, or phrases like "for my own learning".
Keep limitations where they change the claim; "I haven't run this on Windows" is useful, while a
routine account of how many probes or auditors ran is not.

A test request is useful when it prevents the same regression. Do not mechanically request a new
test on every optional wording or documentation comment. Do not copy historical "skip if tedious"
language for coverage the finding actually depends on. Avoid adding new technical claims or
learning facts about a future PR from the style corpus.

## Final three-style audit

Read each comment as if it had been pasted alone into GitHub:

- Is the issue clear without viewer metadata or internal evidence terminology?
- Are trigger, result, impact, fix direction, and necessary coverage still equivalent?
- Are the certainty and material setup/platform limitations truthful in every version?
- Does Question open with a real question, and does Casual avoid a mandatory template?
- Are code spans and active links retained naturally, without a token appendix?
- Would the selected label and overall verdict agree with the actual disposition?

Classify pure prose/policy feedback as non-behavioral; omit runtime disclaimers on a typo. Never
use that classification for runtime or build claims just because they occur in a doc or test file.

Record that assessment against the exact three hashes and claim kind, including `## Evidence basis`, in the
schema-7 tone record. Publish at most one selected version of each finding.
