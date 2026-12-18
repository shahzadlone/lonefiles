# Configuration methodology

Maintain one public authority for each instruction or skill. Compile only
instructions that need composition; let clients discover shared skills
directly where supported. Keep native settings, permissions, hooks, MCP and
authentication under their own clients. Similar field names do not establish
equivalent behavior.

## Decide where a change belongs

| If a future agent needs to... | Put the change here | Example |
| --- | --- | --- |
| Follow a standing instruction across projects and harnesses | `~/.agents/.rulesync/rules/00-common.md`; regenerate and check the native outputs | A convention for handling private data |
| Complete a repeatable task on demand | `~/.agents/skills/<name>/SKILL.md` and its companion files | A review workflow with a helper and references |
| Follow one client's special instruction or enable a native setting | An explicitly targeted rule or `harnesses/<tool>/` | Claude-specific tool permissions or OMP's model retry behavior |
| Add a tool, slash command, hook or UI feature | A host extension with shared implementation and a small entrypoint for each incompatible API | The same command registered in Pi, Pi-Bolt and OMP |
| Resolve a credential or private endpoint | The private store or route; put its reference and required formatting in the consumer adapter | One bare Discord token formatted for the server that needs the Bot prefix |

Apply these choices to each new harness. RuleSync generates instructions for
its qualified targets. A client that reads the shared output natively or
imports skills through a runtime database can reuse the same sources. Record
how that client receives instructions and skills and what it can enforce. Only
add an override when a specific native behavior calls for it.

A standing rule should be short enough to load on every task. Put detailed
procedures in a skill or this runbook, and link to them from the rule.
Keep project-specific agreements in the project's own instruction files.
If an OMP customization should survive a switch to Pi, put its portable
instruction or workflow in the common layer first. For executable behavior,
test one host-neutral entrypoint wherever possible, then adapt the differences.
[Pi family portability and verification](pi-clients.md)

## Ownership and delivery

- `.rulesync/rules/00-common.md` owns personal common instructions, including
  the existing secret-handling and Rust cleanup policies.
- Other rule files select explicit targets and own only real native additions.
- Rulesync 43.9.1 composes regular files at `.agents/AGENTS.md`,
  `.claude/CLAUDE.md` and `.codex/AGENTS.md`. Edit sources, regenerate, and
  review the source and rendered diff together. No intermediate output tree
  or instruction symlink layer is needed with a bare home-worktree repository.
- `.agents/skills/<name>/SKILL.md` owns each public personal skill. Keep useful
  scripts, references, assets and licensing beside it. Use relative resource
  paths and capability descriptions; a slash command is a convenience.
- Keep private skill data and evidence outside this tree. Vendor, synced, plugin
  and built-in skills retain their native managers and are not republished.

Rulesync is limited to explicit rule targets, with `delete: false`. Do not run
skill generation, pruning, watchers, wildcard targets, MCP or settings generation
against this home. Global generation ignores ordinary output roots. Treat
source symlinks as trusted inputs and refuse output symlinks before applying.
Rulesync writes are not transactional; apply during an exclusive maintenance
window, retain affected originals privately, and check both scopes afterward.

## Changing the configuration

1. Read README, STATE and applicable instructions. Inventory actual versions,
   effective paths, ownership, competing overrides and existing staged work.
2. Back up affected files and link metadata outside publishable dotfiles.
   Never copy whole authenticated client homes into this directory.
3. Exercise source composition in a disposable project fixture. Inspect the
   global dry-run operation list before touching native paths.
4. Apply explicit owned files, preserving native user settings and private
   state. Check idempotence, drift detection and companion-resource access.
5. Run native loading diagnostics and bounded fresh-session behavior checks.
   Record the exact version, result and evidence limit in the harness note.
   Check successful tool results and actual resource reads; a successful process
   exit or model response alone does not establish that the requested check passed.
6. Review intended staged blobs for credentials, private data, accidental
   caches, unresolved links and unwanted outputs. Commit explicit paths only.
7. Obtain the requested independent review, resolve findings and update the
   durable documentation. Retain old material until final deletion approval.

## Bare Git workflow

The user's alias is:

```sh
alias lit='\git --git-dir="${HOME}"/.lonefiles/ --work-tree="${HOME}"'
```

Use `lit s` for the user's status workflow. In noninteractive scripts, use
`git -C "$HOME" --git-dir="$HOME/.lonefiles" --work-tree="$HOME"` and explicit
home-relative paths. The `-C` matters: pathspecs otherwise depend on the current
directory, even with an absolute work-tree option.

Preserve the existing index before changing staging. Inspect staged blobs,
including mixed native configuration, without printing resolved secret values.
Never run `lit add .` from home or add whole client directories. Public source
and reviewed generated native instruction files are committed together; a
symlink commit records its target text and does not include the target content.
Private settings/state/backups are never publication artifacts. Commit and push each verified logical change promptly. Confirm the remote
branch tip and preserve unrelated staged work.

## Adding another harness

Create `harnesses/<tool>/README.md` and keep the harness's publishable settings
fragments and adapter manifests beside it. A future integration can start with
just the README. Link to any target-specific rule in `.rulesync/rules/` and
identify the native files the client loads. Record the exact product/version,
common-rule selection, native additions, real precedence, skill/resource
discovery, output owner, private-state boundary, verification and removal
procedure. Prefer native discovery, then documented imports, then individual
links. Add a Rulesync
target only after its pinned adapter is qualified for the installed client.
Keep unsupported settings explicit; do not invent a universal settings schema.

An installed command, generated file or model repeating a marker is insufficient
evidence by itself. Distinguish parsing, discovery, resource access, successful
inference and actual compaction-boundary tests. A requested 300K threshold does
not enlarge a model's real context window.
