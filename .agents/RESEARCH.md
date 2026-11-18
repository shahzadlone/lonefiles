> Rollout note (2026-11-18): this is the retained planning/research record.
> Current implementation is documented under docs/ and harnesses/; STATE.md
> is authoritative for outstanding work. This record will be consolidated
> after final independent review.

# Research findings and open questions

Research checkpoint: 2026-11-18 UTC. This is a primary-documentation/source
survey, not an installation, security certification or compatibility test.
URLs using `main` and latest documentation can change. Pin the exact releases
and inspect source/tests for a pilot; do not infer versioned compatibility from
this survey alone.

## Independent Opus 5.5 review and primary-agent assessment

The requested review completed on 2026-11-18 at 06:47 UTC after the usage
reset. Runtime responses reported only `claude-opus-5-5`; process exit was 0
and the final result had `is_error: false`. Claude Code 2.1.325 supported
`xhigh`; a separate native `/effort status` check confirmed it, and the review
launch used matching CLI, environment and session-setting controls. Opus could
not inspect effective effort itself; that evidence comes from the supervising
client's checks.

Opus received the seven curated documents and performed its own research with
79 WebFetch and 15 WebSearch calls. Only these tools were exposed; native
customizations and MCP were disabled for the run. It performed no local
compatibility tests. Raw reviewer output and runtime artifacts remain private
outside this publishable tree. This section is a curated assessment.

### Verdict and accepted changes

**Opus recommends native instructions and shared skills before adopting
Rulesync. The primary agent agrees with this starting point.** Keep the shared
source, native differences and open-ended target set. Qualify direct discovery,
imports and individual links first. Introduce a generator only when an observed
composition/distribution problem justifies it. PLAN.md records the revised
recommendation; no configuration integration has been installed.

