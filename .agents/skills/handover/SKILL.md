---
name: handover
description: Write or refresh a self-contained project handover with verified state, constraints, methodology, validation, unfinished work and next steps. Use when handing work to another agent or preserving a long-running task.
user-invocable: true
argument-hint: '[new | refresh | pick | <path to write, defaults to ./HANDOVER.md>]'
---

# Handover

> **If the argument is `pick`** (or the user is RECEIVING a handover rather than writing one), stop here
> and use the **`handover-pick`** skill instead - `/handover-pick`, or read
> `~/.agents/skills/handover-pick/SKILL.md` and follow it. This skill writes a handover;
> that one picks one up. They are complements: this one's job is to make the state legible, that one's
> job is to re-verify it before trusting it.

Produce a `HANDOVER.md` that lets a stranger continue this work. The stranger may be a different model
with different tools, a smaller context window, and no memory of anything you did. Write for them.

**The test of a good handover is not "is it comprehensive" but "could someone who has never seen this
conversation do the next correct action within five minutes, and not undo anything."**

---

## Three rules that override everything else

1. **GATHER, DO NOT RECALL.** Every fact in the document must come from a command you ran during this
   skill invocation, not from memory of the conversation. Memory drifts, agents mis-remember counts, and
   a confidently wrong handover is worse than no handover because the reader will act on it. Run the
   commands in section 2 even if you are certain you know the answer.
2. **BE HONEST ABOUT WHAT IS UNVERIFIED.** Anything you have not personally confirmed gets marked as
   claimed, not verified - test counts an agent reported but you did not re-run, work in flight, an
   assumption you never checked. A reader who knows what is soft can plan; a reader who trusts a wrong
   certainty cannot.
3. **WRITE FOR AN AGENT WITH NO SHARED CONTEXT AND POSSIBLY DIFFERENT TOOLS.** No pronouns without
   antecedents, no "as discussed", no relative paths, no tool names unless you also say what they do.
   See section 5.

---

## 1. First, decide what kind of handover this is

- **`new`** or no existing file: write the whole document from the template.
- **`refresh`** or an existing `HANDOVER.md`: **read it first**, then update it. Do NOT rewrite from
  scratch - it may contain hard-won facts (a constraint, a gotcha, a decision and its reason) that you
  cannot re-derive. Update the state, the achievements, the in-flight list and the next steps; preserve
  the constraints, methodology and gotchas unless they are now wrong.
  - **Hunt for staleness explicitly.** An out-of-date handover is the main way this goes wrong: a
    section saying "X is not yet fixed" when X shipped an hour ago will send the reader to redo it.
    Re-read every status word ("pending", "in flight", "not yet", "running", "blocked") and confirm each
    against reality.

If the user gave a path argument, write there. Otherwise write `HANDOVER.md` at the project root (the
directory the work is rooted in, not necessarily a git root).

---

## 2. Gather the state - run these, do not assume

Adapt to the project; the point is that every claim is measured. Run what applies.

**Where you are and what the repo(s) look like**
```bash
pwd
ls -la
git rev-parse --is-inside-work-tree 2>/dev/null || echo "NOT a git repo"
git status --porcelain
git log --oneline -15
git rev-parse --abbrev-ref HEAD
git rev-list --count @{u}..HEAD 2>/dev/null || echo "no upstream"
```
For a multi-repo workspace, loop over each and record branch, dirty count and commits-ahead separately.

**Uncommitted and intentionally-dirty files.** List them and say for EACH whether it is work in progress
or deliberately never committed. A file that must stay uncommitted is a constraint - see section 4.3.

**Tests / build / lint - measure, do not quote.** Run the real command, capture to a file, read the
result. Record the exact command so the reader can repeat it, and the number you actually observed.
Note any that you did NOT run.

**The documents that already exist.** Find the plan, spec, roadmap, TODO, changelog, decision log,
lessons file, and any per-component equivalents:
```bash
ls -la *.md docs/*.md 2>/dev/null
find . -maxdepth 3 -iname "*.md" -not -path "*/node_modules/*" -not -path "*/.git/*" | head -40
```

