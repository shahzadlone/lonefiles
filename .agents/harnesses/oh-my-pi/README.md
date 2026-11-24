# Oh My Pi

Start `omp`. Use `/models` for the model hub and `/login` for subscriptions.
The [native settings fragment](config.yml) enables automatic compaction and
shared skill discovery and disables automatic cross-model retry.
`scripts/gateway-model sync` merges it into `~/.omp/agent/config.yml`, adds
the gateway to `models.yml` and applies the common token limit using OMP's
fixed trigger. The default profile stores login state privately in `agent.db`.

Shared instructions and skills are portable to Pi. Keep OMP roles, account
policies, tool permissions and extension entrypoints scoped to OMP.
The native global AGENTS file applies to main sessions and advisors. Task
subagents have their own inheritance rules. See [Pi family setup](../../docs/pi-clients.md),
[OMP context files](https://github.com/can1357/oh-my-pi/blob/main/docs/context-files.md)
and [provider credentials](https://github.com/can1357/oh-my-pi/blob/main/docs/providers.md).
