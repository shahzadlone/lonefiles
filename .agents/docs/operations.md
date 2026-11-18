# Operations

## Restore and regenerate

Restore explicit dotfiles through the existing bare repository; keep native
credentials and runtime state outside that restore. Install the pinned
compiler outside the publishable tree:

```sh
cd ~/.agents
scripts/install-rulesync
scripts/sync-instructions --check
scripts/validate-skills
```

After editing rule sources, privately back up affected outputs, run
`scripts/sync-instructions`, then run its `--check` mode. The wrapper preflights
both scopes, checks the pinned version, refuses linked instruction outputs and
unexpected operations, and never stages files or starts a watcher. Apply in an
exclusive maintenance window. Multi-file generation is not atomic.

Claude uses relative per-skill links committed separately from their targets.
Codex and Kimi discover public skills directly. Restart sessions after changing
discovery. Never replace a whole client directory with a common link.

## Native compaction

`scripts/set-compaction` merges only documented Claude and Codex fields,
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
- Kimi/Pi free-token reserves and Gents profile controls have other meanings;
  do not copy 300000 into differently defined fields.

Diagnostics plus a short successful session verify configuration and basic
operation. They do not prove an actual 300K boundary, summary quality, recovery,
cost savings or every model's capacity.

## Publication and rollback

Use `lit s`, inspect intended staged blobs and commit explicit paths. Commit
public source and rendered instructions together. Never add a whole client
home to capture one setting. No push or history rewrite is part of rollout.

For rollback, stop only your own writers, compare current outputs and restore
affected originals from the private backup. Preserve intervening edits and
credentials; restore links as links. Remove only owned discovery links, keeping
canonical sources and vendor-managed roots.

Retain old native skill implementations, previous instructions and legacy
Kimi data until final user-approved retirement. Active default instruction
paths and working links are not obsolete. Our disposable fixture identities
and test services may be removed after their processes stop.
