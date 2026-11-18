---
root: true
targets: [claudecode]
---

## Claude Code integration

Personal portable skills are discovered through individual links from
`~/.claude/skills` to `~/.agents/skills`. Keep built-in, synced and plugin skills
under their native managers; do not copy them into the shared library.

The native Chrome DevTools MCP entry must retain `--isolated` so simultaneous
sessions use independent browser profiles. Preserve that argument when editing
its existing native declaration. Reconnect the server after a settings change.
Do not move the mixed runtime file `~/.claude.json` into shared sources.
