# Research and design decisions

The first independent architecture review completed on 2026-11-18 using
claude-opus-5-5 at xhigh, confirmed through native effort status and response
metadata. It completed 94 web research calls and recommended a smaller native
baseline, explicit per-tool differences and preservation before generation.
The implementation review is complete with five medium findings addressed;
its closing check also passed with no blocking/high/medium issues. Raw review transcripts and
runtime diagnostics are private and are not publication artifacts.

## Direct native outputs

The user selected direct output to native default paths for the bare dotfiles
repository. Rulesync 43.9.1 reads the selected source tree and, in global mode,
writes under the real home; ordinary outputRoots is replaced. The local
agentsmd target and global Claude/Codex targets are separate explicit scopes.
Root fragments compose common guidance and genuine native additions. Source
and reviewed output are both committed, with the source owning edits.
[Global-mode documentation](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/docs/guide/global-mode.md).

A separate generated tree plus default-path symlinks adds another ownership
boundary without helping this home-worktree setup. Git stores a link's target
text, not its target file. Some writers follow links and others replace them
on atomic rename. Rulesync may write through global output links that stay
inside home, so its safety checks do not prevent source/output aliasing.
The wrapper therefore refuses instruction output symlinks.
[Symlink handling](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/docs/reference/file-formats.md).

Pinned Rulesync writes files directly rather than transactionally publishing a
complete generation. Keep an exclusive maintenance window and private rollback
copies. Missing required sources, unexpected operations and manual output drift
must be visible. Disposable fixture checks passed for these conditions.
[Writer implementation](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/src/utils/file.ts).

## Narrow generator scope

Rulesync owns instructions only. Global skill generation can target the same
canonical .agents/skills tree; pruning can remove skills it did not install.
MCP adapters can replace whole server maps even while preserving unrelated
scalar settings. Inputs with multiple roots have feature-specific replacement
semantics, not a universal deep merge. These behaviors make broad generation
unsuitable for this mixed existing profile.
[Global skill deletion](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/docs/guide/global-mode.md),
[input overlays](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/docs/guide/separate-input-root.md),
[Codex MCP adapter](https://github.com/dyoshikawa/rulesync/blob/v43.9.1/src/features/mcp/codexcli-mcp.ts).

Common instructions and task workflows are portable. Native permissions,
hooks, invocation policies and tool availability remain explicit. A common
schema would require maintained adapters and would not make clients interpret
settings equivalently. Native discovery and individual Claude skill links
already satisfy skill delivery; no additional skill compiler was needed.

## Current native differences

Codex has global override-file precedence and direct shared-skill discovery.
Its compaction trigger counts used tokens. Claude supports native instruction
files/imports and individual skill links; its compaction window includes a
native buffer and can be overridden per model or invocation.
[Codex configuration](https://learn.chatgpt.com/docs/config-file/config-reference),
[Claude settings](https://code.claude.com/docs/en/settings-reference).

Kimi Code 2.6.3 is the current successor, with .kimi-code native paths and
shared .agents discovery. The official migration keeps legacy state available,
while OAuth requires normal login. Three legacy settings lacked a verified
translation and were retained in the old profile, not guessed into the new
schema. See the harness note for exact migration limits.
[Kimi migration](https://moonshotai.github.io/kimi-code/en/guides/migration.html),
[pinned skill roots](https://github.com/MoonshotAI/kimi-code/blob/%40moonshot-ai/kimi-code%402.6.3/packages/agent-core-v2/src/features/skill/catalog/skillRoots.ts).

Gents imports Skill documents and retains source-directory references.
AgentContext.skill_ids is a separate binding, and import upserts IDs derived
from source directory names. Check collisions and context/tool-root access
before adopting an existing runtime; a directory link cannot configure its
database. The isolated installed-version fixture passed import, reimport,
context attachment and canonical resource-path checks.
[Pinned import implementation](https://github.com/gents-ai/gents/blob/v0.18.5/crates/gents-cli/src/commands/config/skill.rs).

At the original rollout Pi and Pi-Bolt were future integrations. The subsequent
[Pi family qualification](pi-clients.md) covers both and OMP. Memory services, gateways,
shared session databases and automated cross-harness delegation remain
unadopted; no evidence from this rollout establishes a need to add them.


The external skills CLI can overwrite same-name installations and uses its
live global lock to select updates. The imported lock is now archival
provenance outside that live path. Search/fetch uses disposable project scope;
curated updates are reviewed patches. See the
[primary CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md).
