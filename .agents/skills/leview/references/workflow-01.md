# Leview

Run a code review the Lone way: independent, empirical, adversarial, reproducible, carefully
phrased, and complete only after two consecutive clean rounds. Treat the review as an engineering
artifact, not a chat response. "Leview" combines the L from Lone with review, matching the naming
idea behind Leveloper.

## Non-negotiable rules

1. Keep discovery independent. Do not read the target PR's existing human, bot, or CodeRabbit
   comments before the finding set is frozen. Do not open the target PR page during discovery; use
   description-only PR and issue endpoints.
2. Review the exact PR change. Pin the head SHA and correct merge-base; prove the local diff matches
   the remote PR statistics before auditing it.
3. Keep source read-only. Use the helper-owned detached worktree by default, put experiments and
   caches outside it, and require clean initial and final tracked status. Record its private
   `refs/leview/<slug>/<run-id>/...` refs and remove only identity-verified clean resources.
   Review artifacts under `lreview/` are the only normal workspace writes. In v1, only a
   helper-backed GitHub.com PR can be certified `complete`; branch and commit-range targets remain
   `draft` even when their local evidence is otherwise useful.
4. Verify before asserting. Trace every load-bearing path and manually reproduce each candidate when
   practical. Never turn an assumption into a blocking comment. Author replies have the same
   empirical standard: execute behavioral claims at the checked HEAD, including relevant failure
   paths, before accepting a fix or repeating an objection. Follow the execution-first contract in
   `references/conversation-desk.md`; source inspection is not a substitute for an available test.
5. Distinguish introduced-by-this-change from pre-existing behavior. Verify scope with git.
6. Cite exact current `file:line` for a specific defect. Use a review-level finding only when a
   cross-cutting concern would be misrepresented by one arbitrary line.
7. Deduplicate before delivery. Never publish raw agent output, conflicting versions, or multiple tone
   variants of one comment.
8. Require two consecutive clean whole-review rounds from every active auditor. A newly validated
   issue resets the shared clean counter to zero for everyone.
9. Preserve Markdown code spans. Wrap paths, identifiers, functions, flags, commands, environment
   variables, literal values, and technical tokens in backticks in every phrasing variant.
10. Keep authored/generated review text at or below 8 MiB, ASCII-clean, and LF-only. Describe
    necessary Unicode test values with an ASCII name or escape sequence, such as `U+1F600`, rather
    than embedding the character. The sole raw exception is canonical `source.diff`: it may contain
    non-UTF-8 binary-patch bytes and has a separate 64 MiB ceiling.
11. Post comments, replies, or a GitHub review only under explicit delivery authorization for the
    target, including an already-given standing instruction in the active session. An ordinary
    review or skill-editing request authorizes local artifacts only. Follow `references/delivery.md`
    for the concrete delivery plan, current-head check, verdict, and duplicate/retry handling.
12. For remote preparation, use only `scripts/github_pr_worktree.py`; never improvise `git fetch`. Its
    GitHub.com-only command derives the canonical HTTPS URL/refs and uses fixed shell-free Git argv in private config-free metadata. Windows, GHE, SSH, redirects, custom proxies, arbitrary inputs, or an unavailable safe helper keep the review `draft`. Submodule recursion/materialization and repository-configured external filter execution are disabled; if the review requires either, keep it `draft`.
13. Reject raw HTML, including comments, outside Markdown code spans/fences and require matched
    backticks. The supported renderer is the sole source of visible text for substantive-body,
    evidence-disclosure, canonical `None.`, and verdict-coherence gates. Canonical metadata, enums,
    and fence language/indentation are exact raw grammar; accept no normalized spelling or layout.
14. Outside code and escaped syntax, accept adjacent inline links with supported title forms,
    full/collapsed/shortcut references backed by exact single-line definitions with optional
    supported titles, and HTTP(S) angle autolinks. Validate every definition destination and use
    active targets for tone parity/rendering. Every inline/reference display label renders visible
    text and stays within one block, with no CR/LF. Reject empty-label definition-shaped lines,
    duplicate normalized definitions, and empty, whitespace-bearing, relative, non-HTTP(S),
    malformed/unconsumed, or next-line destinations. Generator-owned relative links remain confined
    to validated evidence output.
15. Require canonical forward-slash relative source/artifact paths; reject aliases before prefix or
    duplicate checks. CLI normalization is lexical only. `build`/`validate` then make one
    descriptor-bound artifact selection, retain every ancestor binding, traverse no-follow, and
    recheck bindings around all work. Complete Git checks likewise retain the `.git` entry, resolved
    Git/common-directory chains, and object-store descriptors, including linked worktrees. After
    every successful descriptor open/dup, establish ownership before fallible identity work and
    close the owned descriptor on every abnormal exit.
