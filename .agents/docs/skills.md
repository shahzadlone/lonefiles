# Skill library

Public personal skills live once under `~/.agents/skills/<name>/`. Each entry has
portable lowercase/hyphen naming, a task-specific discovery description and
`SKILL.md`. Keep executable helpers under `scripts/`, detailed guidance under
`references/` (or an existing `reference/` path), and reusable inputs under
`assets/` when present. Do not add empty scaffolding.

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

Codex and Kimi Code discover `.agents/skills` natively. Claude uses one relative
directory link per public skill. Keep vendor, plugin, built-in and synced skills
under their native managers. Private personal skills and evidence are outside
the public library and require native private integration; never link them into
`.agents` or publish their records.

The retired installer lock at [provenance/skill-lock.v3.json](provenance/skill-lock.v3.json) records
original upstream provenance; its
upstream hashes do not certify the locally edited content. These skills are
now locally maintained. Review upstream updates as patches rather than running
an updater that overwrites the curated library. Retain existing license
metadata and attribution. Unknown provenance is not permission to invent a
license. The explicit v1 design skill remains available for callers that need
its original direction. Exact duplicate implementations were removed from
discovery after preserving them privately; all 46 canonical Claude links are present. Two additional native manual
launchers remain for compatibility: `defradb:bump:golang` maps to `defradb-bump-golang`, and
`react-view-transitions` maps to `vercel-react-view-transitions`. The manifest
`harnesses/claude/skill-aliases.json` is read by maintenance validation, not by
Claude. Portable orchestration uses canonical names; the two manual launchers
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
library. A missing or changed native public link fails `--native` validation;
private, plugin and vendor entries are outside that check's ownership.
