# HANDOVER template

Copy this skeleton and fill it from measured state. Guidance is in `> quoted` lines - delete them.
Delete any section that genuinely does not apply, EXCEPT 2, 3, 4, 7 and 12, which are always required.

---

```markdown
# HANDOVER - <project or effort name>

<One or two sentences: what this project is and what this effort is trying to do.>

Written <date>. Self-contained: you should not need the prior conversation. If you are handing back to
the previous agent later, update this file rather than writing a new one.

---

## 1. WHAT THIS IS

> Two to five sentences. What the software does, who it is for, what shape the work is in
> (greenfield / mid-build / hardening / migration / audit). Enough that a stranger can orient.

---

## 2. THE GOAL AND THE GOVERNING INSTRUCTIONS

> Quote the user verbatim. This is the most-lost item in any handoff.

> "<the original instruction, in the user's own words>"

Amendments, in order, most recent last. **The current rule is <X>.**
- <date//point>: "<quoted amendment>" - supersedes <what>.
- <date/point>: "<quoted amendment>"

> If the user has standing preferences about HOW to work (autonomy, when to ask, what to report),
> state them here too.

Working mode: <autonomous / check in at each step / ask before X>. Open questions go in section 12 and
are <blocking / non-blocking>.

---

## 3. HARD CONSTRAINTS - read before touching anything

> Absolutes. Each gets: the rule, WHY, and how to check. Violating one is worse than making no progress.

1. **<Rule, imperative>.** Why: <one line>. Check: `<command>`.
2. **<File> must stay <state> - never <verb>.** Why: <reason>. Check: `<command>` should show `<state>`.
3. **<Value/behaviour> is USER-AUTHORIZED - do not "fix" it.** Why: the user asked for it explicitly.
   > Without this line, the next agent helpfully undoes a deliberate decision.
4. **Style/output rules**: <e.g. character set, language, format>. Applies to code, comments, commit
   messages, docs and replies.
5. **Out of scope**: <what not to touch>.

> Note any subtleties. "Off-limits for X but in scope for Y" prevents both rule-breaking and
> over-refusal.

---

## 4. CURRENT STATE

> Mark every number VERIFIED (you measured it this session) or CLAIMED (reported, not re-run).

| Component / workstream | Status | Key metric | Provenance | Working on now |
|---|---|---|---|---|
| <name> | <state> | <tests/coverage/count> | VERIFIED | <in flight or idle> |
| <name> | <state> | <metric> | CLAIMED | <...> |

**Verified with:** `<the exact command>` from `<directory>`.

**Expected clean state** - anything else is a problem:
```
<expected git status, expected running processes, expected empty dirs>
```

**Not verified / unknown:** <list honestly - what you did not check, and why>.

---

## 5. WHAT WAS JUST ACHIEVED

> The last few completed units of work and what each changed. Enough that the reader does not redo or
> contradict them. Include anything that changed behaviour, schema, or an interface.

- **<unit>** - <what changed, and the consequence>.
- **<unit>** - <...>.

---

## 6. IN FLIGHT RIGHT NOW

> For each: what it is, how to check on it, and what to do with the result. Note that handles/IDs may
> be session-scoped and give the fallback.

| What | Where its output lands | How to check | What to do when it finishes |
|---|---|---|---|
| <job/agent/PR> | `<path or URL>` | `<command>` | <action> |

**If a handle no longer resolves** (new session): <fallback - re-run the command, re-dispatch, etc.>.

---

## 7. NEXT STEP AND THE ROADMAP

**Do this first:** <one concrete action, specific enough to start on without further reading>.

Then, in order:
1. <step> - <done when ...>
2. <step> - <done when ...>
3. <step> - blocked by <what>

**The whole effort is finished when:** <the finish condition>.

> If open-ended, say what would make it stop. If a step is blocked, say by what and who can unblock it.

---

## 8. WHERE EVERYTHING LIVES

> Absolute paths. Flag anything unusual (odd characters, not-a-repo, symlink, generated).

| Thing | Path |
|---|---|
| Project root | `<abs path>` |
| Plan / spec / roadmap | `<abs path>` |
| The durable TODO / deliverable | `<abs path>` |
| Changelog / fix ledger | `<abs path>` |
| Decision log (ADRs) | `<abs path>` |
| Lessons learned | `<abs path>` |
| Tests | `<abs path>` |
| Scratch / working files | `<abs path>` |
| Logs / job output | `<abs path>` |
| Tooling and scripts | `<abs path>` |

**Persistent memory** (if the harness has it): `<abs path>`.
> Say plainly: the receiving agent may NOT have this loaded. Summarize anything load-bearing here.
- `<file>` - <what it holds and why it matters>.

**Environment**: <interpreter/venv paths, required env vars, services that must be running, OS/shell
assumptions>.

---

## 9. METHODOLOGY AND PROJECT RULES

> How work is done here. Link to authoritative docs rather than restating, but restate anything that
> would be catastrophic to miss.

**The working loop:**
```
<step> -> <step> -> <step> -> <verify> -> <commit> -> <advance>
```

**Definition of done** - a unit is not finished until:
- [ ] <tests written and passing>
- [ ] <manual checks / checklist>
- [ ] <review or audit gate>
- [ ] <docs updated: which ones>
- [ ] <committed, not pushed / pushed>

**Verification discipline:** <how results are read and what is not trusted>.
> Include the traps: output that can be misread, commands that mask failures, checks that pass vacuously.

**Commits and branches:** <convention, e.g. Conventional Commits; branch policy; push policy>.

**Testing rules:** <unit/integration expectations, what is never skipped, how fixes are proven>.

**Documentation rules:** which documents must be updated with which kind of change.

**Authoritative documents:** <links> - read these rather than trusting this summary where they conflict.

---

## 10. SKILLS, TOOLS AND COMMANDS

**Skills in use** (invoke as `/<name>` where the harness supports it; otherwise read the skill file at
the path given and follow it manually):

| Skill | Path | What it is for | Used for |
|---|---|---|---|
| `<name>` | `<abs path to SKILL.md>` | <purpose> | <where in this project> |

**Skills planned for later stages:**

| Skill | When | Why |
|---|---|---|
| `<name>` | <at which stage> | <purpose> |

**Routine commands** - exact, copy-pasteable, with the directory they run from:
```bash
# <what it does>
cd <abs dir> && <command>
```

**Harness-specific capabilities this work has been using** (state the fallback for each):
- <capability> - fallback if unavailable: <what to do instead>.

---

## 11. GOTCHAS THAT HAVE COST TIME

> Symptom, cause, fix. Be generous - this section is pure gift to the reader.

- **<symptom>.** Cause: <why>. Fix: <what to do>.
- **<symptom>.** Cause: <why>. Fix: <what to do>.

---

## 12. OPEN DECISIONS FOR THE USER

> Anything awaiting a human, with enough context to decide. Mark blocking versus non-blocking, and say
> what can proceed meanwhile. A non-interactive agent cannot ask - this section is how it knows.

1. **<question>** - context: <...>. Blocking: <yes/no>. If unanswered, <what to do meanwhile>.
2. **<question>** - <...>

---

## 13. HONEST ASSESSMENT

> Optional but valuable. Where this actually stands, including what is going badly or slower than hoped,
> what you are unsure about, and any advice you would give the next agent that is not a rule.
```
