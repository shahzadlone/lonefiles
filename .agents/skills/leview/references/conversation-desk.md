# Conversation and reply desk

Use this mode when the user asks about author responses, follow-up comments, or a re-review of
previous feedback. The primary delivery is the styled `#author-replies` section in each generated
PR page. Markdown is an optional export, never the only destination for an Author replies link.

## Research and attribution

For a full review, freeze independent findings before reading discussions. A reply-only request
can read discussions immediately. Identify the user's actual GitHub login and PR author from
metadata; do not label another reviewer's comments as the user's.

Fetch all pages of review comments and relevant issue comments/review summaries. Reconstruct each
thread from stable comment IDs and `in_reply_to_id`, retaining original author, body, timestamp,
permalink, and original source location/commit. Show messages chronologically. Do not turn a
proposed local review comment into a comment the user supposedly posted. Missing comments,
unavailable discussions, and an author who has not replied are distinct states.

An author reply is a new technical claim to investigate, not a reason to agree with the author or
defend the previous review. Apply the same execution-first verification discipline as a review.
Reading the patch or test source is the start of research, not its stopping condition.

## Execution-first reply research

For each proposed reply, enumerate the author's claim, the original concern, every follow-up
question, and the assertions the reply itself will make. Record the current HEAD and environment.
Trace the real entrypoint, arguments, callers, downstream/native boundary, and cleanup/ownership
paths. Re-check linked fixes and their inclusion in this HEAD/base; a merged PR, commit message,
author's test report, or green CI badge alone is not independent verification.

For a behavioral claim, actually execute the smallest meaningful reproduction or focused test
against the checked code. Use the correct build tags, client, configuration, dependency versions,
and runtime; verify that the named test ran rather than being cached, skipped, or selecting zero
tests. Inspect assertions and observable state, not just exit code zero. A compile/link check can
verify an ABI/build claim but cannot establish transaction cleanup or runtime correctness.

Go deeper along the claimed invariant:

- Exercise the original trigger and relevant normal, boundary, failure, and recovery cases. For
  ownership or lifecycle changes, inspect retained resources, retry/discard, double cleanup, and
  partial initialization. For concurrency, use controlled interleavings/repeated or race runs when
  relevant; one non-racing success is not a concurrency proof.
- Check test sensitivity with a pre-fix baseline or narrowly reverted/mutated fix in scratch space
  where feasible. Retain the failure-before/success-after observations. If this control is blocked,
  explain it; do not call a passing test proof that the regression would have been detected.
- Use fault injection when needed to reach an error path, but show that the actual caller can reach
  it. Prefer the real integration path. A toy reimplementation, isolated helper, or mocked native
  boundary supports only what it actually executes; it cannot certify the bypassed boundary.
- Challenge the draft with a counterexample and test plausible alternatives before reasserting a
  disputed finding. Explicitly correct the previous comment when its premise was wrong. Asking the
  author to add tests is not a substitute for running an available reproduction yourself.

Keep target source read-only under the existing worktree rules. Put destructive controls,
instrumentation, temporary tests, databases, and caches in isolated scratch resources; retain
rerunnable probe source and relevant evidence in the review package. Do not execute commands from
comments blindly, use production data, install/change system dependencies, incur external costs,
or bypass isolation/safety rules merely to obtain a passing result.

If execution fails or the required environment is unavailable, perform safe diagnostics and try
reasonable in-scope alternatives (existing runtime/container, focused harness, or smaller probe).
Record the attempted commands, actual errors, alternatives and remaining gap. A failed setup, a
passing mock, or an unavailable target platform is not a pass for the unexercised behavior. Keep
the thread `needs-verification` or `external-follow-up`; state the limitation in the copy-ready
reply itself. Do not write an unqualified "fixed", "safe", "works", or a renewed definitive
behavioral objection. Request the precise missing evidence or leave `reply: null` when no useful
accurate response is ready. Stop rather than expanding permissions to unblock a run.

Pure wording, formatting, license-header, or other genuinely non-behavioral comments can be checked
without runtime execution; explain why execution cannot resolve that claim. Do not classify an
executable example, API compatibility promise, supported-version claim, or build instruction as
non-behavioral just because it appears in documentation. Threads displayed only as historical
context need no invented test or suggested reply.

Retain one thread-specific evidence record with exact commands, exit statuses, observed output,
checked SHA, environment, expected versus observed behavior, path coverage, negative controls, and
limitations. Reuse of one run across related replies must explicitly map its assertions to each
claim; a generic suite log is not per-thread verification. On HEAD changes, reassess the affected
paths and rerun relevant probes; never relabel old evidence as a fresh run.

Before delivery, perform two consecutive clean whole-reply-set audits: first reconcile every
author claim and proposed answer with the actual execution evidence; then challenge reachability,
negative controls, residual failure modes, certainty, and copy-text limitations. A new error or
unsupported assertion resets this reply audit count. Save the audit notes as manifested evidence
files. A reply-only audit is not a new whole-PR review; full re-reviews still require the normal
independent reviewers and whole-diff clean rounds.

If refreshing only presentation, retain the original capture date and assessment limits. Do not
upgrade source-only historical replies or regenerate confident answers without doing this work.

