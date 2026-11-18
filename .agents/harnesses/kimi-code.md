# Kimi Code integration

Status: native modernization completed on 2026-11-18 at the user's explicit
request. Shared-instruction/skill loading remains to be qualified in a model
session after normal authentication. No Rulesync integration is installed.

## Product and installation

- Current default: Kimi Code 2.6.3, verified against official GitHub/npm latest
  metadata at installation time.
- Installation: reviewed official native installer, explicit release version,
  successful checksum verification. No Node/npm installation was required.
- Default launcher: ~/.local/bin/kimi points to ~/.kimi-code/bin/kimi.
- Rollback: kimi-legacy retains Python Kimi CLI 1.49.0 and its original runtime.
  Legacy registration is deliberately retained until the new client is usable
  after authentication; do not run the old tool's updater over the new launcher.
- Shell startup files and the shared skill library were not modified.

## Sources, native paths and ownership

| Surface | Path / owner | Publication |
| --- | --- | --- |
| Shared instructions | ~/.agents/AGENTS.md; shared source owner | Reviewed non-secret source, already natively discoverable by this product |
| Kimi-only instructions | ~/.kimi-code/AGENTS.md; native instruction owner if adopted | Optional reviewed text; no common-core duplicate |
| Runtime configuration | ~/.kimi-code/config.toml; native client/user | Keep the real mixed/private file outside tracked dotfiles |
| UI preferences | ~/.kimi-code/tui.toml; native client/user | Native for now; classify a future template independently |
| MCP definitions | ~/.kimi-code/mcp.json; native client/user | Native/private for now; never copy resolved credentials into shared sources |
| Portable skills | ~/.agents/skills; existing manager per path | Direct shared discovery, pending actual loading/duplicate checks |
| Kimi-only skills | ~/.kimi-code/skills; native/installer owner | Preserve existing ownership; no automatic shared-library merge |
| Credentials, sessions, logs, migration reports, updates | ~/.kimi-code native private state | Untracked and outside ~/.agents |
| Legacy data and rollback backup | Private native/backup locations outside shared sources | Retain through qualification; no publication |

The newer product's native home is .kimi-code, not the archived Python
implementation's .kimi directory. Its data-home override also relocates private
state and must never point into ~/.agents.

## Instruction selection and native variations

Pinned 2.6.3 source loads branded personal AGENTS.md, then the generic
~/.agents/AGENTS.md, then project instructions. Verify this in the installed
client and relevant working directories before declaring the shared rollout
complete. Branded text is not automatically a stronger override.

Keep universally applicable common guidance in the shared entry. Keep
Kimi-specific additions in the native branded entry or another supported
native setting. Do not link/generate a second copy of the shared core into the
branded entry. If future generation cannot preserve this separation, leave
this client's instruction delivery native.

Model, thinking/effort, compaction, permissions, hooks, UI and extension settings
remain in supported native formats. Current compaction uses a free-context
reserve; no shared 300k policy has been applied. Preserve actual effective
settings and explicit disables when qualifying any future common mapping.

## Migration and verification receipts

The official migrator completed with no session failures or conflicts. Existing
legacy file contents were checked against the private pre-upgrade snapshot and
were unchanged. Native configuration, UI preferences, MCP declarations and
nonempty session history were migrated privately. No old credential state was
deleted; OAuth credentials are not copied by the vendor migration procedure.

Compatible telemetry and default-thinking preferences omitted by the migrator
were preserved explicitly. The latter maps to thinking.enabled. A parsed
comparison confirmed unrelated native settings were unchanged. Original values
and detailed reports remain private, not in this note.

Unmapped legacy options: skip_afk_prompt_injection, show_thinking_stream and
notifications. The old notification structure describes different runtime
behavior from the new TUI notification preferences; do not equate the names.
No unsupported values were inserted into the new configuration.

Successful checks: default command reports 2.6.3; fallback reports 1.49.0;
new CLI help works; native kimi doctor exits 0. These checks establish local
installation/configuration validity, not a live authenticated model request.

## Remaining checks and rollback

Use the normal new-client /login flow. Then qualify loaded instruction sources,
working-directory scope, skill discovery/duplicates, companion resources and
native-only variations. Existing source/skill expectations must not be inferred
from the migration's exit code.

Before changing or removing this integration, preserve intervening native
edits. To roll back the command, restore the privately preserved original
launcher or select kimi-legacy; retain both native data homes and the private
backup. Do not delete credentials/history or force an old client to open the
new profile. Retire the legacy package only after the new client is usable
and rollback retention is no longer needed.

## Primary sources

- [Release 2.6.3](https://github.com/MoonshotAI/kimi-code/releases/tag/%40moonshot-ai/kimi-code%402.6.3)
- [Installation](https://moonshotai.github.io/kimi-code/en/guides/getting-started)
- [Migration](https://moonshotai.github.io/kimi-code/en/guides/migration.html)
- [Data locations](https://moonshotai.github.io/kimi-code/en/configuration/data-locations.html)
- [Native configuration](https://moonshotai.github.io/kimi-code/en/configuration/config-files)
- [Pinned instruction loader](https://github.com/MoonshotAI/kimi-code/blob/%40moonshot-ai/kimi-code%402.6.3/packages/agent-core-v2/src/agent/profile/context.ts)


## Shared rollout qualification, 2026-11-18

The public shared library now has 46 skills. Pinned 2.6.3 source confirms generic
`.agents/skills` discovery and native branded skills in `.kimi-code/skills`.
Two private personal skills have native private links; nothing private is
linked into `.agents`. Common instructions are discovered from the generated
`.agents/AGENTS.md`; no duplicate branded common file is generated.

`kimi doctor` passed. ACP initialize succeeds, but session creation returns an
authentication-required error until normal login. The process also encountered
the machine's nearly exhausted Linux inotify-instance quota. No unrelated
process was killed and no system limit was changed. Live discovery/resource
qualification remains pending those conditions; source inspection is not its
substitute. The user has been asked only to complete normal login, with no
credential or login code requested.
