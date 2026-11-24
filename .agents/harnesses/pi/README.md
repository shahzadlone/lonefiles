# Pi

Start `pi` and use `/model` to switch providers in the current conversation.
The normal agent directory is `~/.pi/agent`. Pi-Bolt shares that directory.
The [settings fragment](settings.json) owns shared skill discovery and automatic
compaction. The [catalog reader](model-windows.mjs) uses the installed SDK's
model windows to apply the common token target per provider and model.

The renderer merges these fields into native settings, preserves the user's
selected default, and adds the privately configured gateway only under
`source-llm`. The other providers keep their own endpoints and login flows.
The bundled OpenClaw Pi and its previous gateway profile have separate ownership.

See [setup, account switching and extensions](../../docs/pi-clients.md) and
[Pi's provider documentation](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/providers.md).
