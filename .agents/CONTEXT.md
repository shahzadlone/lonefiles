> Rollout note (2026-11-18): this is the retained planning/research record.
> Current implementation is documented under docs/ and harnesses/; STATE.md
> is authoritative for outstanding work. This record will be consolidated
> after final independent review.

# Context and decisions

Prepared on 2026-11-18 UTC for a new session in `~/.agents`.

## What the user wants

The user uses multiple AI coding tools and wants common personal instructions,
skills, MCP definitions and other suitable settings maintained once, with
explicit overrides for individual tools. Configurations should be suitable for
the existing home-directory bare Git dotfiles workflow. Secrets and private
configuration must never enter this publishable source directory.

Initial named tools were Claude, Codex and Kimi. The user expanded the scope to:

- Pi: https://pi.dev/
- Pi-Bolt: https://github.com/opensec-git/Pi-Bolt
- Gents: https://github.com/gents-ai/gents
- Other future harnesses and extensions without reorganizing the whole setup.

In the continuation session, the user explicitly reaffirmed that the named
tools are an initial set, not a closed list. Adding a future tool must allow
reuse of applicable common rules and explicit native overrides without
reorganizing existing integrations or building a universal settings framework.

The user initially asked about a universal automatic context-compaction policy
around 300,000 tokens. The working interpretation is a trigger near that active
context size, not a 300,000-token summary. Confirm if necessary; do not enlarge
reported model capacity to make the target fit.

## Accepted direction

The user liked a canonical `~/.agents/` source directory, common content and
tool-specific overrides, and asked for strict rules against storing keys,
passwords or private configuration there. Those rules were added to the
existing AGENTS.md while preserving its existing Rust cleanup instructions.

The user then requested deeper research to avoid architectural mistakes and
asked specifically whether existing software could replace a framework we
would otherwise have to build and maintain.

The revised recommendation was:

1. Keep the existing bare dotfiles repository.
2. Evaluate Rulesync for existing shared-instruction and supported MCP
   configuration generation/import.
3. Keep portable skills in the existing canonical library, with one writer per
   path; do not have Rulesync and a skill installer both manage the same files.
4. Keep actual harness differences in native formats.
5. Consider Basic Memory MCP later for searchable, recoverable knowledge.
6. Keep the existing human-visible collaboration board for broadcasts; memory
   and configuration distribution are different functions.
7. Do not add a gateway or build a custom adapter platform without a demonstrated
   need.

The user approved the resulting ten-step plan and requested an independent
Opus 5.5 research review before proceeding further.

The continuation request specifies Opus 5.5 at `xhigh` effort, with independent
deep research into improvements to the architecture and methodology. If usage
limits are reached, the user authorizes waiting for the reset and continuing
with the same requested model rather than substituting another one.

## Independent review and revised recommendation

The requested independent `claude-opus-5-5` review completed on 2026-11-18
after the usage reset. The primary agent verified `xhigh` with the installed
Claude Code effort-status command and used matching environment and CLI
controls for the reviewer. The review performed its own web research using
only the curated documents and public sources. See RESEARCH.md for findings,
primary-agent qualifications and evidence limits.

The revised recommendation is native-first: qualify direct discovery, native
imports and individual file/skill links before adding Rulesync. Keep Rulesync
as an optional delivery tool if an observed composition or distribution need
outweighs its maintenance cost. Keep MCP configuration native initially.

The primary agent accepts a small integration note per actually adopted tool
and a shorter staged pilot. It retains preservation, rollback and credential
checks, avoids blanket bans on future tools, and does not infer that current
skill directories should be deleted or that all native settings are private.
Reviewed non-secret native settings/templates remain within the original scope.

Local checks identified the installed Kimi as Python `kimi-cli` 1.49.0, distinct
from the newer Kimi Code targeted by current Rulesync. The review is not
authorization to upgrade it or migrate its sessions. Newer Kimi Code also
loads `~/.agents/AGENTS.md` globally; instruction scope must therefore be
designed explicitly rather than inferred from our intended use of that file.

These are changes to the recommendation, not a completed configuration
migration or a claim that the user has approved every reviewer suggestion.

## Latest scope and Kimi decision

