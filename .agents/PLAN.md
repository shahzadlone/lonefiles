> Rollout note (2026-11-18): this is the retained planning/research record.
> Current implementation is documented under docs/ and harnesses/; STATE.md
> is authoritative for outstanding work. This record will be consolidated
> after final independent review.

# Shared agent configuration plan

Status: independent Opus 5.5 review completed on 2026-11-18. This is the revised
recommendation following primary-agent assessment, with pilot and migration
still pending. The user approved the original direction; reviewer suggestions
are not additional user authorization.

## Outcome

Maintain portable personal instructions, skills and suitable non-secret
settings once. Preserve explicit native differences, keep the existing bare
home-worktree dotfiles workflow and make future integrations independent.

Claude Code, Codex, Kimi, Pi, Pi-Bolt and Gents are an initial set, not a closed
list. Add tools when actually used. Common content must remain usable without
requiring every tool to support a particular generator or runtime.

## Scope of work

The initial implementation covers inventory/preservation, a concise shared
instruction core, portable skill ownership/discovery, explicit native
variations, direct-path delivery where generation is useful, and recovery on
another machine through the existing bare dotfiles workflow. Qualify Claude
Code, Codex and current Kimi Code first; qualify Pi, Pi-Bolt and Gents when
actually used. Any future tool follows the same admission process.

Kimi modernization is separately authorized and completed: the default command
is Kimi Code 2.6.3, with the old implementation retained as kimi-legacy. Its
native config/UI validation passed. Private migration/authentication state and
rollback data are not shared configuration sources.

Later work includes per-model compaction/checkpoint recovery and reusable
non-secret MCP definitions where native delivery preserves existing state.
Memory services, gateways, new messaging infrastructure and automatic
cross-harness delegation require a demonstrated need. This plan does not
propose a universal runtime, permission model, secrets repository or custom
settings adapter platform.

## Revised architecture

Prefer native discovery, native imports and individual file/skill links.
Qualify these against installed versions before adoption. Evaluate Rulesync
only when an observed composition or distribution need makes it simpler.
No universal settings schema, custom adapter platform or automatic deep merge
is proposed. Keep model settings, compaction controls, permissions, hooks and
extensions native. Keep MCP configuration native initially.

The independent review and accepted/qualified findings are in RESEARCH.md.

The user selected direct output at native paths as the preferred wiring for
any generator we later qualify. Native-first evaluation still applies; this
does not mean Rulesync has been installed or adopted.

## Source layout and instruction scope

```text
~/.agents/
├── AGENTS.md                 # Current scoped maintenance rules; see below
├── README.md                 # Entry point and maintenance/handover links
├── STATE.md CONTEXT.md PLAN.md RESEARCH.md PROMPT.md
├── skills/<name>/            # Canonical portable skill sources and resources
├── harnesses/                # Proposed notes, only for adopted integrations
│   ├── claude.md
│   ├── codex.md
│   ├── kimi-code.md
│   ├── pi.md
│   ├── pi-bolt.md
│   └── gents.md
├── rulesync.jsonc            # Optional, only after a useful qualified pilot
└── .rulesync/rules/          # Optional selected generator sources; no duplicate authority
```

The existing handover documents/skills and the Kimi Code integration note are
established. Other integration notes and shared native instruction stubs/links
have not been created. Add a tool-specific directory
only when real non-secret templates/extensions need it; a note alone suffices
for simple instruction/skill wiring. Do not pre-create empty integrations.

The review proposes eventually making AGENTS.md a concise common instruction
entry, with maintenance procedures explicitly scoped to ~/.agents or linked
from README.md. The present file has not been promoted into every client's
global instruction location. Preserve its mandatory secret and Rust rules
when consolidating content; do not link the maintenance file globally and
assume that this alone supplies the user's complete personal guidance.

Kimi Code 2.6.3 already reads ~/.agents/AGENTS.md globally, so directory wording
must have explicit scope even without a link. The user explicitly authorized upgrading the previously installed Python
Kimi CLI 1.49.0. Kimi Code 2.6.3 is now installed and its native migration has
completed; the legacy setup is retained privately for rollback. Use modern
.kimi-code paths for the integration, not the archived Python client's recipe.