16. In multi-target mode, keep one complete package and one exact helper-owned worktree per PR. Never
    substitute a combined three-dot diff for the individual two-dot diffs. Derive stack edges from
    exact remote base/head SHAs and descriptions, review the earliest layer before its descendants,
    and maintain an explicit aggregate manifest. A shared aggregate verdict never replaces a
    per-PR verdict, evidence record, clean-round history, or copy-ready comment.

Read `references/methodology.md` before starting a full review or re-review. Read
`references/comment-style.md` before drafting final comments. Read
`references/tone-playbook.md` when calibrating the collaborative alternatives. Read
`references/artifact-schema.md` before creating or editing `review.json`. Pull the relevant sections
from `references/audit-checklists.md` into the reviewer brief. Read `references/viewer-design.md`
before changing or generating a package or aggregate viewer.
For author responses or follow-up requests, read `references/conversation-desk.md`. Deliver a
styled per-PR conversation section with original comments, author replies, evidence assessments,
and exact-Markdown Copy reply buttons through the normal builder; Markdown alone is not delivery.
New reply research uses conversation schema 2 and retained per-thread execution evidence. Blocked
execution leaves a behavioral reply provisional, not `verified-fixed`; never invent test results.

## Skill and style maintenance

When the user asks to improve Leview itself or learn from their historical posted edits, read
`MAINTAINERS.md` and work on the skill and an attributable draft-to-post corpus. This is a style
maintenance task, not a new PR review: do not invent a review target or require fresh PR findings
before studying the historical material. Preserve old review packages and retain the comparison
separately under `lreview/`. No GitHub write is authorized by a skill update. During an actual PR
review, the independent-discovery and post-freeze discussion rules above still apply.

## First step on every review invocation

Treat `$ARGUMENTS` as the review target when present. Otherwise infer it from the request and pinned local branch; never invent a materially different target.

1. Identify the repository root, target, expected base, branch, working-tree state, review guidelines, and user-supplied playbook.
2. Choose a meaningful artifact slug:
   - PR: `pr<N>`, for example `pr5099`.
   - Branch: `<branch-name>-review`.
   - Commit range: `<repo>-<short-head>-review`.
   Keep it lowercase ASCII with letters, digits, and hyphens. Never reuse an artifact; give a re-review a sibling slug such as `pr5099-r2` or `pr5099-20260808-05bb6e1`.
   When the request contains multiple PRs, retain one `pr<N>` package per target. Do not create a
   single `pr-multi` package that obscures exact base/head identity.
3. Run the `init` creator only while `lreview/<slug>/` is absent; it creates the folder atomically. Store every durable output there, never in `/tmp`.
4. Check review-delivery access early (`gh auth status` or an available GitHub connector) without
   printing secrets. Continue the review if unavailable and report the posting blocker honestly.
5. Record the exact canonical metadata block and initial tracked-only status in
   `lreview/<slug>/brief.md`: `Base`, `Head`, `Ref namespace`, `Base ref`, `Head ref`,
   `Expected base ref SHA`, `Expected head ref SHA`, `Owned worktree`, and the exact `Status command`.
   Use the brief contract below; do not paraphrase or reorder these fields.

## Required artifact layout

Maintain this shape. Create only files that have real content; do not add empty placeholders.

```text
lreview/<slug>/
|-- brief.md
|-- target-metadata.md      # GitHub PR metadata; required when complete, retain when known in draft
|-- source.diff             # required when complete; optional-but-validated when draft; at most 64 MiB
|-- reviewer-a.md
|-- reviewer-b.md
|-- cross-review-a.md
|-- cross-review-b.md
|-- cross-review-skip.md  # only when final and both primary finding sets are empty
|-- adjudication.md
|-- review.json
|-- review-comments.md
|-- author-replies.json     # optional manifested conversation snapshot; see conversation-desk.md
|-- index.html
|-- server.py
|-- licenses/
|   |-- BSL.txt
|   `-- APL.txt
|-- evidence/
|   |-- <finding-id>-<meaningful-name>.txt  # structured evidence record
|   `-- <finding-id>-<probe-name>.<ext>     # rerunnable source when needed
|-- tone/
|   `-- <finding-id>-tone-pair.md
`-- rounds/
    `-- round-<NN>-<auditor>.md
```

Additional specialist reviews belong beside `reviewer-a.md`. List every authored durable file once in sorted `review.artifact_manifest`; generated/core files and `source.diff` are excluded.
Preserve and chronologically declare every round, including dirty rounds; do not keep only the final clean result.

For a multi-PR request, the per-PR folders remain unchanged and a separate aggregate layer is
created under `lreview/`:

```text
lreview/
|-- aggregate.json
|-- index.html
|-- server.py
|-- BSL.txt
|-- APL.txt
`-- pr<N>/ ...
```

`aggregate.json` is a navigation manifest, not a second review schema. It records package order,
exact short summaries, verdicts, issue/comment counts, target URLs, and base/head SHA pins. It is
generated only after every listed package validates. The aggregate `server.py` is rooted at
`lreview/`, so nested package `index.html` pages must render as HTML while all evidence and source
artifacts remain inert text.
