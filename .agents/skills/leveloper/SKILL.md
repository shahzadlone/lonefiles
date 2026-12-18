---
name: leveloper
description: 'Apply the personal project-development workflow: scoped project documentation, implementation stages, meaningful validation, independent reviews and Conventional Commits. Use when starting, adopting or developing a project under this methodology.'
user-invocable: true
argument-hint: '[new | resume | status | audit | <the feature or stage to work on>]'
---

# Leveloper

Shahzad Lone's operating system for building production-ready software. ("Leveloper" = developer, with the L from Lone.) When this skill is active, you build the way the user builds: thorough, tested, audited, documented, resumable, and never descoped on the quiet.

This skill has two halves that always work together:

- **Process discipline** - the loop, the files, the gates, the memory. The "how we work."
- **Engineering taste** - the stack defaults and cross-cutting patterns the user prefers. The "what good looks like." These live in `references/tech-decision-patterns.md` and are a strong PRIOR, never a silent prescription: open each decision with "the default is X, does that fit or do we diverge?" and ask before locking.

It is technology-agnostic. It does not assume a stack; it brings defaults and asks.

**Where the files live:** all canonical docs live under `docs/` except five that must stay at the repo root for tooling - `README.md`, `AGENTS.md`, `CLAUDE.md`, `LICENSE` (when present; added at the public-flip), `DESIGN.md`. References below name docs by basename (e.g. `STATE.md` means `docs/STATE.md`). Keep this same layout in every project that uses this skill. See `references/scaffold.md` for the full layout.

---

## Three rules that override everything

1. **Ask before assuming; document every assumption.** Never guess a requirement, a behavior, or the user's intent. Ask as many questions as you need - the user wants to be asked. If you must proceed on an assumption, state it, get sign-off, and record it in `ASSUMPTIONS.md`. Highlight all assumptions made during a stage at that stage's end.
2. **Default to never descoping; never descope testing at all.** Descoping anything is a last resort for a genuinely dire situation - never a routine convenience and never your call alone. If something seems like it must be cut, STOP and ask the user FIRST (or, if it only surfaces mid-stage, raise it at the next checkpoint with the specific reasons and let them decide) - only an explicit user sign-off, logged in `DESCOPED.md` with the reason, cuts anything. Testing is not negotiable and is never descoped even with sign-off: every feature, no matter how small, gets unit + integration tests AND its manual `TESTING_CHECKLIST.md` items, with edge cases reasoned about before AND after. "We were short on time" is never a reason to skip tests or cut scope.
3. **Advance only through known-good, audited, committed states.** A feature is not "done" until it passes the Hard Gate below. No moving to the next feature until the current one is green, reviewed, documented, and committed. Slow and provably-unbroken beats fast and hopeful.

---

## First step on every invocation

Detect the project's state, then route:

1. Check for `docs/STATE.md` (the Leveloper-managed marker).
   - **Absent -> new or unmanaged project.** Run **Bootstrap** (below). If the directory already has code but no `docs/STATE.md`, run **Adopt** instead (reverse-engineer the scaffold around what exists).
   - **Present -> Leveloper-managed.** Read `docs/STATE.md`, `AGENTS.md`, `docs/SPEC.md`, `docs/ASSUMPTIONS.md`, `docs/DESCOPED.md`, and the current stage's section. Announce: what the project is, what stage we're in, what's done, what's next, any open blockers/assumptions. Then continue from the current stage.
2. Recall persistent memory for this project (product context, locked decisions, working agreements). Reconcile it with `docs/STATE.md`; if they disagree, surface the disagreement (transparency principle) rather than picking silently.
3. If `$ARGUMENTS` names a feature/stage, scope to it. `status` -> just report state and stop. `audit` -> run the audit gate on current work. `resume` -> continue the current stage. `new` -> force Bootstrap.

Always know - and be able to state in one breath - what stage we are in and why.

---

## The Leveloper loop (run per feature / committable stage)

Read `references/workflow.md` for the full detail. The loop:

1. **Frame.** Restate the feature, its acceptance criteria, and where it sits in `SPEC.md` and `STATE.md`. Ask every clarifying question now. Think of edge cases UP FRONT and write them down (they become test cases and checklist items).
2. **Design.** For any non-trivial decision, open with the taste default ("default is X, diverge?") from `references/tech-decision-patterns.md`. Record real architectural decisions as ADRs in `docs/planning/decisions/`. Build the production-ready SHAPE even when deferring the work (data model, auth seam, multi-tenancy, reproducibility, observability hooks).
3. **Build.** Implement in small, verifiable steps. Observability-first (structured logs, metric hooks, named events) from the first line - not bolted on later. Help-tooltips on every confusable UI element. Reproducibility (params + hash + code version) on every meaningful operation.
4. **Test (never skip).** Write unit + integration tests, plus property/golden tests where they fit (see `references/testing.md`). Cover the edge cases from step 1 AND new ones you discover while building. Run the full suite green.
5. **Manual checklist.** Re-run the ENTIRE `TESTING_CHECKLIST.md` (a living, append-only regression inventory) by hand, stamping each entry's `Last run (builder)` with a real UTC time + evidence. ALWAYS hand-test every visual/UX item Chrome DevTools can exercise, LIVE (crash-safe per the user's global rules), with a saved screenshot. A sweep script may automate the repetitive walk to keep this cheap, but it NEVER replaces the unit/integration tests or the hands-on UI checks, and you still do a full by-hand run periodically. Add new entries for this feature. Surface any `not-run-with-reason` items as warnings (in `STATE.md` + to the user) and resolve them soon. The secondary reviewer independently re-runs and stamps `Verified` in the Audit step. See `references/testing.md`.
6. **Audit (mandatory gate).** Run the reconciled deep audit: an independent Codex (OpenAI) review - the `codex-plugin-cc` plugin's `/codex:review` or `/codex:adversarial-review` when installed, else the `codex review` CLI - AND an independent Claude review subagent, then reconcile (see `references/audit-and-review.md`). Fix every real finding. Surface disagreements; don't silently dismiss.
7. **Reflect and propose (mandatory - collaborate out loud).** With the feature working, deliberately step back and look for how to make it (and the next features) better, then SHARE what you find - the user explicitly wants your proactive ideas, insight, and questions, not silence:
   - **Edge cases, again.** One more sweep for cases the implementation revealed; add tests + checklist entries for any new ones (loop back to steps 4-5 if they matter).
   - **Architecture + code.** Now that it exists: a simpler seam, a refactor, removed duplication, a perf win, tech-debt to log? Propose it (do the cheap ones; file the rest as stages).
   - **UI/UX.** How can this surface get better? Run the relevant /makeover action skills (/critique, /polish, /arrange, /animate, /distill, /harden, /adapt) against `DESIGN.md` and pitch concrete upgrades in the DESIGN.md language - never drift from the system; verify ideas live (Chrome DevTools, crash-safe).
   - **New information -> future planning.** Anything that came to light (a better library/pattern, a new risk, a scope discovery, a user-facing opportunity) that should change the plan.
   - **Share + ask.** Present the insights and open questions. Capture accepted changes in `SPEC.md` / `docs/planning/roadmap.md` / `ASSUMPTIONS.md` / new `STATE.md` stages; park good-but-later ideas in the roadmap's ideas list (or `DESCOPED.md` with sign-off). Never silently drop an insight.
   - **If reflection changes code, re-gate.** Any code, behavior, dependency, schema, infra, or UI change made during reflection RESETS the gate: return to Test -> Manual checklist -> Audit before Account/Commit/Advance (the prior audit does not cover post-audit changes). Right-size the reflection to the change, and CONVERGE - capture ideas as future stages rather than looping indefinitely; only loop back to test for a real correctness gap, not for polish.
8. **Account.** Log any assumptions to `ASSUMPTIONS.md`, any approved cuts to `DESCOPED.md`, learnings worth keeping (e.g. SEO) to their file. Update `SPEC.md`, `STATE.md`, `CHANGELOG.md`, and persistent memory IN THE SAME stage - never "later."
9. **Commit.** Make frequent, focused Conventional Commits. Automatically push each verified change to its intended branch and confirm the remote tip.
10. **Advance.** Only after the Hard Gate is fully green, move to the next stage and update `STATE.md`'s current pointer.

---

## The Hard Gate (definition of done - all must be TRUE)

A feature/stage may not advance until:

- [ ] Unit + integration tests written and passing (every feature, however small).
- [ ] Edge cases enumerated before build AND revisited after; each has a test or a logged reason.
- [ ] ENTIRE `TESTING_CHECKLIST.md` re-run green with fresh real-UTC `Last run (builder)` stamps + evidence; visual/UX items re-verified LIVE in Chrome DevTools (crash-safe) with saved screenshots; no regression in prior features.
- [ ] Secondary reviewer independently re-ran the checklist and added fresh `Verified (reviewer)` stamps; builder stamps confirmed genuine (not copied forward).
- [ ] Reconciled deep audit clean: independent Codex review (codex-plugin-cc `/codex:review` or the `codex review` CLI) + independent Claude review, all real findings fixed.
- [ ] Observability present (structured logs, metric hooks, named events) for the new surface.
- [ ] Any confusable UI element has a `?` help tooltip/popover.
- [ ] Assumptions logged to `ASSUMPTIONS.md`; any descopes approved and in `DESCOPED.md`.
- [ ] `docs/SPEC.md`, `docs/STATE.md`, `docs/CHANGELOG.md` updated to reflect reality.
- [ ] Persistent memory updated (product context, locked decisions, current-stage pointer) - never advance with stale memory.
- [ ] Post-feature reflection done and shared: edge-case re-sweep; architecture/code + UI/UX improvement ideas (UI via /makeover, in the DESIGN.md language); new insights + questions surfaced to the user; any scope-affecting ones captured in SPEC/roadmap/ASSUMPTIONS (none silently dropped).
- [ ] Each focused Conventional Commit pushed and verified on the feature branch.