Keep credentials, private settings, backups, transcripts, databases, logs,
sessions, caches and runtime state outside this publishable tree. An ignored
file or symlink does not create a private exception. Keep project guidance and
checkpoints in the repositories that own them.

## Ownership and native destinations

| Surface | Maintained authority / writer | Delivery and publication |
| --- | --- | --- |
| Common personal guidance | One portable maintained source; initially consolidate the AGENTS.md entry | Native discovery/import/link, or a qualified renderer; no second independently edited copy |
| Tool-only guidance | The tool's maintained native stub or scoped generator source | Normal native instruction path; publish only reviewed non-secret text |
| Portable skills | Existing ~/.agents/skills, one manager per path | Direct discovery or individual links; preserve companion resources and existing managers |
| Generated instructions | Selected generator owns each declared output | Regular files at native paths by default; commit reviewed artifacts with their sources/version record |
| Native settings/hooks/extensions | Native client or explicitly maintained native source | Classify per file/field; non-secret templates may be shared, mixed/private live files stay private |
| Credentials, sessions, trust/state, databases | Native client/private store | Never under ~/.agents or tracked dotfiles; no whole-directory links |
| Project architecture/checkpoints | The owning project repository | Stay with that project; no global transcript or project-state dump |

There is one maintained authority for each common rule. If Rulesync is selected,
its input/output ownership must be resolved before adoption: reuse supported
sources or make an explicit ownership transition. Do not manually synchronize
a common AGENTS.md and a separate duplicate Rulesync rule collection. The
optional generator directories above are conditional, not installed scaffolding.

| Tool | Native instruction entry | Native settings/runtime boundary |
| --- | --- | --- |
| Claude Code | ~/.claude/CLAUDE.md, with documented user rules/imports where appropriate | ~/.claude/settings.json and ~/.claude.json need separate ownership/classification; credentials and sessions remain native |
| Codex | ~/.codex/AGENTS.md; account for AGENTS.override.md precedence | ~/.codex/config.toml stays native; auth/session state is not a shared artifact |
| Kimi Code 2.6.3 | ~/.agents/AGENTS.md shared entry; ~/.kimi-code/AGENTS.md optional tool-only entry | ~/.kimi-code/config.toml, tui.toml and mcp.json; credentials, sessions and logs private |
| Pi | ~/.pi/agent/AGENTS.md, qualified on the installed version | settings.json/extensions stay native; auth.json and runtime state private |
| Pi-Bolt | Documented Pi-compatible profile paths only after qualification | Preserve Bolt-specific package/extension differences; do not assume complete equivalence |
| Gents | Supported native import/apply, not a symlinked database | Resolve actual database/version/node ownership when adopted; keep runtime/private state outside shared sources |

Native instruction paths and JSON/TOML runtime settings are different surfaces.
Rulesync does not become a universal settings translator merely by writing a
file a client reads. Native overrides must preserve the actual client schema,
precedence, explicit disables and organizational controls.

## Checkpoint 1: inventory and preservation

1. Identify exact products/versions, native instruction and skill discovery,
   existing overrides and destination ownership. Start with metadata; do not
   dump credential-bearing files into model context or logs.
2. Check intended paths in the bare dotfiles repository with home explicitly
   supplied as its working tree. Preserve pre-existing staged changes and
   existing client state. Do not infer a remote or change Git configuration.
3. Preserve only affected originals, links and ownership information privately,
   outside this source and tracked dotfiles. Do not copy whole client homes.
4. Select a small portable instruction core and one representative existing
   skill whose companion resources can be exercised. Review duplicate names
   before choosing any link, merge or retirement.

Reviewed non-secret native settings/templates remain in scope. A native file
is not automatically secret, and a native format is not automatically safe to
publish. Mixed files need a supported template/import mechanism and a private
destination. Do not blindly exclude or overwrite existing dotfiles.

## Checkpoint 2: native baseline pilot

Start with Claude Code and Codex, after checking their existing instruction
files. Use isolated fixtures first, then any explicitly scoped client checks.
A real-home integration must not be mistaken for a disposable fixture.

Candidate mechanisms to qualify:

| Tool | Instruction delivery | Skills / native differences |
| --- | --- | --- |
| Claude Code | User-level CLAUDE.md imports the common entry; tool-only text stays in the native stub | Supported per-skill links; preserve existing skills/plugins |
| Codex | Individual global instruction file or link, qualified on installed 0.169.0 | Shared skill discovery; tool-only settings stay native |
| Kimi Code 2.6.3 | Already discovers ~/.agents/AGENTS.md; qualify the installed client's order/scope and optional native tool-only file | Use current .kimi-code paths; legacy client/data are retained only for rollback |
| Pi / Pi-Bolt | Qualify native global file/link and documented shared profile behavior | Preserve Pi/Bolt-specific resource and extension settings |
| Gents | Qualify native import/apply only when actually used | Database ownership, version compatibility and companion paths need checks |

Keep the pilot small, with these essential receipts:

- Native diagnostics and source/output inspection show intended scope and
  loading. Use a temporary marker for a behavioral smoke check; a model
  repeating it once does not prove it was loaded exactly once.
- A tool-only variation stays isolated. Verify actual precedence and explicit
  disables; appending text is not a universal override or permission control.
- The selected skill is discoverable without an unintended duplicate, and a
  companion resource is accessible.
- Unrelated instructions, settings and skills survive. Reapplying has no
  unexpected changes; missing/broken inputs and known manual drift are visible.
- Rollback restores the previous usable state. Removal affects only owned
  links/stubs and preserves intervening edits and shared content.
- No credential/private values reach source, generated publishable files,
  diagnostics or output. Record exact versions, commands, outcomes and gaps.

Do not start an unattended generator or watcher. If concurrent-writer safety
is not demonstrated, require an exclusive application window and keep those
mixed/native destinations out of automated writing. Retain the original
preservation and rollback requirements rather than replacing them with marker
checks alone.

## Checkpoint 3: incremental adoption and future tools

Add one integration at a time using a short harnesses/<tool>.md note:

1. Exact product/version, tested date and supported shared surfaces.
2. Applicable common rules and optional groups; method of loading them.
3. Native tool-specific additions, exclusions, actual precedence and explicit
   disables. Do not promise that a tool file wins just because it is branded.
4. Source/destination ownership, permitted writer, publication classification
   and paths that must remain untouched.
5. Gaps that remain native, unsupported or deferred, with no silent setting loss
   or broadened permissions.
6. Small qualification checks, change/update conditions and rollback/removal.

Prefer, in order, native common discovery, documented imports, supported
individual links and then narrowly scoped existing generation if needed.
When composition cannot preserve the intended shared rules and tool-only
variations, document the gap instead of pretending that textual order solves
it. New integrations must not reorganize or rewrite unrelated integrations.
This is a documentation convention, not an executable adapter API.

On removal, verify that each destination is still the owned link/stub, restore
any privately preserved original and retain edited/unowned files. Preserve
shared skills, credentials, sessions and installed tools. Review dotfiles
changes separately; no broad directory deletion or staging.

## When to reconsider Rulesync

Reconsider if native methods cannot handle needed common/tool-specific
composition, several tools need repeated project-level distribution, or another
observed delivery problem justifies the dependency. Compare it with the native
baseline rather than assuming more target support means less maintenance.

Pin a reviewed release. Begin on contained fixtures with explicit targets and
rules only; exclude skills, MCP, hooks and permissions. Do not use wildcard
features, global pruning or a watcher. Prove resolved input/output paths,
source/output separation, drift behavior and preservation before real-home use.
Global mode is not isolated by ordinary output-root options.

Rulesync 43.9.1's MCP writers can own whole server maps; its Codex tests
explicitly replace undeclared servers while preserving other settings. This
fails an additive-preservation assumption. Do not point generation at mixed
live client state, especially ~/.claude.json. Future MCP generation requires
an explicit ownership/preservation design and a separate successful pilot.

Skills stay canonical under ~/.agents/skills, with one manager per path.
Preserve plugin/built-in/user-managed entries and licenses/resources; directory
existence alone is not evidence of an unwanted duplicate. An optional installer
must not replace an existing canonical path without reviewed ownership.

## Completion and recovery criteria

A completed initial rollout has one understood authority per shared source and
native output, intended instructions/skills loaded in each adopted client,
working companion resources, isolated native overrides, reviewed tracked paths,
and a usable rollback. Record actual versions and checks in the integration
notes; do not label documented capabilities as tested behavior.