**Persistent memory, if the harness has any.** Record where it lives and what is in it, because the
receiving agent may not load the same memory - see section 5.

**Work in flight.** Background jobs, running audits, subagents, open PRs, queued tasks. For each: what
it is, where its output lands, and what to do when it finishes. **Confirm each is actually running by
observing its artifact (a growing file, a live process), not by trusting that you started it.**

**Verify every path you are about to write into the document actually exists.** This is cheap and it is
the single most common defect in a handover:
```bash
for p in <every path you cite>; do [ -e "$p" ] || echo "MISSING: $p"; done
```

---

## 3. The document structure

Use `references/handover-template.md` as the skeleton. Twelve sections, in this order - the order
matters because a reader with a small context window reads top-down and must hit the dangerous things
before the merely useful ones.

1. **Header** - what this project is in two sentences, when the handover was written, and one line on
   how to use the document.
2. **The goal and the governing instructions** - what the user actually asked for, quoted verbatim
   where possible, including every amendment they made along the way and which supersede which. This is
   the thing most often lost in a handoff.
3. **Hard constraints** - the absolutes. See 4.3; get this right or nothing else matters.
4. **Current state** - a table of components/workstreams with status, and what is VERIFIED versus
   CLAIMED. Include the expected clean state (e.g. expected `git status`) so anything unexpected is
   visible to the reader immediately.
5. **What was just achieved** - the last few units of completed work and what each changed. Enough that
   the reader does not redo it or contradict it.
6. **What is in flight right now** - running jobs, working agents, open questions awaiting an answer.
   For each: how to check on it, and what to do with the result.
7. **The next step, and the full remaining roadmap** - not just the immediate action. Order it, and say
   what "done" means for the whole effort so the reader knows when to stop.
8. **Where everything lives** - a path table. Absolute paths. Include docs, plans, memory, scratch,
   tooling, logs, config, and anything with a non-obvious location.
9. **Methodology and project rules** - how work is done here: the loop, the definition of done, the
   review/audit gate, commit and branch conventions, testing discipline, style rules. Link to the
   authoritative documents rather than restating them, but restate anything that would be catastrophic
   to miss.
10. **Skills, tools and commands** - which skills are in use, which are planned, and what each is for.
    Include the exact commands for the routine operations. See section 5 for making this portable.
11. **Gotchas** - things that have already cost time. Each with the symptom, the cause and the fix.
    This section is pure gift to the reader; be generous.
12. **Open decisions for the user** - anything awaiting a human, with enough context to decide.

Sections may be merged for a small project, but **never drop 2, 3, 4, 7 or 12**.

---

## 4. Getting the high-risk sections right

### 4.1 The goal (section 2)
Quote the user's own words. If instructions changed over the session, list them chronologically and say
explicitly which is current: *"the bar was 3, the user reduced it to 2 - 2 is current."* A receiving
agent that works to a superseded instruction wastes everything it does.

### 4.2 Current state (section 4)
Every number gets a provenance: **VERIFIED** (you ran it this session) or **CLAIMED** (reported to you,
not re-run). Give the exact command that produces it. If something is mid-flight, say so and give the
output path.

### 4.3 Hard constraints (section 3)
These are the things that make a handover dangerous to get wrong. For each, state:
- the rule, imperatively (*"never push"*, *"this file stays uncommitted"*),
- **why**, briefly - a reader who understands the reason will not route around it,
- and how to check compliance.

Typical categories, all worth checking for before you decide there are none:
- **Never-do actions** - push, deploy, delete, force, rewrite history, contact anything external.
- **Files that must not be touched, staged, committed or reverted**, and their current expected state.
- **Values the user authorized that an agent would otherwise "fix"** - a dev credential, a deliberate
  hack, a temporary shortcut. Say it is authorized, or the next agent will helpfully undo it.
- **Style and output rules** the user imposed (character sets, formats, languages, tone).
- **Scope boundaries** - what is explicitly out of scope.

If a constraint has a subtlety, state it. "This file is off-limits for credential values, but ordinary
code in it is in scope" is the kind of distinction that saves an agent from either breaking a rule or
refusing legitimate work.

