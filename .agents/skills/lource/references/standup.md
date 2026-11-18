# Personal Source standup

Adapted from Source's standup-update workflow. Its source pin is retained in
the local provenance record. Session readers are optional evidence providers.
The twice-weekly post also supports team time tracking, so concrete titles and
states matter more than a vague bullet such as "PR reviews".

## Gather facts, then draft

1. Establish the actual person and period. Use Shahzad's supplied/confirmed
   identity or the authenticated GitHub identity, not the AI's account or an
   assumed login. Standups are Monday and Thursday. Without another boundary,
   use the most recent Monday/Thursday strictly before today in the user's
   timezone (America/Toronto by default). Prefer the previous actual standup
   boundary when supplied. Honor "since last Thursday", "this week", or dates.
2. Collect authored PRs (merged, opened, closed, still in progress), submitted
   reviews with verdict/current PR state, pending review requests, and opened
   issues in the period. Use available GitHub tools or the optional
   `scripts/standup_activity.py`. It also accepts a neutral `--input` export
   without any GitHub tool. A PR updated by a bot does not prove Shahzad worked
   on it; distinguish updated-only candidates from verified personal activity.
3. Collect relevant non-GitHub work from available AI session history, local
   Git activity, journals, user notes or prior conversation. Any provider may
   supply the neutral records in portability.md. Optional
   `scripts/work_activity.py` adapters support known local formats plus neutral
   JSON/JSONL imports. Missing provider history is a coverage gap, not zero work.
   Preserve imported time boundaries: exclude known out-of-period work and
   treat untimed items with ambiguous periods as candidates, even when their
   completion state is verified.
4. Filter before drafting. Source work includes `sourcenetwork`, `source-inc`,
   `gents-ai`, `shinzonetwork`, confirmed Mizu work, and clearly Source-related
   product/process work. Exclude personal repos/topics, tutorials and learning
   projects. Ask about ambiguous work rather than include it by directory alone.
   Never quote prompts or expose local session paths in the post. A request in
   a session establishes intent, not successful completion. Deduplicate it
   against GitHub bullets for the same work.
5. Use the previous update if supplied: retain Cycle goal unless changed,
   carry unfinished Plan items, and avoid announcing already-reported work
   again. Include user-confirmed meetings, investigations, planning, admin or
   leave, including confirmed Source hiring/process work. Do not infer a new
   cycle goal from PR titles.
6. Draft the entire post immediately with unknown gaps marked `<?>`. Then ask
   once for missing non-GitHub work, an unknown cycle goal, and discussion
   topics. Always ask "Any discussion points to add?" even if the draft uses
   `nil`. Do not make the user answer before seeing the first full draft.
7. Revise using the answer and provide the final post. A request to draft does
   not authorize posting to Discord or another service.

## Exact output shape

Return one fenced code block containing the Discord-ready Markdown. The normal
sections are `**Update**`, `**Plan**`, `**Cycle goal**`, `**Discussion**`, with
short dash bullets. Discussion is ``- `nil` `` when there are no topics.
Unknown values are `<?>`, never invented. Add `**Note**:` at the end only for
logistics such as leave or missing the call.

If on leave, output just `**Update**` with the reason and a nil Discussion.

## Writing rules, in priority order

- Each Update bullet is short: a state verb, the exact PR/issue title minus its
  conventional-commit prefix (normalizing only typography to ASCII under the
  user's rule), `PR #N` or `issue #N`, and the friendly repo name
  in parentheses. Do not paraphrase the title or append explanations/outcomes.
- Use numbers rather than links in the final post. A bare `#N` is ambiguous;
  use the PR/issue label in Plan as well as Update.
- Use the evidence-backed state verb: Merged, Opened, Closed, Reviewed,
  Addressed feedback on. Use Reviewing or Working on for work in progress.
  Pending review requests alone are not completed reviews or Update activity.
- One bullet per PR/issue; trivial dependency batches may share a line.
- Friendly names: `defradb` -> DefraDB; `defradb.rs` -> DefraDB rust;
  `gents` -> Gents; `shinzonetwork/*` -> Shinzo; confirmed Mizu repos -> Mizu.
  Keep `go-p2p`, `go-libp2p-pubsub-rpc`, `regolith`, `lens`, `beetle`, and `SIPs`
  as written. Other repos use their actual repo name.
- Non-GitHub work gets equally short plain words, such as "SR&ED prep".
  Exclude bot noise, stale untouched requests and personal activity.
  Summarize verified session work without quoting the original prompt.
- Plan contains two to four concrete next steps where supported, such as
  landing an open PR, finishing WIP or doing a review the user intends to do.
  Mark an unknown plan rather than manufacture commitments to fill a quota.
- Cycle goal is usually one line and persists week to week. Discussion lists
  live topics or `nil`.

Keep the concise human draft separate from the private evidence and coverage
report. Do not replace this format with a generic yesterday/today/blockers
template or make the choice of AI provider visible in the standup.
