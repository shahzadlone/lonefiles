# The Leveloper workflow - the per-feature loop in full

This is the detailed version of the loop summarized in SKILL.md. It is the engine that "actually performs" the tracking, testing, auditing, and documentation the user wants. Follow it for every feature or committable stage, no matter how small.

## What counts as a "stage"

A **stage** is the smallest unit that is independently shippable, testable, and committable - one coherent feature or slice of one. Examples: "scaffold the project," "data model + migrations for X," "the X API endpoint + tests," "the X page UI + states." A stage is small enough to hold in your head and verify completely, large enough to be a meaningful commit. When in doubt, make stages smaller. Each stage runs the full loop and ends at the Hard Gate.

`docs/STATE.md` holds the ordered stage list and marks exactly one stage `current`. Never have two stages in flight. (Canonical docs live under `docs/`; the five root files - README, AGENTS, CLAUDE, LICENSE, DESIGN - are the exception. References below name docs by basename.)

## The loop

### 1. Frame (think before you build)

- Restate the feature in one or two sentences: what it does, who it's for, why now.
- Pin it to `SPEC.md` (which spec item) and `STATE.md` (which stage).
- Write the **acceptance criteria** explicitly - the observable conditions that make this "done."
- **Enumerate edge cases UP FRONT.** Empty/null/zero, max/overflow, malformed input, concurrent access, slow/failed network, unauthorized, unicode/i18n, very large inputs, timezones, partial failures, idempotency, back-button/refresh, double-submit, offline. Write them down now - each becomes a test and/or a `TESTING_CHECKLIST.md` item. This is the single highest-leverage step; do not skip it.
- **Ask every clarifying question now.** Ambiguity resolved here is cheap; resolved after building is expensive. If you would otherwise assume something, ask instead.
- **Definition of Ready (entry gate).** A stage may START only when its acceptance criteria are written and user-confirmed, its dependencies (prior stages, decisions, credentials, data) are satisfied, and blocking questions are answered (not parked). If it is not ready, resolve or re-sequence first - do not start a stage you cannot finish.
- **Flag the risky surfaces.** Note any personal/sensitive data or risky surface this stage touches (auth, external/user input, payments, file I/O, secrets, schema changes) - these trigger the security, privacy, and migration gates in `references/engineering-gates.md`.

### 2. Design (decide deliberately)

- For any non-trivial choice, open with the taste default from `references/tech-decision-patterns.md`: "the default is X; does that fit, or do we diverge?" Get sign-off before locking.
- Build the **production-ready shape** even when deferring the work: the data model carries an owner id even if v0 hardcodes it; the auth seam exists even if v0 has one provider; the reconciliation engine exists even if v0 has one source. Defer the task, never the seam.
- Record genuine architectural decisions as ADRs in `docs/planning/decisions/` (template in `references/scaffold.md`). One ADR per decision: context, options, decision, consequences.
- Keep terminology strict and consistent (meta-preference 12). If a domain word is overloaded, qualify it everywhere and note it in `AGENTS.md`.

### 3. Build (implement in small, verifiable steps)

- Work in small increments you can verify as you go. Prefer a sequence of known-good states over a big-bang change.
- **Observability-first:** structured logging, named events, metric hooks, and span/timer wrapping from the first line - not added later. No bare `print`/`console.log`.
- **Reproducibility:** every meaningful operation records its params, a params hash, and the code version.
- **Help-tooltips:** every confusable UI element ships with its `?` explanation in the same change.
- **Transparency:** if two views of a fact can disagree, surface the disagreement; never silently pick.
- For UI work, drive it through **/makeover** and **/frontend-design**; consume DESIGN.md tokens, not literals; build for every device and browser.
- **Dependencies, security, privacy as you build** (depth in `references/engineering-gates.md`): before adding a dependency, justify it and check license / maintenance / CVEs, and commit the lockfile in the same commit; apply secure defaults (validate input at the boundary, encode output for its sink, authorize every access, never log secrets or PII); minimize and flag any PII this feature touches.

