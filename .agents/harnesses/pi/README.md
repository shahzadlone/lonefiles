# Pi

Use `pi-glm` for the verified Chat Completions route. The launcher sets
`PI_CODING_AGENT_DIR` to `~/.local/share/agent-gateway/pi`, writes native
`models.json` and `settings.json` there, and links its `AGENTS.md` to the
generated common instructions. The native skills setting points at
`~/.agents/skills`. The model configuration resolves the gateway key on demand.

On 2026-11-24, Pi 0.52.9 bundled with OpenClaw completed a real model/tool
round trip. Its loader resolved 48 canonical skills, common instructions and
the typography companion resource. Use a standalone pinned Pi executable when
you want an upgrade lifecycle independent of OpenClaw. Set the private route's
`pi_binary` or install `pi` on PATH, then rerun verification.

`compaction.reserveTokens` is free headroom. The launcher calculates it from
the verified input capacity and the [shared policy](../context-policy.json).
For profile ownership, rotation and protocol results see the
[gateway runbook](../../docs/gateway.md). [Pi models](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/models.md),
[skills](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md),
[compaction](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/compaction.md)