The user requested the entire plan, scope and final structure, and explicitly
authorized updating Kimi to the latest supported implementation and using its
current methods/filenames. This supersedes the earlier restriction against
upgrading merely to fit a recipe; it does not authorize unrelated migrations.

Kimi Code 2.6.3 was the latest release verified against official GitHub/npm
metadata and was installed using the reviewed official native installer with
checksum verification. The default command now selects it; kimi-legacy retains
the old implementation for rollback. Official data migration completed, with
original legacy files verified unchanged. Private backups, reports and migrated
state remain outside this directory and tracked dotfiles. Compatible telemetry
and thinking preferences omitted by the migrator were explicitly preserved.
Three legacy-only options have no verified translation and remain in the old
setup. Reauthentication requires the user's normal login flow.

The plan must show both physical paths and ownership: common sources, native
instruction delivery, tool-only settings, canonical skills, private runtime
state, version-control policy, phased work, checks, rollback and adding/removing
future tools. Direct native output remains the user's selected default for a
qualified generator. Rulesync adoption still depends on a useful narrow pilot.

## Important corrections to the earlier proposal

The user additionally asked how each client's real default paths would reach
Rulesync-generated/mapped files, whether both per-file symlinks and their
generated targets should be committed, and whether a simpler wiring and
version-control plan exists. They explicitly requested a focused Opus 5.5
research follow-up. This is a request to evaluate the delivery/publication
design, not evidence that Rulesync has been adopted or live links authorized.

The user subsequently agreed that direct output to native paths is the
simplest wiring for the existing bare dotfiles repository. This is the
preferred delivery choice if Rulesync or another generator is qualified:
maintain sources under ~/.agents, write selected non-secret outputs at native
paths and track those exact artifacts explicitly. A central generated tree
with default-path symlinks remains an exception requiring a concrete need.
This choice does not authorize moving private settings or client homes here.

- The first sketch invented `defaults.yaml`, `overrides.yaml`, inheritance and
  an `agent-config` adapter CLI. These were proposals, not installed software or
  a universal standard. They are superseded as the default approach.
- The later sketch used a generic `config.yaml` and harness adapters. That
  schema was also hypothetical. Prefer existing Rulesync inputs plus native
  settings; do not implement the hypothetical schema just because it appears in
  the discussion.
- Earlier `agent-config validate/explain/plan/apply/check` commands were examples
  of desired capabilities, not commands currently available on this machine.
- Centralizing file storage does not unify native precedence, permissions,
  extension APIs, model controls or runtime behavior.
- Global discovery is client-specific. Newer Kimi Code reads this AGENTS.md
  globally; other clients require their own documented locations/imports/links.
  Do not assume either universal discovery or universal non-discovery.
- Do not equate a model provider with a harness. Pi running an Anthropic model
  uses Pi's configuration and extension mechanisms.

## Compaction ideas to retain for evaluation

The proposed policy was to use 300,000 tokens as a ceiling, further limited by
the actual model window, output/tool headroom and a tentative 80% utilization
threshold. That percentage is a starting heuristic, not a measured optimum.
Token accounting should include the whole active request using client/provider
accounting, not only visible conversation text.

Preserve three separate layers: durable project knowledge, a concise active
checkpoint and retrievable historical evidence. A suggested essential recovery
context budget was 5,000–15,000 tokens, not a hard bound or measured optimum.
Checkpoint content should include user constraints, current objective,
revision/files, completed/in-progress/unverified work, exact test outcomes,
failed approaches, ownership, next action and evidence locations.

Native compaction should follow checkpoint preservation and be followed by
reloading/reconciling the checkpoint. Do not promote tool output or another
agent's messages into user authorization during summarization.

MCP can expose stored memory but does not itself guarantee native compaction,
automatic retrieval, notifications or continuation. Hooks, client events or a
supported supervisor may still be necessary. AGENTS.md guidance is not a
mechanical trigger.

## Scope of this handover

This work began in a temporary side conversation while a separate language
project was active. No parent-thread implementation, project plan, credentials
or collaboration identifiers belong here. Do not resume or modify that project
as part of this task.

The side conversation prohibited consulting or spawning other agents, so no
Opus review happened. A new session should follow its own active capabilities
and instructions; the former side-chat restriction is historical context, not
a permanent restriction on the new session.