For a new machine, restore only reviewed sources, native non-secret artifacts
and any declared individual links after checking existing paths. Install the
recorded client versions, provision credentials privately, start/reload the
clients and repeat loading/resource checks. Checked-in generated instructions
avoid requiring a generator merely to start; a pinned generator is required
to regenerate them. Requalify affected integrations after relevant upgrades.

Permission/hook equivalence, compaction recovery and required MCP behavior
need their own checks before those surfaces enter the shared rollout. Initial
instruction/skill success does not establish those later capabilities.

## Default paths and Git ownership

If Rulesync is adopted for selected instruction files, keep its maintained
sources/configuration under ~/.agents and let global generation write the
actual native instruction paths. Those exact non-secret artifacts can be
tracked directly by ~/.lonefiles with home explicitly supplied as its working
tree. No extra default-path-to-generated-tree symlink layer is needed.

For example, a qualified Rulesync instruction target can produce the regular
native file ~/.claude/CLAUDE.md or ~/.codex/AGENTS.md. These are proposed
destinations, not integration files created by this work. Preserve existing
guidance and check higher-priority overrides before assuming an output loads.

Do not render the same common core twice into a client that already discovers
it. Kimi Code can read ~/.agents/AGENTS.md directly, so its branded AGENTS.md
should contain only tool-specific guidance. If a selected generator cannot
separate those surfaces, keep that client's instructions native rather than
generating a duplicate common core. Clients without direct common discovery
need an appropriate native entry containing/importing that core.

- Track maintained shared/tool-scoped sources, a pinned generator/version
  record, and reviewed non-secret generated artifacts at their native paths.
  Stage explicit files, not client directories. Align intentional ignore rules
  with this policy instead of blindly force-adding ignored outputs.
- Edit the maintained sources; treat generated artifacts as generator-owned.
  Put generated tool-only variations in the appropriate source. Independently
  managed native settings remain native and must not become a second writer
  of the same output. Re-render/check selected outputs after source changes.
- Checked-in instruction artifacts allow a new machine to restore those
  reviewed files without generating them first. Restore only selected paths
  after preserving any existing client state; a broad home checkout is not an
  installation method. The pinned generator remains necessary for regeneration.
- Keep credentials, runtime state and mixed/private tool-written settings
  outside publishable sources/artifacts. This policy does not make every JSON
  or TOML settings file suitable for generation or version control.
- Reserve a separate generated tree plus individual relative symlinks for a
  demonstrated need. Git records each link separately from the target bytes;
  restoring only the links needs target regeneration. Writer/rename behavior,
  containment, relative imports and client loading need qualification first.

The focused Opus follow-up is validating this wiring choice and its exceptions.
No shared-instruction generator outputs, integration links or dotfiles index
have been changed. The separately authorized Kimi upgrade changed its native
profile and launcher as recorded above.

## Deferred work

- Compaction: evaluate the desired ceiling near 300k used tokens per model,
  using actual context limits and tool/output headroom. Native controls may be
  window sizes, used-token limits or free-token reserves. Translate their
  meanings, preserve checkpoints and test recovery; neither 80% nor 300k is a
  measured optimum. This review changed no compaction settings.
- MCP: use native connections with credentials resolved privately. Share only
  genuinely reusable non-secret definitions through supported mechanisms after
  qualification. Keep distribution, runtime authorization, knowledge, messaging
  and delegation separate; validate each client's actual transport support.
- Knowledge: keep repository checkpoints and search first. Evaluate Basic
  Memory only after repeated cross-tool retrieval gaps justify it, using a
  separate private store and explicit concurrent-write/process ownership.
- Messaging: retain the existing board. Agent Mail is not a default replacement;
  license applicability and fit require separate review.
- Gateways: defer until a demonstrated lifecycle, isolation or authorization
  need justifies them. Direct connections do not imply a universal preference
  for one MCP transport.
- Gents: qualify the version actually selected if adopted. Do not mirror or
  casually migrate its database or assume companion assets were copied.

## Publication

Review only intended source and native non-secret paths for secrets and
unintended generated content. Stage explicit paths in ~/.lonefiles, preserve
unrelated staged changes and inspect the staged diff. Use small cohesive
Conventional Commits if publication is later requested/authorized; do not
force-push or change history by inference. This review staged or published
nothing and installed no configuration integration.
