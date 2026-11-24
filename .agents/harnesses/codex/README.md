# Codex CLI

Use plain Codex for native OpenAI reviews. The `codex-glm` launcher
uses a separate private model/provider profile and requires a verified
Responses endpoint. The scoped provider reads `SOURCE_LLM_KEY` from the
launcher. Its exact model, review model and effective context budget are
generated from the verified route. See [gateway routing](../../docs/gateway.md).

Qualified version: 0.169.0 on 2026-11-18; selected model gpt-6.2-sol.

Rulesync's explicit global rule target writes regular `~/.codex/AGENTS.md`.
The previous link to shared AGENTS.md is privately retained as link metadata.
No AGENTS.override.md was present at admission; recheck its higher precedence
when diagnosing a later mismatch. Project guidance retains native precedence.

Codex discovers all 48 personal skills directly from `~/.agents/skills`,
including both Lource entries. Built-ins live under `.codex/skills/.system`.

config.toml remains native and private/mixed. Commit only the public
[compaction fragment](compaction.toml) and bounded merge procedure. Native config/read reports
model_auto_compact_token_limit 300000 and scope total. The cached catalog gives
gpt-6.2-sol a 500000 default window; no model_context_window override was added.
Other models may have lower effective limits and must be checked separately.

Strict startup validation passed. A fresh read-only ephemeral model session
loaded shared personal guidance, discovered frontend-design and opened its
canonical typography reference. This verifies basic operation, not an actual
300K-boundary or summary-recovery test. External MCP/apps were disabled only
for the bounded test, preserving persistent client configuration.

Rollback: restore affected native settings and prior instruction link from the
private backup after checking intervening edits. Remove only owned discovery
links; do not remove built-in or plugin roots.

Sources: [instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md),
[configuration](https://learn.chatgpt.com/docs/config-file/config-reference).


Trusted project configuration and the selected native profile can override user
compaction defaults. Verify effective settings in the project/profile actually
used. The 0.169.0 clamp is implemented in
[ModelInfo](https://github.com/openai/codex/blob/rust-v0.169.0/codex-rs/protocol/src/openai_models.rs#L543),
not asserted from the configuration reference alone.
