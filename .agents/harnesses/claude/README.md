# Claude Code

Use plain Claude for named Anthropic reviews. The `claude-glm` launcher
requires a verified Messages endpoint. The former hybrid launcher has been
retired. The scoped gateway process receives `ANTHROPIC_BASE_URL`,
`ANTHROPIC_AUTH_TOKEN` and the exact model. The launcher pins the
compaction target and denies the Agent tool for named delegation in this
profile. See [gateway routing](../../docs/gateway.md).

Qualified version: 2.1.325 on 2026-11-18.

Rulesync's explicit global rules target writes the regular native
`~/.claude/CLAUDE.md`. Common guidance comes from 00-common; 90-claude adds
native discovery and the existing isolated Chrome DevTools profile requirement.
Do not edit the rendered file independently. Project memory and managed
instructions retain native precedence.

The [Claude rule](../../.rulesync/rules/90-claude.md) is the editable source for
Claude-only instructions. The [compaction settings](compaction.json) and
[skill alias map](skill-aliases.json) live beside this guide.

## Shared skills

The personal plugin lives at `~/.claude/skills/my/`. Track its
`.claude-plugin/plugin.json` and its relative symlink `skills -> ../../../.agents/skills`
as native dotfiles. Claude discovers the plugin on ordinary launches. Add a
workflow under `~/.agents/skills/<name>/` and start a fresh session to use
`/my:<name>`. The Skill tool uses `my:<name>`. Resolve companion files from
the skill directory. Three legacy manual launchers sit beside the plugin, as
does Claude's separately managed account sync. A direct personal link to the
same canonical skill can suppress the plugin command.

On 2026-12-08, Claude Code 2.1.331 listed all 48 plugin skills and the three
legacy launchers from an unrelated directory. An authenticated session invoked
`my:handover` with the Skill tool and read its template through the plugin link.
Claude's manifest validator skips symlinked skill directories. Use
`scripts/validate-skills --native` to check the target and the shared files.

## Native settings and previous verification

The existing reviewed public settings.json remains native. The compaction
fragment sets 300000 globally and for Opus 5.5 while preserving xhigh effort
and unrelated preferences/permissions. Do not copy mixed `.claude.json`, OAuth,
projects, history or other runtime directories into shared sources.

Native `/autocompact` reports Opus 5.5 at 300k from settings. `/context all`
reported the 300k window and the initial 46 public names with Skill enabled. The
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


The alias manifest is consumed by maintenance validation. Claude reads the
native launcher files for the three historical commands.