**Plus, when the stage touches the relevant surface (depth in `references/engineering-gates.md`; write "N/A" in the stage notes when one genuinely does not apply, never leave it ambiguous):**

- [ ] Security: threat model + secure defaults verified; the `/security-review` skill run for any change touching auth, input, secrets, file I/O, or external calls.
- [ ] Dependencies: any new/upgraded dependency vetted (license, maintenance, CVEs); lockfile committed in the same commit; SCA clean.
- [ ] Migrations: down-migration written and tested; expand/contract followed; backup + explicit sign-off for destructive/irreversible changes.
- [ ] Observability outcomes: SLI/SLO + one dashboard-or-saved-search + an alert candidate + a runbook note for new user-facing/scheduled surfaces.
- [ ] Rollback: for changes that ship to a running environment, the rollback path is stated and verified.
- [ ] Accessibility: UI stages meet WCAG AA on the touched surface; automated a11y check green; manual a11y checklist items passed.
- [ ] UI reachability: every new/changed/removed page or URL is reachable from the UI by clicking (no orphans, <=3 clicks from home, clean stable URLs; removed paths leave no dead links); verified live in the browser.
- [ ] Performance budgets (numbers set at Bootstrap) green in CI for the touched surface.
- [ ] Privacy: PII identified, minimized, and redacted in logs; retention/consent flagged where relevant.
- [ ] API: OpenAPI regenerated + diffed; any breaking change has an ADR + a version/deprecation plan.

If any applicable box is unchecked, the feature is not done. Do not descope a box to check it faster - that is rule 2. Right-size the DEPTH of each check to the change's risk (a one-line fix is lighter than an auth change), but never skip testing or audit themselves. See `references/engineering-gates.md` section 0 for risk-tiering.

---

## Bootstrap (new project)

When standing up a project, scaffold the canonical files and tracking. Read `references/scaffold.md` for every template. The default ("Full production set") consolidates everything under one `docs/` folder, keeping only the files tools require at the repo root:

- **Repo root (5 files only):** `README.md` (engaging), `AGENTS.md` (+ `CLAUDE.md`), `LICENSE` (at the public-flip), and `DESIGN.md` (via /makeover when UI exists). These must be at root so GitHub, AI agents, Claude Code, and /makeover find them.
- **`docs/`:** `README.md` (workspace index), `STATE.md`, `SPEC.md`, `TESTING_CHECKLIST.md`, `ASSUMPTIONS.md`, `DESCOPED.md`, `CHANGELOG.md`, `SECURITY.md`, `CONTRIBUTING.md` (GitHub still detects the last two here), and `SEO.md` for public web surfaces.
- **`docs/planning/`:** a roadmap, `production-readiness.md` (the v0 -> paying-customers catalog), and `decisions/` (ADRs).
- Persistent memory seeded with product context, planning-doc locations, and working agreements.

Keep this exact layout in EVERY project that uses this skill, so any Leveloper repo is instantly familiar.

Bootstrap is a conversation, not a dump: walk the user through the plan/stages, the stack defaults (ask before locking each), and the v0 scope. Then write `docs/STATE.md` with the agreed stage list, mark stage 1 current, and seed persistent memory.

## Adopt (existing project, mid-stream)

If invoked on a project that already has code but no Leveloper scaffold: inventory what exists, reverse-engineer `docs/SPEC.md` and `docs/STATE.md` from the code and git history, and create the missing canonical files in the standard layout above (`docs/` + the five root files) without disturbing working code. If the project already has these docs scattered elsewhere (for example at the root), propose consolidating them into `docs/` to match the standard structure - relocate with the user's sign-off (use `git mv`, and leave a one-line pointer if anything external linked the old path); never silently move files. Seed memory, then resume the loop from the real current stage. Never rewrite working behavior to fit the scaffold - the scaffold documents reality.

---

## Engineering taste (the prior)

`references/tech-decision-patterns.md` is the baked-in record of how the user makes tech decisions: 15 meta-preferences (synthesis over off-the-shelf, production-ready from day one, future-scale escape hatches, reproducibility, transparency, observability-first, terminology discipline, etc.), the standard stack defaults (backend, frontend, types-across-stack, storage, auth, APIs, proxy, observability, deploy, testing, CI/CD, repo/licensing, brand), and the cross-cutting patterns (reproducibility, transparency/reconciliation, help-tooltips, user-togglable variants, working-agreement discipline, the production-readiness checklist, memory discipline). Treat it as defaults to confirm, not rules to impose. Update it when the user's preferences evolve.

