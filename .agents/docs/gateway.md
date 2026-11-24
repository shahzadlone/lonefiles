# Model routing and credentials

Use `pi-glm` for work on the private gateway. Start a new plain `claude`
session for an Anthropic review or a new plain `codex` session for an OpenAI
review. Leave gateway credentials and base URLs out of shell startup and
shared MCP configuration. A model switch inside an existing session can
retain its provider. A requested reviewer name alone is insufficient evidence
of which model answered.

## Change a route or rotate a key

| Setting | Where to change it |
| --- | --- |
| Private HTTPS origin and exact model ID | `~/.config/source-llm/route.json`, fields `base_url` (origin only) and `model` |
| Gateway credential | `~/.agents/scripts/gateway-model rotate-key` prompts privately and validates the replacement before writing the owner-only `~/.config/source-llm/key` |
| Encrypted-store alternative | Set `pass_entry` in the private route. The launcher uses the first line from that password-store entry. Rotate with `pass insert` |
| Shared compaction target and gateway headroom | [Context policy](../harnesses/context-policy.json) |
| Pi executable | Defaults to `pi` on PATH. An optional private `pi_binary` selects a specific installation |

1. Obtain a virtual key restricted to the exact deployment ID. For a model
   migration, change `model` in the private route before validating the new
   key. Keep the origin in private configuration and use a directory mode of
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
chosen credential store separately. Install Pi or set `pi_binary` for that
machine. With an encrypted store, unlock it and verify recovery. With a file
credential, create the private directory and route first, then use
`rotate-key` to provision the key. Re-run sync and the client smoke. The
verification receipt and generated profiles can be recreated.

## What runs today

On 2026-11-24 the replacement virtual key listed one model. The non-Flash
deployment served Chat Completions and function calls. An actual Pi 0.52.9
session invoked its read tool and returned the expected fixture content.
Pi's resource loader found all 48 canonical skills, the shared instructions
and a companion reference. The two native gateway probes both returned HTTP
400 identifying Chat Completions as the supported API.

| Client | Routing and context behavior |
| --- | --- |
| Pi | `pi-glm` writes a dedicated private Pi profile with one gateway model, an instruction link, the canonical skills path and automatic compaction. The active binary is currently bundled with OpenClaw. OpenClaw has its own profile lifecycle. |
| Codex | The gateway provider lives in the private `glm.config.toml` profile. `codex-glm` requires a passing Responses probe. Plain Codex uses its native provider. |
| Claude Code | `claude-glm` requires a passing Messages probe. The old hybrid launcher exits with directions. Use plain Claude for named Anthropic reviews. |
| [Pi-Bolt](../harnesses/pi-bolt/README.md) | Candidate for the same Pi settings on a version-qualified build. Test the dedicated profile and a separate session directory before adoption. |
| [Oh My Pi](../harnesses/oh-my-pi/README.md) | Has its own YAML, model roles, fallback chains and compaction controls. A small native adapter is needed. |
| [Gents](../harnesses/gents/README.md) | A named backend and profile fit a persistent agent. Its database and schema migration need independent qualification before enabling it on existing data. |
| Kimi Code and OpenClaw | Each has native model, skill and compaction settings. Check the active profile, effective budget, summary model and tool round trip separately for each. Kimi live testing is deferred. |

The shared policy requests 300000 tokens. For a gateway route the adapter uses
`min(shared target, verified input window - gateway headroom)`. The current
advertised input limit is 262144. The chosen reserve of 32768 gives an
estimated used-token trigger of 229376 in Pi. The larger generic token value
in model metadata is insufficient evidence for a larger input window. Native
token accounting, summaries and output reserves can move the actual boundary.
On a replacement deployment the adapter derives the budget again.

## Keep model identities distinct

Treat the provider, exact model, protocol and credential reference as one
selection. Feature-specific models, including summarizers, reviewers, retries
and subagents, also need a route. Keep fallback chains on the same approved
model or stop when the route is unavailable. Open a fresh native session for
a named review and check the provider and returned model. For an audit that
requires upstream identity, verify the actual deployment in gateway records.
The launcher blocks explicit routing overrides and requires a single-model
catalog. These checks cover its startup path. Interactive commands, direct
client invocations, project settings and extensions have separate behavior.

Ask the gateway operator to enforce the virtual key's model allowlist and
disable cross-model fallback for this deployment. If a foreign ID must never
reach the gateway, an outbound filter on the client side must check the
request's exact model before forwarding. The server-side allowlist rejects
requests after arrival. Keep the upstream credential at that filter if it
must be the sole outbound path. [LiteLLM virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys)

To enable the native gateway clients, qualify translation on the gateway. For
a compatible vLLM upstream, LiteLLM documents a Responses-to-Chat bridge
including the `use_chat_completions_api` deployment option. Check Anthropic
Messages translation separately. Test streaming, a tool call followed by its
result, usage accounting and session compaction through each real client.
Keep the client-visible model ID fixed. The current deployment only passed the
Chat Completions path. [Responses bridge](https://docs.litellm.ai/docs/response_api),
[Messages compatibility](https://docs.litellm.ai/docs/anthropic_unified),
[Codex providers](https://developers.openai.com/codex/config-reference/),
[Claude gateways](https://code.claude.com/docs/en/llm-gateway-connect)

## Recommended vault and migration

For this Linux/WSL setup, use one encrypted `pass` store outside tracked
dotfiles. Give each credential an entry, for example `ai/gateway/inference`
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
A managed alternative is 1Password CLI with a separate vault and scoped
service identity for unattended jobs. Choose one authority per credential.
[pass](https://www.passwordstore.org/),
[1Password runtime injection](https://developer.1password.com/docs/cli/secrets-environment-variables/)

### Pi Discord MCP example

For the Pi server that reads `mcpServers.discord.env.DISCORD_BOT_TOKEN` as
the complete authorization value, its process needs `Bot <token>` with one
ASCII space. In an existing stdio registration, set `command` to the
absolute path of [with-secret-env](../scripts/with-secret-env). Set `args`
to the following list, replacing the example role and the final executable
and arguments with the originals:

```json
["--entry", "discord/bots/example", "--env", "DISCORD_BOT_TOKEN",
 "--format", "discord-bot", "--", "node", "/path/to/existing-mcp.js"]
```

After provisioning the vault entry, remove only the inline token property
and preserve the registration's other environment and settings. The launcher
accepts a bare value or a previously single-prefixed value and supplies exactly
one `Bot ` prefix. Empty values and malformed prefixes fail before the server
starts. Choose `--format raw` for a server whose SDK builds the header itself.
The gateway's Bearer header is another consumer-specific transformation.
Default Pi and the dedicated Pi gateway profile have separate configurations.
Neither contained an MCP file on this WSL installation at qualification time.
Check the MCP extension and its actual config path when enabling a new profile.
[Discord authentication](https://docs.discord.com/developers/reference#authentication)