1. **Separate the two Kimi implementations.** Opus identified the archived
   Python implementation and its Kimi Code successor. Local metadata then
   identified the installed tool as Python `kimi-cli` 1.49.0. Installed-source
   inspection confirmed `.kimi` defaults, without reading configured values.
   Current Rulesync targets newer Kimi Code. Qualify the installed product
   separately; an upgrade needs explicit user intent. The later user-requested
   modernization is recorded below.
   [Archived release](https://github.com/MoonshotAI/kimi-cli/releases/tag/1.49.0),
   [legacy path source](https://github.com/MoonshotAI/kimi-cli/blob/1.49.0/src/kimi_cli/share.py),
   [Rulesync target](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/src/features/rules/kimi-code-rule.ts).
2. **Account for native discovery of our namespace.** The primary agent checked
   Kimi Code 2.6.3's loader: branded personal instructions precede
   `~/.agents/AGENTS.md`, followed by project files. The prior assumption that
   this file is never global was too broad. AGENTS.md now explicitly scopes
   maintenance work. Its proposed common-entry role still needs qualification
   before global wiring. [Pinned loader](https://github.com/MoonshotAI/kimi-code/blob/%40moonshot-ai/kimi-code%402.6.3/packages/agent-core-v2/src/agent/profile/context.ts).
3. **Keep canonical skills out of generator ownership.** Global generation and
   pruning can write into the existing canonical library and remove entries
   this run did not generate. Keep the one-manager-per-path rule; qualify native
   discovery/individual links and installers' replacement behavior.
   [Pinned global-mode documentation](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/docs/guide/global-mode.md).
4. **Keep MCP native initially.** Opus found whole-map replacement and direct
   file writes in adapters. Independently, the primary agent inspected Codex
   source/tests: undeclared existing servers are replaced while unrelated
   scalar settings survive. This is static inspection, not an executed test.
   Avoid generator writes to mixed live state, especially `~/.claude.json`.
   [Codex adapter](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/src/features/mcp/codexcli-mcp.ts),
   [replacement test](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/src/features/mcp/codexcli-mcp.test.ts),
   [writer](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/src/utils/file.ts).
5. **Establish a native baseline.** Start with Claude Code and Codex, common
   instructions plus one representative skill, after inventory/preservation.
   Claude documents user-level imports. Codex global-link behavior still needs
   local qualification. Opus inspected 0.170.0 source; the local command returned
   0.169.0, so its versioned findings cannot simply be transferred.
   [Claude imports](https://code.claude.com/docs/en/memory),
   [Codex instructions](https://developers.openai.com/codex/guides/agents-md).
6. **Keep future-tool admission small and explicit.** One integration note
   records product/version, applicable common rules, native variations,
   precedence, ownership, gaps, checks and removal. Native discovery comes
   first, then imports/individual links, then qualified generation if needed.
   A new integration must not reorganize unrelated ones or imply a universal
   permission/merge model.
7. **Translate compaction semantics.** A window size, used-token trigger and
   free-token reserve differ. Keep 300k as an experimental ceiling constrained
   by actual model capacity and headroom, with checkpoint/recovery tests.
   No compaction tuning or cost/quality benchmark ran.
8. **Defer optional services.** Begin with repository checkpoints/search and
   the existing board. Memory, gateways and installers need a demonstrated
   gap and clear ownership. Ruler does not improve the initial personal setup;
   it may remain relevant for a future project-distribution need.
   [Ruler](https://github.com/intellectronica/ruler).

### Suggestions qualified or not adopted

- Opus's simple native recipe assumes newer Kimi Code and file-based clients.
  It is not established for installed legacy Kimi or Gents.
- Do not delete/retire whole skill directories from their mere existence.
  Built-in, plugin and user-managed entries may be intentional. Inspect actual
  ownership and duplicate discovery before changing individual paths.
- Keep reviewed non-secret native settings/templates in scope. Opus's blanket
  exclusion of settings files is broader than the user's goal; mixed/private
  real files still stay outside publishable sources.
- Branded instruction text does not automatically override later shared text.
  Qualify actual precedence and common-rule exclusions. A natural-language
  exception is not an authorization or permission-enforcement mechanism.
- Simplify the roadmap, but retain preservation, rollback, resource, drift and
  credential-output checks. A model echoing a marker once does not establish
  that instructions loaded exactly once.
- Use reversible fixtures before real-home wiring. Removal restores preserved
  originals and respects intervening edits. Ordinary Git commands or broad
  directory deletion are inappropriate for this bare home-worktree workflow.
- Rulesync is deferred rather than banned for every future tool. Its skills,
  MCP, hooks and permissions remain outside the first pilot. Reconsider a
  surface only with a concrete need and proven ownership/preservation.
- Qualify Gents when actually selected; a prerelease alone is not a permanent
  architectural exclusion. Preserve databases and verify companion paths.
- Retain the board without deciding legal applicability of Agent Mail's
  license. The reviewer supplied concerns, not a legal determination.
- Do not adopt an estimated one-hour migration or universal preference for
  stdio. Timing and installed-client transport compatibility were not tested.

### Evidence limits and remaining qualification

The reviewer reported incomplete retrieval of some configuration references,
the Codex global loader, Gents apply flags and the full Rulesync formats page.
Some Pi, Gents and installer sources used moving branches, and some supporting
search results were secondary sources. The primary agent checked pinned or
official sources for the concrete findings above rather than treating secondary
reports as compatibility proof.

Still needed: loaded context/scope, existing skill ownership and duplicates,
native overrides, preservation/rollback, actual model windows, and required MCP
transports/credential references. No global links, integration notes,
instruction migration, compaction changes, package installs, database imports
or publication were performed. The earlier survey below remains background,
with the Kimi/version corrections above taking precedence.

## User-authorized Kimi modernization

After the initial review, the user explicitly requested the latest supported
Kimi implementation and current methods/filenames. Official GitHub and npm
metadata both identified Kimi Code 2.6.3. The reviewed native installer verified
the download checksum; the default command now reports 2.6.3 and kimi-legacy
retains Python 1.49.0 for rollback. The official migration completed without
session failures/conflicts, and original legacy file contents were verified
unchanged. Native `kimi doctor` exited 0.

The migrator omitted compatible telemetry/default-thinking preferences; these
were preserved explicitly, mapping the latter to `thinking.enabled`, with a
parsed comparison confirming unrelated settings were unchanged. Three other
legacy options have no verified translation: skip_afk_prompt_injection,
show_thinking_stream and notifications. Their original values remain in the
legacy setup/private backup. OAuth authentication requires the user's normal
login flow; no credentials or private migration records were copied here.

Use ~/.kimi-code/config.toml for runtime configuration, tui.toml for UI,
AGENTS.md for optional Kimi-specific instructions and mcp.json for native MCP
definitions. Generic ~/.agents resources remain separate. The old Kimi facts
in the review above are historical observations, not the current default.
[Release](https://github.com/MoonshotAI/kimi-code/releases/tag/%40moonshot-ai/kimi-code%402.6.3),
[migration](https://moonshotai.github.io/kimi-code/en/guides/migration.html),
[current locations](https://moonshotai.github.io/kimi-code/en/configuration/data-locations.html),
[current configuration](https://moonshotai.github.io/kimi-code/en/configuration/config-files).

Private backups, reports and runtime state are outside ~/.agents and were
confirmed absent from the dotfiles tracked-file listing. No shared instruction
integration or canonical skill migration was performed by this upgrade.

## Portable skills and instructions

The Agent Skills specification defines a directory with SKILL.md, frontmatter
and optional supporting scripts/references/assets. Portable syntax does not
guarantee identical tool availability, permissions, invocation or hook behavior.
Keep the directory name and skill name aligned for compatibility.

- Specification: https://agentskills.io/specification
- Claude skills: https://code.claude.com/docs/en/skills
- Claude instruction sharing: https://code.claude.com/docs/en/memory
- Codex skills: https://developers.openai.com/codex/skills
- Kimi skills: https://github.com/MoonshotAI/kimi-cli/blob/main/docs/en/customization/skills.md

Codex documents direct user-level discovery under ~/.agents/skills and
symlinked skill folders. Claude documents personal ~/.claude/skills entries,
including individual folder symlinks. Pi documents direct ~/.agents/skills
discovery. Legacy Python Kimi CLI documents generic and branded directories with version-sensitive
merging/priorities; newer documentation also describes
merge_all_available_skills. Verify installed behavior rather than assuming
first-directory-only or universal merging.

Claude's AGENTS.md behavior is version- and presence-sensitive: a project
CLAUDE.md may change whether AGENTS.md is loaded, and settings can alter that.
Explicit imports remain documented. Do not assume the maintenance AGENTS.md
in this directory is a global instruction source for all tools.

## Rulesync: existing candidate, deferred after review

Rulesync provides shared-source generation/import for instructions and several
other surfaces. Its current support matrix lists Claude Code, Codex, Kimi and
Pi, with scope/feature differences. Its Kimi target concerns the newer Kimi
Code, not demonstrated support for installed Python Kimi CLI 1.49.0.
No Gents or Pi-Bolt-specific target was
established in this review. Pi-Bolt may reuse Pi output where its own contract
matches; verify rather than assume.

- Repository: https://github.com/dyoshikawa/rulesync
- Support matrix: https://rulesync.dyoshikawa.com/reference/supported-tools
- Global mode: https://rulesync.dyoshikawa.com/guide/global-mode
- Separate inputs: https://rulesync.dyoshikawa.com/guide/separate-input-root
- Dry run/check: https://rulesync.dyoshikawa.com/guide/dry-run
- Formats and symlink behavior: https://rulesync.dyoshikawa.com/reference/file-formats

Documented mechanisms include explicit target/feature selection, separate
input roots, global generation, dry-run and a check mode that reports drift.
Unsupported global combinations may warn/skip. Native model/context/UI settings
are not established as a universal Rulesync settings schema.

Important root-level risks:

- Global generation writes under the resolved home directory; do not assume
  normal output-root options isolate it.
- Source discovery follows local symlinks, potentially copying content outside
  the input tree. Only use trusted source trees and reviewed links.
- A linked input tree may behave differently for generation versus fetching or
  installation. Do not assume a shared symlink is a safe fetch destination.
- Generation/deletion has specific symlink protections and exceptions. Verify
  the pinned version's behavior; do not run wildcard generation or pruning
  against live client directories on the first attempt.
- Multiple source roots offer layering, but file replacement/composition is
  not equivalent to an arbitrary deep merge of all native configuration.
- Rulesync and a separate skill installer must not own the same output paths.

Revised recommendation: qualify the native baseline first. If Rulesync later
solves an observed need, begin with rules only on fixtures. MCP needs a
separate ownership/preservation design; field support does not imply additive
preservation of existing servers. Keep hooks and permissions native initially.
Treat unsupported required settings as unmet even if generation exits 0.

## Other configuration/distribution candidates

Ruler centralizes instructions and MCP propagation and advertises multiple
targets. Its README describes a beta research preview. It remains an alternative
to compare, not an installed or proven inferior product.

- https://github.com/intellectronica/ruler

Vercel Skills manages portable skill installation across many clients, using
canonical shared copies and links for agent-specific discovery. Its installer
source and issue reports illustrate why nested directory symlinks, path
ownership, name collisions and install/update modes need checking.

- https://github.com/vercel-labs/skills
- https://github.com/vercel-labs/skills/blob/main/src/installer.ts
- https://github.com/vercel-labs/skills/blob/main/src/agents.ts
- https://github.com/vercel-labs/skills/issues/456

Chezmoi provides established templates, machine-specific differences and
password-manager integration. The user already has a working bare Git dotfiles
workflow; no migration to chezmoi is currently justified or approved. Never let
two managers compete for the same destination file. If templates resolve
secrets, their destination must remain outside this publishable tree and
tracked dotfiles.

- https://www.chezmoi.io/user-guide/manage-machine-to-machine-differences/
- https://www.chezmoi.io/user-guide/password-managers/
- https://www.chezmoi.io/user-guide/frequently-asked-questions/design/

XDG defines separate configuration, data, state, cache and runtime locations.
It supports keeping private/volatile service state separate from portable
configuration. Existing ~/.agents storage is a compatibility choice; this
survey does not require an XDG migration.

- https://specifications.freedesktop.org/basedir/latest/

## Pi and Pi-Bolt

Pi exposes native settings, resource paths, prompts, themes, extensions, an SDK
and RPC. Current settings describe compaction reserve/recent-token controls and
per-model overrides. Extensions can participate in compaction and context
handling. These mechanisms require version-aware qualification.

- https://pi.dev/
- https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/configuration.md
- https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/settings.md
- https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md
- https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md

Do not set PI_CODING_AGENT_DIR to ~/.agents: the agent directory also holds
auth.json and other runtime data. Shared source paths do not require moving the
entire native agent home.

Pi-Bolt documents reuse of ~/.pi/agent, shared packages and piBolt-specific
package additions/exclusions. It documents runtime/build differences for heavy
or FFI-using extensions. Do not adopt its performance claims as measured results
on this machine.

- https://github.com/opensec-git/Pi-Bolt
- https://github.com/opensec-git/Pi-Bolt#pi-and-pi-bolt-side-by-side

## Gents

Gents stores agents/configuration/sessions as documents in a local replicated
database. Source exposes desired-state validate/diff/apply and skill import,
including parsing SKILL.md and optional agents/openai.yaml metadata.

- https://github.com/gents-ai/gents
- https://github.com/gents-ai/gents/blob/main/crates/gents-cli/src/cli/args/config.rs
- https://github.com/gents-ai/gents/blob/main/crates/gents-cli/src/config_import.rs
- https://github.com/gents-ai/gents/blob/main/crates/gents-cli/src/commands/config/skill.rs
- https://github.com/gents-ai/gents/blob/main/crates/gents-documents/src/skills/import.rs
- https://github.com/gents-ai/gents/blob/main/core-packs/pack_builder/README.md

Use native import/apply rather than a filesystem mirror of its database. Check
agent Context skill_ids, source-directory access and companion assets/scripts.
Instruction import alone does not demonstrate equivalent permissions or
execution. Keep node bindings, credentials, live documents and replicated state
outside publishable source. No live Gents operation was performed.

## Compaction controls observed in documentation

- Codex: model_auto_compact_token_limit.
  https://developers.openai.com/codex/config-reference/
- Claude: autoCompactWindow and /autocompact, with model-specific settings and
  environment/launch overrides.
  https://code.claude.com/docs/en/settings-reference#autocompactwindow
  https://code.claude.com/docs/en/model-config
- Legacy Python Kimi CLI: compaction_trigger_ratio and reserved_context_size; the first satisfied
  condition triggers compaction.
  https://github.com/MoonshotAI/kimi-cli/blob/main/docs/en/configuration/config-files.md
- Newer Kimi Code: reserved_context_size; qualify its native reserve semantics
  separately from the installed legacy implementation.
  https://moonshotai.github.io/kimi-code/en/configuration/config-files
- Pi: compaction.reserveTokens, compaction.keepRecentTokens and documented
  per-model controls in its settings reference above.

Installed Kimi source was inspected read-only and contained the ratio/reserve
fields. No configured values were read or changed. No common 300k trigger,
automatic pre-compaction checkpoint or post-compaction rehydration was tested.

## MCP: separate transport from the job being done

MCP standardizes client/server interaction. It does not make configuration
formats identical, turn every server into a message bus, or guarantee clients
will automatically retrieve memory, subscribe to changes or compact context.
A2A addresses a different agent-to-agent delegation/interoperability layer;
it is not required merely to share a local knowledge store.

- https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
- https://modelcontextprotocol.io/specification/latest/basic/security_best_practices
- https://a2a-protocol.org/dev/specification/agent-card/

Current MCP transport documentation describes differences between protocol
eras, including 2026 changes to sessions/notifications. Do not assume one
session model or persistent GET stream works across all installed clients.

For an HTTP service, validate the actual authentication, origin/host handling,
client isolation and protocol versions. Loopback binding alone is not a complete
security boundary. Reject token passthrough; downstream service credentials
and client authorization have separate audiences and responsibilities.
Do not forward ambient credentials or give shared clients a union of all tools.
Tool descriptions/annotations and natural-language instructions are not
authorization enforcement.

## Shared knowledge: Basic Memory is the leading candidate

Basic Memory describes a file-first Markdown knowledge store with a secondary
index, MCP read/write/search tools, optional cloud operation and project-scoped
local access. This fits portable searchable knowledge better than storing
private session transcripts in dotfiles.

- https://github.com/basicmachines-co/basic-memory
- https://docs.basicmemory.com/reference/technical-information
- https://docs.basicmemory.com/local/mcp-tools-local
- https://docs.basicmemory.com/local/user-guide

It is optional and untested here. Evaluate project boundaries, concurrent writes,
crash recovery, provenance, backup/restore, dependency maturity and resource
cost. Do not promise lossless memory or automatic cross-client context loading.
The repository reports AGPL licensing; review the selected release's terms if
redistributing or exposing a modified service. Knowledge must not silently
become executable policy or replace original source/test evidence.

## Messaging: do not default to Agent Mail

The original Python Agent Mail README says it is superseded and no longer
maintained. The Rust replacement advertises identities, threaded inboxes,
acknowledgments, advisory reservations, SQLite state and Git-backed archives.
Its documentation explicitly chooses no broadcast-to-all mode, unlike the
user's existing broadcast-oriented board workflow.

- https://github.com/Dicklesworthstone/mcp_agent_mail
- https://github.com/Dicklesworthstone/mcp_agent_mail_rust
- https://github.com/Dicklesworthstone/mcp_agent_mail_rust/blob/main/LICENSE

The Rust license currently includes an OpenAI/Anthropic restriction, so it is
not a plain MIT default. This survey does not settle legal applicability.
Do not install, integrate or redistribute it on an assumption of unrestricted
cross-provider use. Prefer retaining the existing board unless a concrete
replacement need justifies further review.

Its documented storage model also illustrates a general lifecycle issue:
multiple clients should use the supported shared server arrangement, not
independently launch conflicting writers for one mailbox. Advisory reservations
are not hard filesystem locks or proof of isolation.

## Gateways and transport bridges

ToolHive offers MCP server/container management, secret integration and
configurable access controls/observability. It is a candidate if a stronger
runtime boundary is needed, not a required layer for shared instructions.

- https://github.com/stacklok/toolhive
- https://github.com/stacklok/toolhive/blob/main/docs/arch/00-overview.md

FastMCP provides proxy/composition and authorization mechanisms; it is a
framework, so a custom deployment may bring maintenance we are trying to avoid.
Some specific documentation pages could not be fetched by the browser tool;
the documentation index and primary project descriptions were available.

- https://gofastmcp.com/llms.txt
- https://gofastmcp.com/docs/servers/providers/proxy
- https://gofastmcp.com/docs/servers/authorization

mcp-proxy bridges stdio and HTTP transports. A bridge is not automatically a
multi-user policy gateway, shared memory store or durable event bus.

- https://github.com/sparfenyuk/mcp-proxy

Prefer direct connections initially. No gateway performance, RAM use, service
reliability or client compatibility was measured by this work.

## Original questions for the independent review

The completed review and primary assessment above address these questions;
remaining installed-client qualification is explicitly recorded there.

1. Does Rulesync materially reduce maintenance for the actual installed tools,
   or are direct native instruction imports plus shared skills simpler?
2. What is the smallest safe feature set to generate? Which fields must remain
   native, and how is ownership enforced without a bespoke framework?
3. Can our source layout avoid self-generation, duplicate skill discovery,
   source/output aliasing and overly broad ancestor instructions?
4. What are the exact preservation/pruning/merge behaviors of the pinned release,
   including interruption and concurrent manual changes?
5. How should the bare home-worktree workflow distinguish source files,
   generated secret-free destinations and private destinations?
6. Which MCP definitions and secret references round-trip correctly per client?
7. Is a shared memory service justified now? If so, how does it compare with
   ordinary maintained checkpoints and repository search?
8. Which clients actually support the required transports, notifications,
   credentials and identity boundaries?
9. What minimal meaningful qualification catches data loss and permission
   broadening without turning this task into a prolonged audit project?
10. What should we explicitly decline to centralize?