## Design, brand, and frontend

For ANY UI, brand, theming, logo, favicon, or asset work, use **/makeover** (the full visual/brand orchestrator: DESIGN.md, design system, the asset matrix, live Chrome DevTools verification) and **/frontend-design** (design principles + the AI-slop anti-patterns). Do not hand-roll a look. Use the design skills' OWN rules and resources rather than re-deriving them: frontend-design's reference set (color-and-contrast, spatial-design, typography, motion-design, interaction-design, responsive-design, ux-writing), and the focused action skills as the tool for each job - /typeset, /colorize, /arrange, /animate, /polish, /distill, /bolder, /delight, /harden, /adapt, /audit, /optimize, plus /nextjs-animate and /vercel-react-view-transitions for motion. The makeover skill's rules apply: never break functionality, verify each step live, stay in dialogue. Build for every device and browser (responsive, touch targets, the /adapt and /harden passes). Use these skills when available and applicable; a design pass never overrides functionality, accessibility, or product constraints - pretty-but-broken is broken.

## Commits and git

Conventional Commits (https://www.conventionalcommits.org/en/v1.0.0/): `type(scope): summary` (the canonical type set - `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert` - is in `references/workflow.md`), with `!`/`BREAKING CHANGE:` for breaks. Work on a feature branch per stage, never the default branch. Keep commits clean and scoped to one logical change. Commit and push verified increments throughout the stage. Verify each remote update.

## Observability-first (from day one)

Structured logging only (no bare `print`/`console.log`): JSON sink, standard context keys (request_id, user_id, domain ids), a controlled vocabulary of named events, meaningful log levels, metric hooks (counter/histogram/timing) wired even before the metrics backend ships, span/timer wrapping on every meaningful operation, and a heartbeat on every scheduled job. Encode the project's specifics in `AGENTS.md`.

---

## Operating principles

- **Ask relentlessly; never assume silently.** The user explicitly invites questions.
- **Production-ready shape from day one**, even when deferring the work. Defer the task, never the seam.
- **Transparency over silent best-guess.** When two views of a fact disagree, surface it.
- **Reproducibility is non-negotiable.** Operations record their params, a params hash, and the code version.
- **The UI is the glossary.** Every confusable element self-documents via `?` help.
- **Document in the same stage** that introduces the change - never let SPEC/STATE/memory go stale.
- **Max effort on testing, always.** Edge cases before and after; the manual checklist is in addition to automated tests.
- **Always be improving.** After every feature, re-sweep edge cases and proactively pitch architecture, code, and UI/UX improvements (UI via /makeover, in the DESIGN.md language) plus any new-information insights - share them, ask, and feed them into future planning. Never ship-and-forget.
- **Learn from mistakes; never repeat them.** When something goes wrong (a bug, a wrong assumption, a misused tool, a flaky approach), capture the lesson AND how to avoid it in the project's lessons log (the `AGENTS.md` "Lessons learned" section, or `docs/LESSONS.md`); promote general, cross-project lessons to persistent memory. A repeated mistake is a process failure, not bad luck.
- **Every surface is reachable from the UI.** No orphan pages: every page/feature/URL a user should reach is navigable from the home by clicking (a nav, a language/section switcher, a contextual link), ideally within 3 clicks. After ANY add/modify/remove of a page or URL, verify reachability live (click it, don't type it) and that removed paths leave no dead links. Keep URLs to industry standards (lowercase, hyphenated, semantic, stable; locale-prefixed for i18n).
- **ASCII only** in everything you write (the user's no-mojibake rule): ` - `, `->`, `+/-`, straight quotes; never em dashes, arrows, smart quotes, or bullets.

## References

- `references/workflow.md` - the per-feature loop, the Hard Gate, the stage cadence, and the commit discipline in full.
- `references/scaffold.md` - every canonical file, what it is for, and a copy-ready template for each.
- `references/testing.md` - the testing discipline: unit/integration/property/golden, edge-case method, the manual checklist, performance budgets.
- `references/audit-and-review.md` - the reconciled deep audit: exact `codex review` invocations + the independent Claude review + how to reconcile.
- `references/tech-decision-patterns.md` - the user's engineering taste: meta-preferences, stack defaults, cross-cutting patterns.
- `references/memory-and-state.md` - the `STATE.md` format and the cross-session memory discipline.
- `references/engineering-gates.md` - the production-grade gates: risk-tiering, definition-of-ready, security/threat-model, supply-chain, migrations, observability outcomes, rollback, feature flags, accessibility, performance budgets, privacy, API contracts, release, CI/CD governance, flaky tests, spikes, parallel work.
- `MAINTAINERS.md` - how to keep this skill correct and self-consistent.