### 4.4 The roadmap (section 7)
Give the immediate next action concretely enough to start on, then the ordered remainder, then the
finish condition. If the effort is open-ended, say what would make it stop. Mark anything blocked and
by what.

---

## 5. Writing for an unknown receiving agent

You do not know which model or harness picks this up. It may be Opus, Fable, Kimi, a Codex/GPT-sol
runner, a smaller local model, or a future one. Make the document survive all of them.

**Assume nothing about tools.**
- Never name a tool as the only way to do something. Say the goal, then give a shell command as the
  portable fallback: *"resume the background worker (in this harness: the SendMessage tool with id X; if
  unavailable, re-run `<command>`)"*.
- If work depends on a harness-specific capability (subagents, background tasks, a plugin, an MCP
  server), say so plainly and give the degraded path. A receiving agent without subagents can still do
  the work serially if you tell it that is an option.
- IDs and handles for in-flight work are usually **session-scoped**. Say so, and say what to do when
  they no longer resolve.

**Assume no shared memory.**
- If the harness has persistent memory, say where it is and that the receiving agent may not have it
  loaded. Summarize anything load-bearing directly in the handover rather than only linking it.
- Never write "as we discussed", "the earlier finding", "the usual approach".

**Assume a different reasoning style and possibly a smaller context.**
- Put the dangerous things early (goal, constraints, state) and the reference material late.
- Prefer tables and short imperative lines over prose paragraphs for anything operational.
- **Give the reason with the rule.** A model that reasons differently from you will follow a justified
  rule and route around an arbitrary one.
- Keep each section independently readable, so a reader who skips around does not miss a precondition.

**Assume a different environment.**
- Absolute paths everywhere. Note anything unusual about them (odd characters, symlinks, a path that is
  not a repo root).
- Give exact commands including the interpreter or virtualenv, not "run the tests".
- State platform assumptions (OS, shell) if any command depends on them.

**Assume it may be non-interactive.** A headless or cron-invoked agent cannot ask the user anything.
Anything that genuinely needs a human goes in section 12, clearly marked, with the work that can proceed
without it listed separately.

**Character set and formatting**: match whatever the project requires. If the user has a rule (for
example ASCII-only), the handover itself must obey it - a handover that violates the project's own
style rule teaches the next agent the wrong thing. Check before you finish.

---

## 6. Verify before you finish - all of these

- [ ] Every path cited **exists** (loop and test them).
- [ ] Every command given **runs** as written, from the stated directory.
- [ ] Every number is marked VERIFIED or CLAIMED, and the VERIFIED ones came from this session.
- [ ] The state table matches reality **right now** (re-check `git status` after writing - agents may
      have committed while you wrote).
- [ ] No stale status words left from a previous version.
- [ ] No unexplained pronouns, no "as discussed", no relative paths.
- [ ] The style rules the project imposes are obeyed by the document itself.
- [ ] Sections 2, 3, 4, 7, 12 are present and non-empty.
- [ ] A reader could do the next action from section 7 without reading anything else first.

Then state to the user, briefly: where you wrote it, what is verified versus claimed, and what remains
in flight.

---

## 7. Anti-patterns

- **A summary of the conversation.** A handover is a state document, not a narrative. Nobody needs the
  story of how you got here; they need where "here" is and what to do next.
- **Comprehensive but not actionable.** Fifty facts and no next step is a failure.
- **Silent staleness.** Refreshing the state table but leaving a stale "not yet done" heading elsewhere.
- **Uniform confidence.** Presenting recalled numbers and measured numbers in the same voice.
- **Constraint without reason.** "Do not touch X" invites an agent to touch X once it seems necessary.
- **Harness lock-in.** Instructions only executable in the harness you happen to be running.
- **Dropping the goal.** The most-lost item in any handoff is what the user actually asked for, in their
  words. Lead with it.

---

## References

- `references/handover-template.md` - the copy-ready skeleton, with guidance in each section.
- `references/receiving-agent-notes.md` - specific notes on writing for Opus, Fable, Kimi, Codex/GPT-sol
  and unknown models, plus the portability checklist.
