# Model routing and credentials

Start `pi`, `pi-bolt`, or `omp` and select the provider and model inside
the session. Only the custom `source-llm` provider uses the private gateway. An
Anthropic, OpenAI or Kimi subscription uses its own provider's sign-in.
See [Pi family setup and portability](pi-clients.md) for the actual profile
paths, sign-in commands and dotfile restore procedure.

## Change a route or rotate a key

| Setting | Where to change it |
| --- | --- |
| Private HTTPS origin and exact model ID | `~/.config/source-llm/route.json`, fields `base_url` (origin only) and `model` |
| Gateway credential | `~/.agents/scripts/gateway-model rotate-key` prompts privately and validates the replacement before writing the owner-only `~/.config/source-llm/key` |
| Selected encrypted store (cutover pending) | Set `pass_entry` in the private route. The launcher uses the first line from that password-store entry. Rotate through `lonevault.py modify --purpose "Rotate gateway token" -- pass insert ENTRY` |
| Shared compaction target and gateway headroom | [Context policy](../harnesses/context-policy.json) |
| Daily harness | `pi`, `pi-bolt` or `omp`. The optional private `pi_binary` belongs to the legacy single-model profile |

1. Use a virtual key restricted to the exact deployment ID. For a model
   migration, update the private route's `model` field. An existing key can
   be reused once its catalog lists only the replacement model.
   Keep the origin in private configuration and use a directory mode of
   0700 and file modes of 0600.
2. Run `~/.agents/scripts/gateway-model sync`. This checks the model catalog,
   obtains the advertised input capacity and makes small real inference calls
   to Chat Completions, Messages and Responses. Each protocol must return the
   configured model ID and a response in its native shape to pass. If the
   deployment omits input capacity, provide an operator-verified `input_limit`
   in the private route. The lower of that limit and the advertised input
   limit wins.
3. Read `~/.agents/scripts/gateway-model status`. This is the last local
   verification for this route, policy and credential. Re-run sync after
   server-side changes. Start a fresh client and check a streamed tool
   round trip through the intended provider. Existing sessions may retain
   the previous route or credential. Revoke the superseded key at its issuer.
4. For a shared context policy change, also run
   `~/.agents/scripts/set-compaction` to update plain Claude and Codex.

On a new machine restore the publishable dotfiles, the private route and the
chosen credential store separately. Install the [pinned clients](pi-clients.md) for that machine. With an encrypted store, unlock it and verify recovery. With a file
credential, create the private directory and route first, then use
`rotate-key` to provision the key. Re-run sync and the client smoke. The
verification receipt and generated profiles can be recreated.

## What runs today

On 2026-11-25 the existing virtual key listed only the replacement model.
Chat Completions, Messages and Responses each returned HTTP 200 and the exact
requested model ID. Fresh Pi, Pi-Bolt and OMP sessions each called the read
tool, received the fixture contents and returned the expected value. The
older `-glm` launcher names are retained for shell compatibility and follow
the current private route.

| Client | Routing and context behavior |
| --- | --- |
| Pi | Plain `pi` reads its standard multi-provider profile. The gateway adapter adds one provider. The user selects and saves defaults in the native picker. |
| Codex | The gateway provider lives in the private `glm.config.toml` profile. `codex-glm` requires a passing Responses probe. Plain Codex uses its native provider. |
| Claude Code | `claude-glm` requires a passing Messages probe. The old hybrid launcher exits with directions. Use plain Claude for named Anthropic reviews. |
| [Pi-Bolt](../harnesses/pi-bolt/README.md) | The installed build shares Pi 1.6's native config, skills, sessions and subscription logins. |
| [Oh My Pi](../harnesses/oh-my-pi/README.md) | The installed adapter renders native YAML and selects the same gateway deployment. OMP stores its own subscriptions and can rotate among accounts of one provider. |
| [Gents](../harnesses/gents/README.md) | A named backend and profile fit a persistent agent. Its database and schema migration need independent qualification before enabling it on existing data. |
| Kimi Code and OpenClaw | Each has native model, skill and compaction settings. Check the active profile, effective budget, summary model and tool round trip separately for each. Kimi live testing is deferred. |

The shared policy requests 300000 tokens. For a gateway route the adapter uses
`min(shared target, verified input window - gateway headroom)`. The current
advertised input limit is 524288. After reserving at least 32768 tokens,
the full 300000-token compaction target fits. The larger generic token value
in model metadata is insufficient evidence for a larger input window. Native
token accounting, summaries and output reserves can move the actual boundary.
On a replacement deployment the adapter derives the budget again.

## Keep model identities distinct

Treat the provider, exact model, protocol and credential reference as one
selection. Feature-specific models, including summarizers, reviewers, retries
and subagents, also need a route. Keep fallback chains on the same approved
model or stop when the route is unavailable. For a named review, select the exact provider/model and verify the returned identity. For an audit that
requires upstream identity, verify the actual deployment in gateway records.
The single-model compatibility launchers block explicit routing overrides. The normal multi-provider pickers deliberately support switching. Gateway synchronization requires a single-model gateway catalog. Interactive commands, direct
client invocations, project settings and extensions have separate behavior.

