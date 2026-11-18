# The reconciled deep audit - codex + Claude, reconciled

After every feature/stage and before advancing, run an independent deep review from TWO sources and reconcile them. This matches the user's "synthesis over single-source" and "transparency over silent best-guess" taste: two reviewers catch what one misses, and disagreements are surfaced, not hidden. This gate is mandatory and is never descoped for time.

## Source 1 - Codex (OpenAI), the independent external reviewer

Codex is OpenAI's coding agent. PREFER the official Claude Code plugin `codex-plugin-cc` when it is installed; fall back to the raw `codex` CLI otherwise. Either way, Codex must be installed and logged in (`codex login`; check `~/.codex/auth.json`).

### Preferred: the codex-plugin-cc plugin (if installed)

Marketplace `openai/codex-plugin-cc`, plugin `codex@openai-codex`. It wraps the Codex CLI with background jobs, a steerable adversarial review, structured output, and helper skills - a strict superset of the raw CLI. Use:

- `/codex:review` - standard read-only review of the current uncommitted change. Add `--base main` for a whole-branch review. For multi-file changes add `--background`, then poll with `/codex:status` and read `/codex:result` (multi-file reviews can take a while; do not block on them).
- `/codex:adversarial-review "<focus>"` - the STEERABLE challenge pass, and the better match for THIS gate's adversarial intent. Point it at the stage's known risks, e.g.:
  ```
  /codex:adversarial-review --base main "challenge the edge-case handling (empty/overflow/i18n/timezone/concurrency), fail-closed behavior, reproducibility (params+hash+code version), observability coverage, security (input validation, authz, injection), and any regression risk to prior features."
  ```
- `codex:codex-rescue` subagent (via `/codex:rescue ...`) - when you want Codex to attempt a fix or investigate, not just review. Helper skills `gpt-5-4-prompting` and `codex-result-handling` improve how Codex is driven.

Install (the user runs these in Claude Code - the agent cannot run `/plugin`): `/plugin marketplace add openai/codex-plugin-cc`, then `/plugin install codex@openai-codex`, then `/reload-plugins`, then `/codex:setup`.

### Fallback: the raw codex CLI (if the plugin is not installed)

- `codex review --uncommitted` - review staged + unstaged + untracked before committing.
- `codex review --base main` - review a whole feature branch.
- `codex review --commit <sha>` - review a specific commit.
- `codex review --uncommitted "<focus>"` - add custom focus instructions (the same risk list as above).

Run from the repo root. Capture the findings. If Codex is unavailable or errors (not installed, not logged in), do NOT pretend the audit is fully independent: mark the audit DEGRADED, run a second isolated Claude review with a different prompt and no author context, record the limitation in `docs/STATE.md`, and ask the user whether a degraded (single-model) audit is acceptable for this stage. Never silently skip the source or overstate independence (a second same-model pass is weaker than a genuine cross-model one).

## Source 2 - independent Claude review (subagent)

Spawn a fresh Claude review via the Agent tool (a `code-reviewer`/`general-purpose` subagent or the `/code-review` skill) that did NOT write the code, so it reviews with fresh eyes. Give it ONLY the diff/scope, the acceptance criteria, the edge-case list from the Frame step, the observability/reproducibility/help-tooltip requirements, and the instruction to find correctness bugs, missing tests, regressions, security issues, and taste violations (`references/tech-decision-patterns.md`) - no access to the builder's working context, so its review and its `Verified (reviewer)` stamps are genuinely independent.

In a SOLO project the reviewer subagent runs SEQUENTIALLY, after the builder releases the Chrome DevTools session (the `--isolated` profile still serializes a single Chrome instance - never two Claude processes on Chrome at once, per the global crash-safe rules). If no truly separate reviewer is available, DISCLOSE in the `docs/STATE.md` audit note that builder and reviewer were the same operator in separate passes - make the weaker assurance visible, never hidden. The git-diff timestamp check (the checklist stamps must actually move this commit) is the backstop that keeps even a same-operator second pass honest.

