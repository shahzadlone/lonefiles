# Leview comment style

Read before drafting final comments. Use `tone-playbook.md` for transformations and
`submitted-style.md` for the mapped GitHub examples and corpus limits.

## Three ways to say the same finding

New reviews use schema 7 and provide three complete, individually copyable comments:

- `direct`: state the behavior and ask for the change plainly.
- `question`: open with a specific, answerable question about the invariant or requested outcome.
- `casual`: sound like Shahzad talking to a colleague in an inline review. Start with the concrete
  point, question, or small example that makes the issue clear. A question can appear anywhere; an
  opening question and a fixed paragraph template are not required.

Prefer Casual for new viewer pages and authorized delivery unless the user selects another style.
Do not generate Casual by prefixing the Question text with "Just wondering". It can be shorter and
have a different sentence order, while retaining the same load-bearing facts and requested outcome.

## Labels and disposition

Follow repository guidance. Source/DefraDB uses:

- `thought:` - information or an idea; no action required.
- `question:` - a genuine clarification or decision needs an answer.
- `nitpick:` - optional minor polish.
- `suggestion:` - nonblocking improvement; accept or explain.
- `todo:` - blocking; resolve before merge or link an agreed follow-up.

Store the adjudicated disposition in `label`, and posting choices separately in `question_label`
and `casual_label`. A softer label does not erase severity or make a blocker compatible with an
approval. An alternative cannot harden a nonblocking direct label into `todo`. No variant may use
`todo` for a `not-reproduced` hypothesis. Use one opening label; normalize stacked labels from raw
history rather than copying them. Agreeing to defer work requires an actual agreement, not a tone edit.

## Write about the code

Give the author enough to understand and act: the trigger, behavior, consequence, and a viable
change. Include a focused test request where it guards the invariant. A small issue can fit in two
sentences; do not force every comment into an opening question, evidence paragraph, fix, and second
question. Avoid repeating the same request at the start and end.

Prefer "`GetFields` prefers the legacy fields while the planner reads `Vector.Fields`" to
"Pinned source tracing shows...". Prefer "With `MaxTxnRetries=0`, this skips the action" to "The
retained overlay probe reproduced...". Keep commands, experiment names, SHA provenance, measured
outputs, and full methodology in `verification`, the evidence record, and the tone adjudication.
Mention a command or measurement publicly when the author needs it to reproduce or assess the
problem; do not strip useful evidence merely to make a comment sound casual.

Routine first-person research narration is optional in all three schema-7 variants. In particular,
never insert "I probed", "the retained probe", "exact-head reproduction", "pinned source", clean
round counts, or internal finding IDs just to satisfy a validator. Do not make a command the subject
when the relevant code path or user operation is clearer.

## Certainty and limitations

Keep the full evidence status and exact commands internally. Schema 7 also requires
`verification.claim_kind`: `behavioral` for program or build behavior, and `non-behavioral` for pure
prose, formatting, policy, or intent feedback that makes no execution claim. A README typo needs no
"I haven't run this" disclaimer. A runtime claim in a README, a test-coverage gap, compile failure,
allocation count, race, or scheduling claim is still behavioral. Do not classify by filename or use
this field to hide a material verification gap. The tone preamble binds the classification and its
`## Evidence basis` section explains why no runtime claim is made when non-behavioral.

Public wording must remain truthful:

- For reproduced/test-backed behavior, state the supported result and setup directly. It need not
  say who ran it. "With a pending vector, `limit: -1` reaches this slice and panics" is sufficient.
- For source-only runtime claims, say naturally what was not exercised: "I haven't run this on
  Windows" or "I haven't exercised this failure path". Schema 7 does not require the phrase
  "Pinned source shows". Do not imply a successful run.
- For an unconfirmed behavioral premise, identify the missing evidence and ask the specific clarification;
  keep it nonblocking. Resolve or omit a weak suspicion instead of dressing it up as a defect.
- Preserve material bounds in every copied version: a transaction-level result is not a full HTTP
  result; a local memory cap is not proof of failure on every CI runner. These limits survive copy.

Omitting research narration is different from inventing uncertainty. Do not turn a known failure
into "I wonder whether this might happen", or ask the author to perform an experiment as though we
have no result. State what happens, then ask about intent or the change. "Is this difference
intentional?" is useful when the product contract is genuinely undecided. Do not manufacture
confusion, personal learning, prior meetings, agreement, or a personal test history to imitate a voice.

All variants preserve behavior, impact, scope, fix direction, necessary regression coverage, and
certainty. Mechanical checks retain each direct inline-code occurrence and active HTTP(S) link
in each alternative; supporting references may be added. Write a concise direct comment first so
this does not drag procedural tokens into Casual. Never append a list of forgotten tokens to pass
parity. The digest-bound tone record adjudicates meaning and material limits, beyond token checks.
Schema-6 historical artifacts keep their original two-tone and explicit-disclosure contract; do not
rewrite them silently or relabel an old review as newly researched.

## Markdown

Wrap paths, symbols, commands, flags, environment variables, exact values, and errors in backticks.
Keep punctuation outside unless part of the literal. Preserve delimiters and exact copied source.
No raw HTML/comments outside code and no unmatched backticks. Link syntax and destination rules
are defined in `artifact-schema.md`; validate them in every variant. Author text stays ASCII/LF.

## Worked example: a verified boundary mismatch

Direct:

```text
todo: Preserve `Ordered.Unique` in `NewIndex`, as the C bridge does. A caller using the supported
legacy option currently gets a non-unique index. Carry both representations through the same
resolver and cover the legacy-option case.
```

Question (`question_label: question`):

```text
question: Could `NewIndex` preserve `Ordered.Unique`, as the C bridge does?

A caller using the supported legacy option currently gets a non-unique index. Could we carry both
representations through the same resolver and cover the legacy-option case?
```

Casual (`casual_label: question`):

```text
question: Should `NewIndex` preserve `Ordered.Unique` like the C bridge does? Callers using the
supported legacy option get a non-unique index here. We could use the same resolver for both
representations and cover that legacy case.
```

The public bodies describe the result without a research preamble. All are derived examples,
not verbatim user comments or new certifications of historical defects.

## Worked example: a source-only failure path

Direct:

```text
todo: Keep cleanup ownership in `NewTxn` until Java object construction succeeds. A constructor
failure loses the native handle and leaves the transaction open. I haven't exercised this failure
path. Release the handle on failure and add an allocation-failure test.
```

Question:

```text
todo: Could `NewTxn` keep cleanup ownership until Java object construction succeeds?

A constructor failure loses the native handle and leaves the transaction open. I haven't exercised
this failure path. Could we release the handle on failure and add an allocation-failure test?
```

Casual:

```text
todo: If Java object construction fails in `NewTxn`, we lose the native handle and leave the
transaction open. Can we keep ownership until construction succeeds, then release the handle on
failure and add an allocation-failure test? I haven't exercised this failure path.
```

## Small prose corrections

A non-behavioral source-verified correction can simply say:

```text
nitpick: Small typo here: `sucess` should be `success`.
```

Do not add a runtime disclaimer or a test request to this pure wording correction. Internal source
verification and the adjudicated classification remain recorded.

## Review summaries and replies

Use the same voice for author replies and overall reviews. A clean, complete review can say `LGTM`.
Approval with optional work can say `LGTM, just one suggestion below.` Requesting changes should
briefly name the remaining problem rather than recite the audit process. Do not pair an approval
with unresolved blockers. Read `delivery.md` before preparing or submitting a GitHub review.