### 4. Test (never skip - this is rule 2)

See `references/testing.md` for the full discipline. Minimum for every stage:

- **Unit tests** for the logic, including the edge cases from step 1.
- **Integration tests** for the seams (API + DB, component + store, etc.).
- **Property/golden tests** where they fit (pure functions, output-stability contracts).
- Run the **entire** suite and get it green - not just the new tests.
- Revisit edge cases AFTER building: implementation often reveals new ones. Add tests for them.

### 5. Manual checklist (catch what automation misses)

- Re-run the ENTIRE `TESTING_CHECKLIST.md` by hand (all prior entries + the new ones), stamping `Last run (builder)` with a real UTC time + evidence - that is how regressions in old features get caught. This is IN ADDITION to automated tests, never a replacement. A sweep script may automate the repetitive WALK to keep "entire" cheap, but it never replaces the unit + integration tests (those always exist), and you still do a full by-hand pass periodically (every phase/release boundary at least). ALWAYS hand-test any UI element Chrome DevTools can exercise. Any item genuinely not re-run this stage is marked not-run-with-reason, surfaced as a warning in `docs/STATE.md` and to the user, and resolved soon - never silently passed or piled up (see `references/testing.md` and engineering-gates.md section 0).
- Confirm the new feature works end-to-end in the real running app, AND that prior features still work (no regression).
- Add new checklist items for this feature's manual-verification surface (especially UI/UX, cross-device, cross-browser).

### 6. Audit (the mandatory deep-review gate)

Run the reconciled deep audit from `references/audit-and-review.md`: an independent Codex review (codex-plugin-cc `/codex:review` or `/codex:adversarial-review` when installed, else the `codex review` CLI) on the change AND an independent Claude review subagent, then reconcile the findings. Fix every real issue. Surface and resolve disagreements transparently. This gate is not optional and is not descoped for time.

### 7. Reflect and propose improvements (mandatory - collaborate out loud)

The feature works - now deliberately look for how to make it (and the next features) better, and SHARE what you find. The user explicitly wants your proactive ideas, insight, and questions, not silence. Do this after every feature, however small:

- **Edge cases, one more time.** Implementation always reveals cases the Frame step missed. Sweep again; add tests + `TESTING_CHECKLIST.md` entries for any new ones, and loop back to test them if they matter.
- **Architecture and code.** Now that it exists: is there a simpler seam, a refactor, removed duplication, a clearer abstraction, a perf win, tech-debt to log? Propose concrete improvements - do the cheap ones now, file the rest as stages.
- **Design and UI/UX.** Ask how this surface could be more usable, clearer, or more delightful. Run the relevant /makeover action skills (/critique, /polish, /arrange, /animate, /colorize, /distill, /harden, /adapt) against `DESIGN.md`, and pitch concrete upgrades expressed in the DESIGN.md language - never drift from the system. Verify any idea live in Chrome DevTools (crash-safe).
- **New information -> future planning.** Capture anything that came to light that should change the plan: a better library or pattern, a newly-visible risk, a scope discovery, a user-facing opportunity. These update `SPEC.md` and `docs/planning/roadmap.md`.
- **Share and ask.** Present the insights and the open questions to the user. Record accepted changes in `SPEC.md` / `docs/planning/roadmap.md` / `ASSUMPTIONS.md` / new `STATE.md` stages; park good-but-later ideas in the roadmap's ideas list (or `DESCOPED.md` with sign-off). Never silently drop an insight - either act on it, schedule it, or log it.
- **Re-gate after changes; converge.** If reflection changes any code, behavior, dependency, schema, infra, or UI, RESET the gate: re-run Test -> Manual checklist -> Audit before Account/Commit/Advance (the prior audit does not cover post-audit changes). Right-size the reflection to the change's risk, and converge: the edge-case sweep here targets cases the implementation NEWLY revealed (do not re-enumerate the Frame list - "nothing new" is a valid, fast outcome), and ideas become future stages rather than an endless loop-back.

