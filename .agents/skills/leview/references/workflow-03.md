## Re-review mode

When earlier feedback or author replies are in scope, follow `references/conversation-desk.md`:
capture all relevant threads after discovery, check claims at the pinned HEAD, and render the
conversation and recommended response together in the per-PR HTML. Link the aggregate PR card and
package navigation directly to `#author-replies`. Show snapshot time, source/test evidence, and
unresolved limitations beside each recommendation. Keep original authorship and copy text exact.
For each behavioral response, run a claim-specific reproduction and applicable negative/edge cases,
verify the test actually exercised the changed path, and record commands, observed results, and
limitations. Do not outsource an available verification step to the author by merely asking them
to add a test. A genuinely blocked run must retain attempted diagnostics and constrain both the
assessment and copy-ready reply. Presentation-only refreshes cannot promote prior source-only
assessments to tested fixes.

Never mutate or nest inside a prior review package. Create a new active sibling such as `lreview/pr5099-r2/` or `lreview/pr5099-20260808-05bb6e1/`, reference the prior package read-only, compute the delta from validated prior/current 40-character SHAs with shell-free Git argv, and recompute a fresh base after a base merge. The sibling remains writable only while it is assembled and rebuilt; freeze it at handoff/finalization or before using it as prior evidence. At current HEAD,
classify each fix as complete, residual, redundant, or regressed; neither an intermediate commit nor
its message is proof. Rebuild `review.json` and restart the clean-round loop.

## Personal installation

The canonical public location is `~/.agents/skills/leview`. Resolve scripts and
references relative to this directory. Native discovery entries may link here;
never copy a private review run into the skill source. Start a fresh session
after installation and verify discovery plus a companion-resource read.
