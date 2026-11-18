# Shared agent configuration

Portable personal instructions and public skills live here. Rulesync 43.9.1
generates regular instructions directly at native paths; skills use native
discovery or individual links. Native settings, private skills, credentials
and runtime state have separate ownership.

Read [AGENTS.md](AGENTS.md) and [STATE.md](STATE.md) before changing this setup.
The rollout is in progress; STATE records pending tests, final review and
retained legacy material.

- [Architecture and ownership](docs/architecture.md)
- [Methodology and bare lit workflow](docs/methodology.md)
- [Regeneration, native settings and rollback](docs/operations.md)
- [Skill structure and maintenance](docs/skills.md)
- Harness notes: [Claude](harnesses/claude.md), [Codex](harnesses/codex.md),
  [Kimi Code](harnesses/kimi-code.md), [Gents](harnesses/gents.md),
  [Pi](harnesses/pi.md), [Pi-Bolt](harnesses/pi-bolt.md)

Edit `.rulesync/rules/` rather than generated instructions. Edit public skills
in `skills/<name>/`, retaining useful resources and licensing. Run
`scripts/sync-instructions --check` and `scripts/validate-skills` for checks.
See operations for initial dependency installation.

During rollout, temporary context remains in [PLAN.md](PLAN.md),
[CONTEXT.md](CONTEXT.md), [RESEARCH.md](RESEARCH.md) and [PROMPT.md](PROMPT.md).
Completed material will be consolidated after implementation and independent
review. Treat this entire directory as publishable; secrets, transcripts,
backups, browser state, diagnostics and runtime data belong elsewhere.
