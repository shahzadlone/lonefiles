# Claude Code

Qualified version: 2.1.325 on 2026-11-18.

Rulesync's explicit global rules target writes the regular native
`~/.claude/CLAUDE.md`. Common guidance comes from 00-common; 90-claude adds
native discovery and the existing isolated Chrome DevTools profile requirement.
Do not edit the rendered file independently. Project memory and managed
instructions retain native precedence.

The 46 public personal skills use individual relative links from
`~/.claude/skills` into `~/.agents/skills`. Original personal implementations and
two duplicate aliases are privately retained. Private personal skills use
native links to a separate private library, never through `.agents`. Keep
plugins, synced skills and vendor-managed entries unchanged.

The existing reviewed public settings.json remains native. The compaction
fragment sets 300000 globally and for Opus 5.5 while preserving xhigh effort
and unrelated preferences/permissions. Do not copy mixed `.claude.json`, OAuth,
projects, history or other runtime directories into shared sources.

Native `/autocompact` reports Opus 5.5 at 300k from settings. `/context all`
reports the 300k window and all 46 public names when Skill is enabled. The
33k internal buffer means this is not an assertion of a 300000-token trigger.
Authenticated skill/resource smoke and final Opus review remain pending quota.
Tests disable hooks and external MCP only for the bounded invocation; safe mode
is excluded from skill smoke because it disables the sources being tested.

Rollback: compare outputs, restore the previous instruction and affected
settings privately, and restore owned links as links. Preserve intervening
edits and vendor-managed state. Do not delete retained originals until approval.

Sources: [memory](https://code.claude.com/docs/en/memory),
[skills](https://code.claude.com/docs/en/skills),
[settings](https://code.claude.com/docs/en/settings-reference).
