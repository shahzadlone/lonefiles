# Claude Code

Qualified version: 2.1.325 on 2026-11-18.

Rulesync's explicit global rules target writes the regular native
`~/.claude/CLAUDE.md`. Common guidance comes from 00-common; 90-claude adds
native discovery and the existing isolated Chrome DevTools profile requirement.
Do not edit the rendered file independently. Project memory and managed
instructions retain native precedence.

The [Claude rule](../../.rulesync/rules/90-claude.md) is the editable source for
Claude-only instructions. The [compaction settings](compaction.json) and
[skill alias map](skill-aliases.json) live beside this guide.

The 46 public personal skills use canonical relative links from
`~/.claude/skills` into `~/.agents/skills`, plus two explicitly declared legacy
manual launchers that delegate to canonical content. Original personal implementations and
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
Authenticated skill/resource smoke passed with Opus 5.5, the native Skill
tool and successful reads of the canonical entry and typography reference.
The initial invocation had incorrect Read patterns and was rejected; it is
recorded as a failed test, not a pass. The corrected invocation had zero tool
errors. The full and closing independent Opus reviews are complete; their findings
are resolved in the [review record](../../docs/review.md).
Tests disable hooks and external MCP only for the bounded invocation; safe mode
is excluded from skill smoke because it disables the sources being tested.

Rollback: compare outputs, restore the previous instruction and affected
settings privately, and restore owned links as links. Preserve intervening
edits and vendor-managed state. Do not delete retained originals until approval.

Sources: [memory](https://code.claude.com/docs/en/memory),
[skills](https://code.claude.com/docs/en/skills),
[settings](https://code.claude.com/docs/en/settings-reference).


During that isolated review, an explicit `--autocompact 300k` session produced
an automatic compact_boundary event at 272460 pre-compaction tokens, reducing
it to 17720. This observes real compaction under that window; it is not a
controlled exact-300000 boundary or summary-quality benchmark.


Installed-version discovery showed that using multiple links to the same skill
did not register every canonical/legacy command name. Canonical links plus
small manual launchers preserve both interfaces. Native diagnostics now show
all 46 canonical names and both legacy names. The alias manifest is consumed
by maintenance validation; Claude reads the actual native launcher files.