Ask the gateway operator to enforce the virtual key's model allowlist and
disable cross-model fallback for this deployment. If a foreign ID must never
reach the gateway, an outbound filter on the client side must check the
request's exact model before forwarding. The server-side allowlist rejects
requests after arrival. Keep the upstream credential at that filter if it
must be the sole outbound path. [LiteLLM virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys)

When switching deployments, qualify each native client's protocol. For
a compatible vLLM upstream, LiteLLM documents a Responses-to-Chat bridge
including the `use_chat_completions_api` deployment option. Check Anthropic
Messages translation separately. Test streaming, a tool call followed by its
result, usage accounting and session compaction through each real client.
Keep the client-visible model ID fixed. [Responses bridge](https://docs.litellm.ai/docs/response_api),
[Messages compatibility](https://docs.litellm.ai/docs/anthropic_unified),
[Codex providers](https://developers.openai.com/codex/config-reference/),
[Claude gateways](https://code.claude.com/docs/en/llm-gateway-connect)

## Selected vault and migration

Use pass + GnuPG for machine credentials. See the [decision and operating guide](lonevault.md) for pinentry,
service identities, backups, SSH and Herdr workspaces.

In `~/.lonevault/`, the dotfiles track the public
[instructions](../../.lonevault/AGENTS.md), [recovery guide](https://github.com/shahzadlone/lonevault/blob/main/docs/RECOVERY.md) and the empty markers
`.keep`, `pass/.keep`, `snapshots/.keep`, `revocations/.keep` and `keys/.keep`. Managed gateway and MCP lookups go through the
[audit helper](../scripts/lonevault.py). Each actual read writes a begin record
and a correlated result to private `visit.log`, including failed reads.
Reuse of a previously retrieved token does not perform a lookup. Start new
client sessions after changing native provider commands. OAuth logins and SSH
use their existing credential managers.

Fresh Pi, Pi-Bolt and OMP gateway sessions each returned a live reply and
produced one successful lookup with the expected harness, model, supplied
session label and project path. A harness can supply the session context
using the four variables in the vault instructions. Missing identities are
recorded as `unknown`. Pi and Pi-Bolt share a provider file. On Linux the
helper uses the running executable to distinguish them when available.

Named lookups require an initialized `~/.lonevault/pass/` and a regular
encrypted entry there. The helper pins `PASSWORD_STORE_DIR` for the child.
Set that directory for manual `pass` administration and use the vault
helper to wrap agent operations. Give each credential an entry, for example `ai/gateway/inference`
and `discord/bots/<role>`. Keep a private inventory of entry name, consumer,
issuer and rotation procedure. The gateway launcher already accepts a
`pass_entry`. The current working key still uses the owner-only file.

Migrate one consumer at a time. For a stdio service, record its entry,
environment variable, and required format together. Store a bare token on
the first line of the vault entry. Each service assembles its authorization
value at launch. For Discord, confirm startup and identity with a read-only
check. For headless services, verify
non-interactive unlock after restart under the actual service account. Where
independent revocation matters, issue separate credentials per bot, service or
machine. Keep native OAuth sessions and hardware-backed credentials in their
supported stores and document how to sign in or recover them.

Back up the encrypted store and private route separately from dotfiles.
Password-store entry names remain visible in a backup. Keep the GPG recovery
key and its passphrase separately, and test decryption on a second machine.
After each new consumer works, revoke the old token and retire its former
plaintext location, including any old backups under your retention policy.
Use one authoritative value per credential. [Password Store](https://www.passwordstore.org/)

### Pi Discord MCP example

For the Pi server that reads `mcpServers.discord.env.DISCORD_BOT_TOKEN` as
the complete authorization value, its process needs `Bot <token>` with one
ASCII space. In an existing stdio registration, set `command` to the
absolute path of [with-secret-env](../scripts/with-secret-env). Set `args`
to the following list, replacing the example role and the final executable
and arguments with the originals:

```json
["--entry", "discord/bots/example", "--consumer", "discord-mcp", "--env", "DISCORD_BOT_TOKEN",
 "--format", "discord-bot", "--", "node", "/path/to/existing-mcp.js"]
```

After provisioning the vault entry, remove only the inline token property
and preserve the registration's other environment and settings. The launcher
accepts a bare value or a previously single-prefixed value and supplies exactly
one `Bot ` prefix. Empty values and malformed prefixes fail before the server
starts. Choose `--format raw` for a server whose SDK builds the header itself.
The gateway's Bearer header is another consumer-specific transformation.
Pi 1.6 and its matching Pi-Bolt build read `~/.pi/agent/mcp.json` natively.
OMP owns a separate MCP configuration. Check each server's actual token format.
[Discord authentication](https://docs.discord.com/developers/reference#authentication)
