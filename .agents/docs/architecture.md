# Shared configuration architecture

```text
~/.agents/
  .rulesync/rules/00-common.md       common instruction authority
  .rulesync/rules/90-claude.md       explicit Claude additions
  rulesync.jsonc                   local AGENTS.md generation
  rulesync.native.jsonc            global Claude/Codex generation
  AGENTS.md                        generated; Kimi discovers it natively
  skills/<name>/                   public personal skills and resources
  harnesses/<tool>/README.md       paths, ownership and qualification
  harnesses/claude/skill-aliases.json  legacy command names for validation
  harnesses/context-policy.json    editable target and gateway headroom
  harnesses/claude/compaction.json  rendered Claude settings fragment
  harnesses/codex/compaction.toml   rendered Codex settings fragment
  tools/rulesync/                  pinned npm manifest and dependency lock
  scripts/                         bounded maintenance commands
  docs/                            methodology, operations and evidence
```

Rulesync composes explicit root fragments into regular native instruction
files. Common content has one editable authority; generated copies are
committed deployment artifacts. Kimi reads the shared AGENTS.md natively and
receives no second generated common copy in its branded directory.

```mermaid
flowchart LR
  C[Common rules] --> R[Rulesync rules only]
  O[Claude additions] --> R
  R --> A[.agents/AGENTS.md]
  R --> D[.codex/AGENTS.md]
  R --> L[.claude/CLAUDE.md]
  A --> K[Kimi native discovery]
  S[.agents/skills] --> X[Codex and Kimi discovery]
  S --> Y[Claude my plugin]
```

| Surface | Owner and delivery | Publication |
| --- | --- | --- |
| Common instructions | Rulesync sources to explicit regular native files | Source and reviewed output |
| Public personal skills | Canonical directories with native discovery, imports or the Claude my plugin | Sources, resources and owned adapters |
| Private skill data | Lource's data directory holds its database, reviewer mappings and historical records | Kept outside dotfiles |
| Claude settings | Native file with bounded compaction merge | Existing reviewed public settings and fragment |
| Codex settings | Native mixed/private TOML with bounded merge | Public fragment and procedure only |
| Kimi settings and MCP | Modern native .kimi-code profile | Remain private |
| Gents skills | Explicit import into the selected runtime database | Sources only; database remains private |
| Vendor, synced and third-party plugin skills | Native managers | Excluded |
| Credentials, sessions, backups and logs | Private storage outside .agents | Never staged |

There is no universal settings model. A text instruction does not replace a
permission control. MCP stays native because partial generator ownership can
replace whole server maps or mixed runtime files.

Native precedence applies. Codex can prefer AGENTS.override.md; project
instructions can add to or override personal instructions. Kimi loads branded
and generic entries in its native order. Work inside this configuration tree
may load global and project artifacts; singular source ownership does not
promise universal runtime deduplication.

Pi and Pi-Bolt share one native profile. OMP has a separate YAML profile. All
three expose the same 48 portable skills and use the generated common instructions.
[Portable edits and native overrides](pi-clients.md) explains what to commit. Add each
new client through its native adapter and qualification note. Private routing
and credential references have their own [runbook](gateway.md).


Claude's compatibility launcher names are listed in
`harnesses/claude/skill-aliases.json`. This is a maintenance manifest consumed by
validation; Claude itself loads the local `my` plugin and manual compatibility
launchers. Canonical names are used
inside portable skill workflows. Historical manager state lives only in
`docs/provenance/skill-lock.v3.json`; no external updater owns the curated paths.