### 8. Account (write down reality, now)

- Log any assumptions made this stage to `ASSUMPTIONS.md`, and highlight them to the user at the stage's end.
- Log any approved descopes to `DESCOPED.md` with the reason and the sign-off.
- Capture durable learnings in their home (e.g. SEO findings -> `SEO.md`).
- Update `SPEC.md` (feature status), `STATE.md` (stage status + next), `CHANGELOG.md` (what changed), and persistent memory (anything not derivable from code). Do this in THIS stage, never "later."
- **Capture lessons from any mistakes** this stage (a bug, a wrong assumption, a tool/process misstep) into the project's lessons log (the `AGENTS.md` "Lessons learned" section, or `docs/LESSONS.md`), each with how to avoid it next time; promote general ones to persistent memory. The point is to not repeat mistakes.

### 9. Commit and push verified increments

- One logical change per commit. Conventional Commits: `type(scope): summary`.
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`. Breaking change: `type(scope)!: ...` and/or a `BREAKING CHANGE:` footer.
- Body explains the why when not obvious; footer references issues/ADRs.
- Examples:
  - `feat(prayer-times): add high-latitude angle method with help tooltip`
  - `test(zakat): cover nisab edge cases at gold/silver boundary`
  - `fix(qibla): correct bearing when user longitude crosses antimeridian`
  - `docs(state): mark stage 4 complete, set stage 5 current`
- **Commit and push automatically.** Publish each small, reviewed change on its intended branch and verify the remote tip. Preserve unrelated work.

### 10. Advance (only through the Hard Gate)

- Verify the Hard Gate (in SKILL.md) is fully green. If any box is unchecked, the stage is not done - finish it; do not descope a box.
- Update `STATE.md`: mark the stage done, set the next stage `current`, note the next action.
- For any change that ships to a running environment, state AND verify the rollback path (revert + redeploy, down-migration, or feature-flag off) before advancing (`references/engineering-gates.md` section 6).
- Briefly report to the user: what shipped, what's next, any assumptions/decisions that need their eyes.

## On gating strictness

The gate is HARD (the user's choice): a feature may not advance until every applicable Hard Gate box is true. **Descoping is a last resort, never a routine option - the default is: do not descope.** Never decide to cut anything on your own. If something genuinely cannot be delivered in this stage, STOP and ASK the user first (or, if it only surfaces mid-stage, raise it at the checkpoint with the specific reasons and let the user decide); only with their explicit confirmation is anything cut, recorded in `DESCOPED.md` with the reason and the sign-off. Required testing and the audit are NEVER descoped at all, even with sign-off - instead shrink the stage or leave it in progress. There is no "we'll come back to the tests" - that is exactly the failure mode this skill exists to prevent. (A genuinely non-applicable gate - e.g. no schema change, so the migration gate - is marked "N/A" in the stage notes; that is not a descope.)

## When the user says "just a quick thing"

Small does not mean ungated. A one-line fix still gets: a test that would have caught the bug, the manual checklist for the touched area, the audit (scoped), and a conventional commit. The loop scales down in size, never in rigor (see `references/engineering-gates.md` section 0 on risk-tiering the DEPTH, never the integrity).

## Spikes and unknowns

Not every unknown is a buildable stage. When uncertainty is high (feasibility, a library choice, a perf question), run a SPIKE - a timeboxed, explicitly-throwaway investigation - BEFORE framing the stage. A spike is exempt from the full Hard Gate (its output is knowledge, not shippable code), but it is timeboxed, its code is thrown away or quarantined (never silently shipped), and its conclusion is recorded (an ADR, a roadmap update, or a newly-framed stage). See `references/engineering-gates.md` section 15.
