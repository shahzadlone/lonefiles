# Skill library

Public personal skills live once under `~/.agents/skills/<name>/`. Each entry has
portable lowercase/hyphen naming, a task-specific discovery description and
`SKILL.md`. Keep executable helpers under `scripts/`, detailed guidance under
`references/` (or an existing `reference/` path), and reusable inputs under
`assets/` when present. Do not add empty scaffolding.

Classify the entire skill, including scripts, examples and references, by
what can be committed to publishable dotfiles. A workflow based on public
project material can live in [the shared library](../skills/) even if it serves
one project. Store internal review material and personal work records outside
the dotfiles. Read them from the skill when the task calls for them. Built-in
and plugin catalogs have their own owners and update paths.

If the workflow instructions themselves are confidential, keep the entire
skill in a separate access-controlled checkout outside `~/.agents`. An
opted-in native client can discover it through a private skill directory
or its own local link. Record the provider and intended clients privately.
Verify the destination model is approved for that content before loading
the skill. For Lource, the shareable workflow and private data directory
already provide the needed split. Store API and bot credentials using the
[credential runbook](gateway.md).

## What the inventory counts

The 48 shared entries comprise the 38 original shared skills and ten
workflows from Claude's personal skill directory, including `lource` and
`lource-standup`. That directory also held two names whose original entries
matched existing shared entries byte for byte. The matches were `soft-skill` to
`high-end-visual-design` and `taste-skill` to `design-taste-frontend`.
The [library directory](../skills/) lists the current canonical names.

A count of personal skills answers a different question from a client's
command count. Count a native link or launcher against its canonical workflow.
Record bundled, plugin-managed, account-synced and repository-local skills
under their own owners. Compare each profile's actual discovery results with
the library separately. One profile can expose a subset of the library.

## Using a skill

Long design catalogs use a short entry and linked workflow references. Detailed
requirements, recipes and validation gates remain available. Smaller skills
keep their workflow inline. Read required resources relative to the canonical
skill directory, including when a native client discovers it through a link.

Resolve dependencies through the current catalog or the canonical directory.
Slash commands, tool names and model brands are UI or implementation choices,
unless a skill intentionally requires a particular external product. Preserve
that requirement and report missing capabilities. Project-specific workflows
may intentionally require independent model families without depending on the
invoking harness.

Claude's `argument-hint` and `user-invocable` frontmatter are retained compatible
native extensions. Their presence does not turn common content into a Claude
implementation. Do not silently drop invocation restrictions to satisfy a
stricter subset validator. Codex's helper validates portable core metadata in
private fixtures; `scripts/validate-skills` checks real sources and these
extensions. It requires Python 3.11+ and PyYAML.

## Discovery and provenance

Codex and Kimi Code discover `.agents/skills` natively. Claude's personal
`my` plugin links its `skills/` directory to the library and exposes
`/my:<name>`. Keep vendor, third-party plugin, built-in and synced skills
under their native managers. Lource's guides, helpers and offline tests live
in the shared library. Its private data directory is selected by
`LOURCE_DATA_DIR` and defaults to `~/.local/share/lource`. Restore that directory
separately to recover the evidence database and its accompanying
`references/` (house rules, reviewer identities, ledger and historical notes).
The standup workflow accepts supplied work records on a fresh dotfiles checkout.

The retired installer lock at [provenance/skill-lock.v3.json](provenance/skill-lock.v3.json) records
original upstream provenance; its
upstream hashes do not certify the locally edited content. These skills are
now locally maintained. Review upstream updates as patches rather than running
an updater that overwrites the curated library. Retain existing license
metadata and attribution. Unknown provenance is not permission to invent a
license. The explicit v1 design skill remains available for callers that need
its original direction. Exact duplicate implementations were removed from
discovery after preserving them privately. Claude has 48 shared plugin skills and
three manual launchers. `defradb:bump:golang` maps to `defradb-bump-golang`,
`lource:standup` maps to `lource-standup`, and
`react-view-transitions` maps to `vercel-react-view-transitions`. The manifest
`harnesses/claude/skill-aliases.json` is read by maintenance validation, not by
Claude. Portable orchestration uses canonical names; the manual launchers
delegate to canonical content and preserve existing user command names. Their
companion directories link to the canonical resources; no skill body is copied.
They disable automatic model invocation so agents choose canonical skills.

The makeover orchestrator resolves the same shared skills instead of carrying
a second copy of the library. Its former bundle, unique design research and
attribution were preserved before consolidation. No private archive was copied
into shared sources.

## Maintenance checks

Run `scripts/validate-skills --native`, native discovery diagnostics and a bounded
fresh-session resource read after a relocation or discovery change. Exercise
existing helper tests when changing or relocating a scripted skill. Test the
actual resource path; a catalog entry alone is insufficient. Keep runtime
outputs, generated reports, caches and test temporaries outside this tree.

Do not delete retained native originals or legacy configuration until the user
approves the final retirement list. Active default instruction paths and
working discovery links are deployment artifacts, not obsolete copies.


`find-skills` searches and fetches only into scratch project scope. Installation
must be within the user's requested scope; review the selected source and then
apply it as a patch. Global add/update commands do not maintain this curated
library. Native validation checks the `my` manifest, its library link, legacy
launchers and extra direct links that could shadow the plugin commands.
