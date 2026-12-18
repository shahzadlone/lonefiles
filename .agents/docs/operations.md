# Operations

Maintenance scripts require Python 3.11+ and PyYAML, and the pinned compiler
requires Node 22.22+. Clients can read committed native artifacts and skills
without running these maintenance tools.

## Restore and regenerate

Restore explicit dotfiles through the existing bare repository; keep native
credentials and runtime state outside that restore. Install the pinned
compiler outside the publishable tree:

```sh
cd ~/.agents
scripts/install-rulesync
scripts/sync-instructions --check
scripts/validate-skills --native
```

After editing rule sources, privately back up affected outputs, run
`scripts/sync-instructions`, then run its `--check` mode. The wrapper preflights
both scopes, checks the pinned version, refuses linked instruction outputs and
unexpected operations, and never stages files or starts a watcher. Apply in an
exclusive maintenance window. Multi-file generation is not atomic.

For Claude, restore `~/.claude/skills/my/.claude-plugin/plugin.json` and the
`~/.claude/skills/my/skills` symlink with the canonical skill sources.
Run `scripts/validate-skills --native` and check `/my:handover` in a fresh session.
Codex and Kimi discover public skills directly. Restart sessions after changing
discovery. Do not assume existing threads reloaded native instructions/settings. Never replace a whole client directory with a common link.

For Lource, restore private data separately from the skills. Bring the archive
database and its `references/` directory back under `LOURCE_DATA_DIR` (default
`~/.local/share/lource`). Use a consistent SQLite backup if its database has
active writers. A fresh checkout can use the standup workflow with supplied
work records before the archive is restored.

## Native compaction

Edit [the shared target and headroom](../harnesses/context-policy.json).
`scripts/set-compaction` renders the public fragments and merges documented Claude and Codex fields,
preserves unrelated settings, validates syntax and saves changed originals in
private local-state backups. An explicit Claude auto-compaction disablement
must be resolved before applying; the script does not silently override it.

- Claude: autoCompactWindow 300000, with an explicit Opus 5.5 model entry.
  Model-specific settings, environment, CLI and managed settings can affect
  the result. Use `/autocompact` and `/context all` to see the native result.
  An internal buffer may trigger summarization below the configured window.
- Codex: model_auto_compact_token_limit 300000, scope total. The used-token
  trigger is constrained by real model capacity and native headroom. Do not
  invent a larger model_context_window to force an unsupported limit.
- Run `scripts/gateway-model sync` to update Pi, Pi-Bolt and OMP. For an
  unchanged verified gateway, `sync-clients` refreshes the native settings
  without making inference calls. Gents uses a fractional threshold. Kimi
  Code and OpenClaw have separate native controls.

Diagnostics plus a short successful session verify configuration and basic
operation. They do not prove an actual 300K boundary, summary quality, recovery,
cost savings or every model's capacity.

## Publication and rollback

Use `lit s`, inspect intended staged blobs and commit explicit paths. Commit
public source and rendered instructions together. Never add a whole client
home to capture one setting. Commit and push each reviewed increment and verify its remote branch.

For rollback, stop only your own writers, compare current outputs and restore
affected originals from the private backup. Preserve intervening edits and
credentials; restore links as links. Remove only owned discovery links, keeping
canonical sources and vendor-managed roots.

Retain old native skill implementations, previous instructions and legacy
Kimi data until final user-approved retirement. Active default instruction
paths and working links are not obsolete. Our disposable fixture identities
and test services may be removed after their processes stop.


For a bounded Claude qualification invocation, filesystem-root Read patterns
use two leading slashes, such as `Read(//absolute/public/fixture/**)`. Glob and
Grep path rules are not substitutes for Read rules. Keep these grants scoped
to the invocation and verify actual tool results. See
[Claude permissions](https://code.claude.com/docs/en/permissions).


The dedicated tools prefix is `~/.local/share/agent-config-tools`. The installer
copies the committed manifest/lock there and uses `npm ci --ignore-scripts`;
keep unrelated packages out of this owned prefix. Upgrade by reviewing a new
lockfile in scratch, testing its output, and committing the qualified change.

The compaction merge changes user defaults only. Codex trusted-project
`.codex/config.toml` and selected `$CODEX_HOME/<name>.config.toml` profiles can
override them. Claude project/local/managed settings, environment variables and
CLI flags can override or disable user defaults. Verify a fresh effective
session rather than treating the merge's exit code as proof of precedence.
Codex 0.169.0 limits its trigger using the resolved model window in its
[pinned model implementation](https://github.com/openai/codex/blob/rust-v0.169.0/codex-rs/protocol/src/openai_models.rs#L543).


Codex 0.169.0 app-server does not accept the runtime --profile flag. Its default
config/read check here verifies base user settings; qualify a selected profile
through the actual runtime path rather than assuming that diagnostic selected it.
