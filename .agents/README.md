# Shared agent configuration

Maintain portable personal instructions and public skills once. Rulesync 43.9.1
generates regular instructions directly at native paths; clients discover or
import the library, including through Claude's local `my` plugin. Native
settings, private skill data, credentials and runtime state have separate ownership.

Read [AGENTS.md](AGENTS.md) and [STATE.md](STATE.md) before changing this setup.
Edit `.rulesync/rules/` rather than generated instructions. Edit public skills
in `skills/<name>/`, retaining useful resources and licensing.

- [Architecture and ownership](docs/architecture.md)
- [Methodology and bare lit workflow](docs/methodology.md)
- [Regeneration, native settings and rollback](docs/operations.md)
- [Pi, Pi-Bolt and OMP setup, accounts and portable extensions](docs/pi-clients.md)
- [Model routing, key rotation and vault recovery](docs/gateway.md)
- [Lonevault decision, unlock behavior, service isolation and team use](docs/lonevault.md)
- [Skill structure and maintenance](docs/skills.md)
- [Research and design decisions](docs/research.md)
- [Verification and limits](docs/verification.md)
- [Independent review and resolutions](docs/review.md)
- Harness guides for [Claude](harnesses/claude/README.md), [Codex](harnesses/codex/README.md),
  [Kimi Code](harnesses/kimi-code/README.md), [Gents](harnesses/gents/README.md),
  [OpenClaw](harnesses/openclaw/README.md), [Pi](harnesses/pi/README.md) and
  [Pi-Bolt](harnesses/pi-bolt/README.md). [Oh My Pi](harnesses/oh-my-pi/README.md)
  uses its native YAML adapter.

```sh
cd ~/.agents
scripts/install-rulesync
scripts/sync-instructions --check
scripts/validate-skills --native
```

See operations before applying changes. The installer uses a committed npm
lockfile and a dedicated runtime prefix outside this directory. The historical
skills-manager lock is [provenance](docs/provenance/skill-lock.v3.json), not an
active updater registry. Review upstream skills as patches.

Treat this entire directory as publishable. Secrets, transcripts, backups,
browser state, diagnostics and runtime data belong elsewhere. Retained old
implementations require final user approval before deletion. Kimi live testing
is deferred at the user's request; its legacy setup and rollback remain intact.
