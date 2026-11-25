# Pi, Pi-Bolt and Oh My Pi

Run `pi`, `pi-bolt` or `omp` directly. Choose the provider and model in the
session. Use `/model` in Pi and Pi-Bolt or `/models` in OMP. Select the
deployment under `source-llm` for the private gateway. Opus, Astra and Kimi each belong to
their own subscription provider. A conversation continues when you switch:
choose a fresh session if its previous messages should stay with one provider.

| Client | Native profile | How to sign in |
| --- | --- | --- |
| Pi 1.6.0 | `~/.pi/agent/` | `/login` and select the subscription. OpenAI Codex is `openai-codex`; Kimi Code is `kimi-coding`. |
| Pi-Bolt 1.3.0 | Same Pi profile, including logins and skills. This build embeds Pi 1.6.0. | Sign in once in either Pi or Pi-Bolt. |
| OMP 19.2.1 | `~/.omp/agent/`, with its own credential database | `omp login` or `/login`. OpenAI Codex is `openai-codex`; Kimi Code is `kimi-code`. |

Check the provider in the picker before selecting a model. The credential and
endpoint belong to that provider. A missing subscription login is resolved
at that provider's login screen. The gateway key stays with its one verified
model. The installed clients offer an Anthropic subscription login. Anthropic
describes its intended OAuth use and distinguishes its own client from
third-party integrations. A working request verifies access at the time of
the test. [Pi models](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/models.md),
[OMP providers](https://github.com/can1357/oh-my-pi/blob/main/docs/providers.md),
[Anthropic authentication guidance](https://code.claude.com/docs/en/legal-and-compliance#authentication-and-credential-use)

## Where to make changes

| What you want to change | Editable dotfile or private location |
| --- | --- |
| A personal instruction for every harness | [Common RuleSync source](../.rulesync/rules/00-common.md). Run `scripts/sync-instructions`. Pi and OMP's native instruction paths link to the generated common file. |
| A reusable workflow, script or reference | [Shared skills](../skills/), one directory per skill. All three clients discovered the 48 canonical entries. |
| Pi and Pi-Bolt behavior | [Pi settings fragment](../harnesses/pi/settings.json). Both clients use the same native settings. |
| OMP behavior | [OMP settings fragment](../harnesses/oh-my-pi/config.yml). Keep native settings such as retry policy and model roles here when portable and publishable. |
| Automatic compaction | [Context policy](../harnesses/context-policy.json). The renderer converts the target into Pi's per-model reserves and OMP's fixed thresholds. |
| Private gateway address or current model | Edit `~/.config/source-llm/route.json` and run `scripts/gateway-model sync`. |
| Gateway key, bot tokens and provider logins | [Credential runbook](gateway.md). Store only secret references in publishable files. |

Run `scripts/gateway-model sync-clients` after editing the native fragments,
adding a subscription provider, or upgrading Pi's model catalog. This uses the
current verification receipt and makes no inference calls. After changing the
shared numeric policy or gateway route, run `scripts/gateway-model sync` to
verify it again. The generated native model files contain the private endpoint.
Keep them and the mixed live settings outside Git. Restore from the tracked
fragments and adapter. A native picker preference is local unless you
deliberately promote a publishable setting to the appropriate fragment.

## Extensions that travel with you

Start with a shared skill when instructions, references or a script cover
the task. When it needs a slash command, tool or event, put the reusable
implementation in one module. A simple extension that registers a command
with `host.registerCommand` loaded in all three installed versions using the
same TypeScript source and `-e <path>`. Those tests registered a command and
inspected the native command catalogs without invoking a model.

For a personal extension that needs different host APIs, a suitable future
layout is `extensions/<name>/core.ts`, with a Pi entry and an OMP entry beside
it. Give the package a Pi entrypoint and an OMP-compatible entrypoint as
needed by its loaders. Keep host-specific argument conversion, tool return
types and UI hooks in those entries. Test the actual command or tool and its
error path in each host. OMP roles, sticky `RULES.md`, permission hooks and
subagent behavior have distinct semantics. To carry their intent back to Pi,
express portable guidance in the shared rules and implement any required
enforcement with the target host's supported controls. An extension can be
user-global or project-local. Decide that scope explicitly when installing it.
[Pi extensions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md),
[OMP extensions](https://github.com/can1357/oh-my-pi/blob/main/docs/extensions.md),
[Pi-Bolt extensions](https://pi-bolt.opensec.in/docs/extensions.html)

### Auto-continue

In a fresh session, send the task normally. The shared extension treats it
as the objective. For a question, the answer itself is the deliverable.
For an action request, the model checks the requested deliverables and calls
`report_task_outcome` with a short evidence summary before its final answer.
`complete`, `needs_input`, and `blocked` all stop automatic follow-ups.
If the model ends a normal run with the task still open, the extension requests
another check. It also yields if the final reply ends in a question mark or
repeats the previous reply. An abort or provider error stops the task. A new
user prompt becomes the objective in the context of the conversation.

The default limit is three additional goal checks per prompt. Ordinary tool
calls within a run have their native limits. Recording the outcome usually
takes one tool exchange even for a short answer. The model judges completion
and can mark a task complete too early or miss the outcome call and receive
an extra check. The outcome tool must be enabled. OMP's native goal, loop
and plan modes take precedence. Task state is in memory.

| Command | Effect in this session |
| --- | --- |
| `/auto-continue-off` | Disable automatic follow-ups. |
| `/auto-continue-goal` | Restore the completion-aware default for subsequent prompts. |
| `/auto-continue-max 5` | Set the follow-up cap for goal checks and manual repeats. |
| `/auto-continue-on` or `/auto-continue-set <text>` | Explicitly switch to the upstream repeat loop. It repeats even after an answer or error. Its initial cap is 100. |

The [Pi settings fragment](../harnesses/pi/settings.json) installs the pinned
npm package and filters its direct extension entry so commands register once.
Pi and Pi-Bolt use the native pre-settle hook. OMP and the legacy gateway Pi
use the [compatibility entry](../extensions/pi-auto-continue/abort-compat.js).
All four share the [task logic](../extensions/pi-auto-continue/task.js) and
the same npm installation for manual commands.
[Upstream repeat commands](https://github.com/latent-variable/pi-auto-continue)

On 2026-11-25 local RPC fixtures exercised completion, missing input, blockers,
unfinished work, cap exhaustion, abort, provider errors and manual overrides
in Pi 1.6.0, Pi-Bolt 1.3.0, OMP 19.2.1 and the dedicated gateway Pi 0.52.9.
An unfinished task also resumed in all three daily terminal clients and in
OMP's one-shot mode. With a live model, Pi and Pi-Bolt answered an arithmetic
question and stopped. OMP asked for a missing document and target language,
then waited. Repeat these checks when upgrading the clients or package.

## Multiple accounts for one provider

**OMP** supports multiple OAuth identities for one provider. Repeat `omp login
<provider>`, selecting the intended account or workspace in the consent
screen. The credential router can move a request to another eligible identity
when the first is on cooldown. The provider, quota window and eligible
accounts determine whether the request can continue. `omp usage` shows
usage, and `omp dry-balance <provider/model>` previews account selection.
The latter's default mode makes no benchmark inference calls. Keep work
and personal contexts in separate profiles when they should never share a
conversation. The configured `retry.modelFallback: false` controls switching
to a different chat model. Account selection is a separate mechanism.
[OMP provider authentication](https://github.com/can1357/oh-my-pi/blob/main/docs/providers.md)

**Plain Pi and Pi-Bolt** have one default credential slot per provider in
their shared `auth.json`. They can switch providers in one session. A
same-provider account pool requires an extension. The optional
`pi-multi-account` package advertises quota-aware account switching. It
also has cross-model and cross-provider behavior. Before adopting it, qualify
a pinned version in both hosts with exact-model-only fallback and a synthetic
limit, and review its access to the credential store. No account-management
extension is installed by this setup. Real quota exhaustion was not tested.
[Pi credential storage](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/src/core/auth-storage.ts),
[pi-multi-account](https://pi.dev/packages/pi-multi-account)

## Restore on another WSL/Linux machine

Restore the dotfiles and private gateway route/key separately. Install these
versions, or qualify a new set together. This machine uses a dedicated npm
prefix for Pi. The Pi-Bolt installer verifies its signed release and the OMP
installer verifies the binary checksum. Use the public installers from the
projects' documented URLs.

```sh
npm install --global --ignore-scripts --prefix "$HOME/.local/share/agent-config-tools/pi" @earendil-works/pi-coding-agent@1.6.0
mkdir -p "$HOME/.local/bin"
ln -s ../share/agent-config-tools/pi/bin/pi "$HOME/.local/bin/pi"
curl -fsSL https://pi-bolt.opensec.in/install.sh | PIBOLT_VERSION=bolt-v1.3.0 PIBOLT_EXTENSIONS=no sh
curl -fsSL https://omp.sh/install | sh -s -- --binary --ref v19.2.1
cd "$HOME/.agents"
pi install npm:@latent-variable/pi-auto-continue@0.1.0
scripts/gateway-model sync
```

For an existing dedicated gateway Pi profile, register the local adapter once.

```sh
PI_CODING_AGENT_DIR="$HOME/.local/share/agent-gateway/pi" pi install "$HOME/.agents/extensions/pi-auto-continue/abort-compat.js"
```

The link command is for a fresh installation. Use the subscription login flows
on the new machine. Open each client's picker, verify the provider/model,
and run a short read-only tool call before relying on a new release.
[Pi release notes](https://pi.dev/changelog), [Pi-Bolt installation](https://pi-bolt.opensec.in/docs/installation.html),
[OMP installation](https://github.com/can1357/oh-my-pi#install)
