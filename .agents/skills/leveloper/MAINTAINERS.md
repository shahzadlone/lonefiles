# Maintaining the leveloper skill

## What this skill is

Leveloper is Shahzad Lone's personal operating system for building production-ready software: the process discipline (the loop, the files, the gates, the memory) plus the engineering-taste prior (`references/tech-decision-patterns.md`). It is technology-agnostic and is invoked to start, adopt, or drive any software project.

## Invariants - keep these true when editing

1. **ASCII only.** Every file here obeys the user's no-mojibake rule: codepoints 0x20-0x7E plus tab/newline. No em dashes, en dashes, arrows, smart quotes, ellipses, or bullets. Use ` - `, `->`, `+/-`, `...`, straight quotes, and `-`/`*` for lists. Check with: `LC_ALL=C grep -rnP '[^\x00-\x7F]' .` from the skill root - it must return nothing.
2. **The taste prior is a prior, not a law.** `references/tech-decision-patterns.md` records defaults to confirm, never rules to impose. Any edit that turns "the default is X, confirm or diverge" into "always do X" is wrong. When the user's preferences genuinely change, update that file (that is its job).
3. **Testing and the audit gate are never softened; descoping is a last resort.** The Hard Gate in SKILL.md and the "never descope" rule are the reason this skill exists. Do not add escape hatches that let a stage advance without tests, the manual checklist, or the reconciled audit. The default is: do not descope anything. Descoping is only for a genuinely dire situation, never unilateral - the agent STOPS and asks the user first (or flags it at the checkpoint with reasons), and only an explicit user sign-off, logged in DESCOPED.md, cuts anything. Required testing and the audit are NEVER descoped at all, even with sign-off - instead shrink the stage. Right-size the DEPTH of a check to the change's risk (`references/engineering-gates.md` section 0), but never the integrity - a gate too heavy to honor gets bypassed, which is the failure this skill prevents.
4. **SKILL.md stays lean; depth lives in references/.** Progressive disclosure: the model reads SKILL.md every time and pulls a reference only when that phase is active. Keep SKILL.md a navigable operating system; push detail down.
5. **Two independent audit sources.** The audit gate is a Codex (OpenAI) review (via the `codex-plugin-cc` plugin when installed, else the `codex review` CLI) + an independent Claude review, reconciled. If Codex is unavailable, the fallback is a second differently-prompted Claude review - never a single pass. Keep both sources and the reconcile step.
6. **One source of truth per fact, one layout per project.** `docs/STATE.md` is authoritative for "where are we"; `AGENTS.md` (root) for shared conventions; `CLAUDE.md` (root) only for Claude-specific notes; `DESIGN.md` (root) for brand. All other canonical docs live under `docs/`; only README, AGENTS, CLAUDE, LICENSE, DESIGN stay at root. Keep this layout identical across every project that uses the skill, so any Leveloper repo is familiar. Don't duplicate a fact across files - link instead.

## External environment (not vendored, degrades gracefully)

- **Codex (OpenAI)** - used by the audit gate. Preferred via the `codex-plugin-cc` plugin (`/codex:review`, `/codex:adversarial-review`); falls back to the raw `codex review` CLI; and if Codex is absent entirely, the skill says so and falls back to a second Claude review. Do not make the skill hard-fail without Codex.
- **/makeover and /frontend-design skills** - used for all UI/brand/asset work. The skill references the installed versions. If they are ever unavailable, fall back to the design principles inline, but prefer the installed skills.
- **Chrome DevTools MCP** - used for live UI verification during makeover/testing, under the user's crash-safe rules (never inline snapshots; use filePath or evaluate_script).

## Refreshing the taste prior

`references/tech-decision-patterns.md` was seeded from the user's `tech-questions-answers-planning.md`. When the user makes new durable tech decisions, fold them in here so future projects inherit them. Keep it generic (no product specifics).

## File map

- `SKILL.md` - the operating system: rules, the loop, the Hard Gate, Bootstrap/Adopt, pointers.
- `references/workflow.md` - the per-feature loop and gate in full.
- `references/scaffold.md` - the canonical file set and copy-ready templates.
- `references/testing.md` - the testing discipline.
- `references/audit-and-review.md` - the reconciled codex + Claude audit.
- `references/tech-decision-patterns.md` - the engineering-taste prior.
- `references/memory-and-state.md` - STATE.md format and memory discipline.
- `references/engineering-gates.md` - the production-grade per-feature gates (security, supply-chain, migrations, observability outcomes, rollback, feature flags, a11y, perf budgets, privacy, API contracts, release, CI/CD governance, flaky tests, spikes) and risk-tiering.