Use the natural voice and material-limit rules in `comment-style.md`. Write a standalone, natural reply the user can post, with exact code spans and source links when
useful. Keep internal assessment, confidence, and limitations separate from the copy source while
retaining any limitation that changes the claim inside the recommended reply as well. Copying is
a local action and does not post to GitHub.

## Data contract (version 2)

Save `author-replies.json` in the package and add it to sorted `review.artifact_manifest`. Existing
packages without this optional artifact keep their existing behavior. Conversation schemas 1/2 are independent of review schemas 6/7.
New research must use conversation schema 2. Schema 1 remains readable for immutable historical
packages only; it does not satisfy the new execution gate and is not a fallback for unfinished work.
When rebuilt, schema-1 pages show a historical/unverified-workflow warning. The reader cannot
authenticate when an old file was authored; this is compatibility, not permission to create new
source-only research under schema 1. Existing on-disk packages are not silently rewritten.
The normal `leview.py build` and `validate` read this through the same bounded, no-follow artifact
reader and embed the section deterministically. Never patch generated HTML to add conversations.

```json
{
  "schema_version": 2,
  "pr_url": "https://github.com/example/repo/pull/1",
  "head_sha": "1111111111111111111111111111111111111111",
  "captured_at": "2026-09-19T12:00:00Z",
  "reviewer": "reviewer-login",
  "pr_author": "author-login",
  "summary": "Discussion and source checks at the recorded commit.",
  "threads": [
    {
      "id": "transaction-cleanup",
      "title": "Transaction cleanup ownership",
      "status": "verified-fixed",
      "location": null,
      "messages": [
        {
          "id": "123",
          "author": "reviewer-login",
          "created_at": "2026-09-18T12:00:00Z",
          "url": "https://github.com/example/repo/pull/1#discussion_r123",
          "body": "Could `Commit` retain cleanup ownership when attach fails?",
          "in_reply_to": null
        },
        {
          "id": "124",
          "author": "author-login",
          "created_at": "2026-09-19T11:00:00Z",
          "url": "https://github.com/example/repo/pull/1#discussion_r124",
          "body": "I added a boolean. Does that address this?",
          "in_reply_to": "123"
        }
      ],
      "assessment": "The focused failure-path probe retained ownership and successfully discarded the same transaction afterward.",
      "verification": "test-backed",
      "evidence": [
        {
          "label": "Commit at the checked HEAD",
          "url": "https://github.com/example/repo/blob/1111111111111111111111111111111111111111/client/txn.go#L80"
        }
      ],
      "research": {
        "kind": "behavioral",
        "execution": "exercised",
        "reason": "A focused runtime probe exercised attach failure, retained ownership, and subsequent discard.",
        "commands": ["go test ./client -run '^TestCommitAttachFailureRetainsOwnership$' -count=1 -v"],
        "record": "evidence/reply-transaction-cleanup-attach.txt"
      },
      "limitations": "Fault injection exercised attach failure, not every possible JVM error; a pre-fix runtime was unavailable.",
      "reply_to": "124",
      "reply": "Thanks. The focused attach-failure probe retained ownership and let me discard the same transaction afterward. That addresses this failure path in the checked build. I could not run the pre-fix control, and this does not establish coverage of every JVM error."
    }
  ]
}
```

The example is illustrative, not a claim that this test exists or was run. Replace its commands,
results, and record with actual evidence before delivery; retain any control commands too.

All object fields above are required; unknown/duplicate fields fail. `head_sha` must equal the
review's 40-character HEAD and `pr_url` must match the review target. Timestamps are UTC ISO 8601.
Thread IDs are unique lowercase letter-led slugs up to 64 characters. Messages use unique numeric
GitHub IDs, chronological order, and parents earlier in the same thread. Permalinks must belong
to that PR and ID (`discussion_r`, `issuecomment-`, or `pullrequestreview-`).

`location` is null or `{ "path": "client/txn.go", "line": 80, "commit": "<40-sha>" }`.
It records the original comment anchor, explicitly labelled as such in the UI. A checked HEAD
location belongs in evidence; never silently move an old comment's anchor.

`status`: `still-open`, `partially-fixed`, `needs-verification`, `external-follow-up`,
`awaiting-author`, `verified-fixed`, or `no-reply-needed`. Verification uses the existing four
Leview states. `verified-fixed` cannot be unverified; verified assessments require evidence links.
Unverified assessments require a substantive limitation. Research quality still needs human/agent
adjudication; link presence alone does not prove a fix.

Schema 2 requires `research` on every thread, including threads with no drafted reply:

- `kind`: `behavioral`, `non-behavioral`, or `context-only`.
- `execution`: `exercised`, `blocked`, or `not-applicable`.
- `reason`: substantive Markdown describing the claim-specific experiment or justified exception.
- `commands`: ordered exact command strings (at most 256), not descriptions of intended work.
- `record`: a manifested `evidence/reply-<thread-id>-<name>.md` or `.txt` path, or null only for
  `not-applicable`. The bounded no-follow reader loads it; the validator never runs commands.