Prompt skeleton:
> Review this feature for correctness, missing/weak tests, regressions to prior features, security, error handling, reproducibility, observability coverage, accessibility, and adherence to the project's conventions in AGENTS.md and the Leveloper taste patterns. List concrete findings by severity (P0 blocker / P1 should-fix / P2 nice). For each, give file:line and a fix. Be adversarial; assume there is a bug. Also confirm docs/TESTING_CHECKLIST.md was genuinely re-run this stage (timestamps moved versus the prior commit, real evidence per item) and independently re-run its touched and visual entries - visual ones LIVE in Chrome DevTools per the global crash-safe rules - then add fresh `Verified (reviewer)` stamps.

## Source 3 - security review (risky surfaces)

For any change touching auth, user data, external/user input, payments, admin, file upload, network calls, or secrets, ALSO run the installed `/security-review` skill on the change as a third lens, and fold its findings into the reconcile. Security is a first-class gate, not just a flavor of the code review - see `references/engineering-gates.md` section 2 for the per-feature threat-model and secure-defaults requirements.

## Reconcile

1. Merge both sources' findings. De-duplicate.
2. Where the two **agree**, treat as confirmed - fix before advancing.
3. Where they **disagree** (one flags, the other clears; or they propose different fixes), do NOT silently pick a winner. Investigate, decide on the merits, and state the resolution. If it's a judgment call, surface it to the user.
4. Classify every finding P0-P2. **All P0 and P1 findings must be fixed before the stage advances.** P2 findings are either fixed now or logged (as a follow-up stage in `docs/STATE.md`, or to `docs/DESCOPED.md` with sign-off if dropped).
5. Re-run the test suite after fixes. A fix that breaks a test isn't done.
6. Record the outcome briefly in the stage's `docs/STATE.md` notes or the commit body (e.g. "audit: codex+claude reconciled, 2 P1 fixed, 1 P2 deferred to stage 9").

## Checklist verification (anti-rubber-stamping)

Part of the gate is verifying that `docs/TESTING_CHECKLIST.md` was ACTUALLY run this stage, not rubber-stamped:

1. **Timestamp integrity (Codex can do this).** Confirm every relevant entry's `Last run (builder)` stamp is a fresh real UTC time for THIS stage - cross-check against git: the stamps must have actually changed in this commit/diff. A stamp identical to the prior commit means the check was not re-run - flag it as a gate failure.
2. **Evidence is real.** Each stamp must carry concrete evidence (test counts, a screenshot path under `docs/qa/screenshots/`, a console-clean note) - not a bare PASS. A PASS with no evidence does not count.
3. **Independent re-run + `Verified` stamp (the secondary reviewer).** The secondary reviewer INDEPENDENTLY re-runs the checklist - the automated entries, the manual flows, and especially the visual UI/UX entries LIVE in Chrome DevTools (crash-safe per the user's global rules: `--isolated`, a filePath snapshot / small `evaluate_script` / bounded screenshot, paginated console + network, never an inline snapshot) - and writes its own `Verified (reviewer)` stamp (fresh real UTC) with evidence. Use Codex for the file + automated-integrity check; use an independent Claude review subagent that has Chrome DevTools for the manual + visual re-run and the stamping.
4. An item is green for the stage only when BOTH `Last run (builder)` and `Verified (reviewer)` are PASS and dated this stage. Any FAIL blocks the stage (rule 2).

## Why two sources

One reviewer has blind spots; two independent reviewers with different training and prompting cover more, and the act of reconciling their disagreement is itself a quality signal - a contested line is exactly where bugs hide. This is the transparency/reconciliation principle (taste pattern 15) applied to code review.

## Scope discipline

Scope the audit to the stage's change, not the whole repo every time (use `--uncommitted` or `--base`/`--commit`). A focused review is a better review and keeps the gate fast enough to actually run every stage - which is the point.
