# Oh My Pi

OMP is a candidate for users who need explicit main, background and fallback
model roles. Qualify a dedicated profile before using it with the gateway.
The current upstream uses `~/.omp/agent/config.yml` and `models.yml`.
Use its shared skills discovery or `skills.customDirectories` to select the
canonical library. Verify the winning source when discovered names collide.
[Models](https://github.com/can1357/oh-my-pi/blob/main/docs/models.md),
[skills](https://github.com/can1357/oh-my-pi/blob/main/docs/skills.md)

Translate the [context policy](../context-policy.json) into the model-specific
fixed trigger in `compaction.modelThresholds` (for example `"f229376"`).
Check task-level overrides, enabled model roles, retry fallback chains and
the model used for summaries. Test the effective settings, one shared skill
and companion resource, streaming and a tool round trip with the selected
provider before enabling additional roles. This is a proposed adapter.
[Settings](https://github.com/can1357/oh-my-pi/blob/main/docs/settings.md)
