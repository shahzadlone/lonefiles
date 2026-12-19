# Oh My Pi

Start `omp`. Use `/models` for the model hub and `/login` for subscriptions.
The [native settings fragment](config.yml) enables automatic compaction and
shared skill discovery and disables automatic cross-model retry.
`scripts/gateway-model sync` merges it into `~/.omp/agent/config.yml`, adds
the gateway to `models.yml` and applies the common token limit using OMP's
fixed trigger. The default profile stores login state privately in `agent.db`.

## Terminal screen

Use `tui.screen: fullscreen` in the fragment to keep the composer at the
bottom while scrolling the transcript with Page Up, Page Down or the wheel.
`inline` uses terminal scrollback instead. This applies to plain terminals,
not Tern. Start a fresh session after changing the default.

For a screen-only change, edit `tui.screen` in the fragment and apply the
same value locally without a gateway lookup or changes to other clients:

```sh
omp config set tui.screen fullscreen
omp config get tui.screen
```

The regular `scripts/gateway-model sync-clients` merge also applies the
fragment, but does not run automatically at launch. Do not use the entire
fragment as an `omp --config` startup overlay: it replaces local extension
and skill directory lists instead of adding missing entries.

In isolated terminals on OMP 19.7.1, Page Up and Page Down scrolled the
fullscreen transcript while the bottom composer retained typed text.
Inline left scrolling to the terminal. The screen setting is OMP-specific;
Pi and Pi-Bolt use `tuiMode` in their own settings.

## Shared resources

Shared instructions and skills are portable to Pi. Keep OMP roles, account
policies, tool permissions and extension entrypoints scoped to OMP.
The native global AGENTS file applies to main sessions and advisors. Task
subagents have their own inheritance rules. See [Pi family setup](../../docs/pi-clients.md),
[OMP context files](https://github.com/can1357/oh-my-pi/blob/main/docs/context-files.md)
and [provider credentials](https://github.com/can1357/oh-my-pi/blob/main/docs/providers.md).