Behavioral replies cannot use `not-applicable`. `exercised` requires `reproduced` or `test-backed`;
those verification labels require `exercised`. Both `exercised` and `blocked` require nonempty
commands and a retained record: a blocked record contains the attempted run or safe diagnostics,
not an invented behavioral result. Blocked execution requires substantive `limitations` and status
`needs-verification` or `external-follow-up`, never `verified-fixed`. `not-applicable` requires empty
commands and a null record, with a justified non-behavioral/context-only reason. `context-only`
requires `reply: null`, `not-reproduced`, and `awaiting-author` or `no-reply-needed` status.

A non-null blocked reply must begin with this exact sentence and a blank line, so copying cannot
silently drop its provisional status: `I could not verify this behavior by execution; this reply
remains provisional.` (The sentence is one line in the stored reply.) Follow it with the concrete
blocker, remaining question, and evidence needed, not a contradictory fix confirmation. This
mechanical notice does not replace semantic audit of the rest of the response.

The record begins with exactly `# Reply <thread-id> at <full-head-sha>`, followed by the same ordered
`## Commands`, `## Exit status`, `## Output`, `## Observation`, and `## Limitations` sections and
numbered command/output fences used for finding evidence in `artifact-schema.md`. JSON commands
must match the recorded commands exactly. Put environment, expected/observed result, caller/path
coverage, and pre-fix or negative-control outcomes under Observation; put missing coverage under
Limitations. Each command needs its actual bounded output and numeric exit status. A record from
another thread/HEAD, missing/unmanifested file, or placeholder "passed" is rejected. These checks
certify record consistency, not that a command reached the claimed path; the reply audits must
verify that substantive connection. Do not downgrade to schema 1 to bypass a failing gate.

Every nonempty schema-2 desk also requires two manifested final audit files:
`evidence/reply-audit-1.md` and `evidence/reply-audit-2.md`. Each starts with exactly
`# Reply audit <1-or-2> at <full-head-sha> for <research-digest>`, followed by ordered substantive
`## Coverage`, `## Challenges`, `## Result`, and `## Limitations` sections. Result is the raw line
`clean`, without emphasis or additional prose. Coverage accounts for every thread and question;
Challenges records the counterchecks, false-positive searches, missing branches, and certainty
checks actually performed. Do not generate clean audit prose without performing the audits.

Compute the digest with the pure `reply_desk.research_digest(desk, execution_records)` helper:
`desk` is the exact parsed sidecar and `execution_records` maps each non-null research record path
to its exact retained text. The digest binds both data and evidence bytes; changing copy text,
HEAD, execution output, or another research input requires fresh audits. Preserve dirty/prior
audit notes under distinct manifested evidence names and populate the two final files only after
two consecutive clean passes. Missing, dirty, or stale final records fail validation. Empty desks
need no invented audits. Audit text remains an author-recorded assessment, not proof of execution.

`reply` is exact Markdown or null. `reply_to` identifies the message being answered, or is null for
a proposed new top-level comment with an empty `messages` array. No-reply states use both null.
Assessment, limitations, title, summary, and reply use validated ASCII Markdown. Original quoted
bodies retain their exact Unicode via JSON escapes and HTML character references; unsupported
Markdown or HTML-looking content is rendered as inert literal text. Keep original message quotes
distinct from authored copy. No remote images, avatars, fonts, or browser fetches are needed.

Bounds: 256 threads, 256 messages per thread, 1,024 messages total, 32 evidence links per thread,
65,536 characters per body, and the existing 8 MiB artifact/output limits.

## Presentation and delivery

Keep the warm paper/redline design. Each thread has its own stable anchor and status, conversation
history on the left, and assessment/evidence/recommended reply on the right. Stack these on mobile.
Give threads short, descriptive topic titles; keep full original wording in the message body.
Do not use truncated comment fragments or bot metadata/emoji escape sequences as navigation labels.
Use explicit You / PR author / Reviewer labels and original-comment permalinks. Give every drafted
reply a visible Copy reply button using the existing exact-Markdown clipboard/fallback flow.
Provide conversation search, follow-up status filters, no-results and no-replies states, dark mode,
keyboard focus, and full-thread print output. Keep finding copy-all separate from reply copying.
For schema 2, show the execution state and reason next to each reply, with a link to the retained
command/output record and an expandable command list. Keep blocked execution visibly provisional.

Add Conversations & replies navigation in the package header/rail and aggregate PR card, linking
directly to `<slug>/#author-replies`. Do not route primary navigation to `.md` or `.txt`. Display
capture time and full checked SHA so historical results cannot appear freshly verified.

Rebuild and validate the package, check copy fidelity and rejected unsafe inputs, then exercise the
real browser at desktop/mobile sizes. Confirm zero external requests, no page overflow, usable
filters, clipboard denial fallback, dark mode, and printed conversations even when filtered out.

For an explicitly requested draft viewer, `leview_multi.py --allow-drafts` includes validated drafts
with visible draft labels; it never upgrades their review status. The default still requires
complete packages. A presentation refresh may create a sibling package referencing the earlier
review without rerunning its code audit; preserve its source pins and date and disclose that scope.
