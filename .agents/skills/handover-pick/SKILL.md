---
name: handover-pick
description: Resume work from a project handover. Verify its claims against current repository state, load governing instructions, identify capability gaps and continue the remaining work.
user-invocable: true
argument-hint: '[path to HANDOVER.md, defaults to searching for one]'
---

# Handover - pick up

You are taking over work you did not do, described by a document you did not write, from an agent whose
reasoning you cannot see. Your job is to continue it correctly, not to restart it and not to trust it
blindly.

**A handover is a snapshot, and it began going stale the instant it was written.** The previous agent may
have stopped hours or weeks ago; work may have completed, failed, or been undone since. Your first
contribution is not action - it is establishing what is actually true now.

---

## Three rules that override everything else

1. **VERIFY BEFORE YOU TRUST.** Re-measure the state the document claims. Do not act on a number,
   status, or "in flight" item you have not confirmed. The document's own author could not know what
   happened after they wrote it.
2. **CONSTRAINTS BEFORE ACTION.** Read and internalise the hard constraints before you touch anything,
   including before any exploratory command that writes. A single violated constraint can cost more than
   the whole handover saves.
3. **CONTINUE, DO NOT RESTART.** Finished work is finished. Redoing it wastes effort and can undo
   decisions whose reasons are not obvious to you. When something looks wrong, first assume it was
   deliberate and look for the stated reason.

---

## Phase 1 - Locate and read

Find the handover. If the user gave a path, use it. Otherwise:
```bash
ls -la HANDOVER.md 2>/dev/null
find . -maxdepth 3 -iname "HANDOVER*.md" -not -path "*/node_modules/*" -not -path "*/.git/*" 2>/dev/null
```
If there is no handover document, say so and ask the user where to pick up rather than guessing - or, if
they cannot be asked, reconstruct state from the repository and its docs and say plainly that you did so.

**Read the whole document before running anything.** Then read, in this order:
1. The **goal and governing instructions** - what the user actually wants, in their words.
2. The **hard constraints** - and hold them for the rest of the session.
3. The **next step / roadmap**.
4. Everything else.

**Note its age.** `stat -c %y HANDOVER.md` and any date it states. The older it is, the more of it you
must re-verify. A document written minutes ago needs a spot check; one written last week needs a full
reconciliation.

**Follow its pointers.** A good handover links a plan, a TODO, a lessons file, a memory directory, a
methodology doc. Read the ones that govern how you must work before you work. If it points at
persistent memory you cannot load, say so - you are missing context it assumed you would have.

---

## Phase 2 - Reconcile against reality (the core of this skill)

Re-measure everything the document asserts, then report the drift. Adapt to the project; the point is
that you check rather than assume.

**State of the code**
```bash
pwd && ls -la
git status --porcelain
git log --oneline -15
git rev-parse --abbrev-ref HEAD
git rev-list --count @{u}..HEAD 2>/dev/null || echo "no upstream"
```
For a multi-repo workspace, loop over each. Compare branch, dirty files and commits-ahead against what
the document claims.

**Anything the document says is IN FLIGHT.** This is where handovers go stale fastest. For each running
job, agent, audit or PR: **is it still running, did it finish, or did it die?**
```bash
ps -ef | grep -c "[<process pattern>]"        # is it alive?
stat -c '%s %y' <its output file>             # did it grow? when did it stop?
```
A finished job whose result was never collected is the single most common thing a picking-up agent
misses - the document says "running", the work is done, and nobody read it.

**Anything marked CLAIMED rather than VERIFIED.** Re-run it. If the document did not distinguish the
two, treat every number as claimed.

**The expected clean state**, if the document gives one. Anything unexpected is a signal - investigate
before acting.

**Every path it cites.**
```bash
for p in <paths from the document>; do [ -e "$p" ] || echo "MISSING: $p"; done
```
Missing paths are common when tooling lives under `/tmp` or in another session's scratch directory.

**Then write a short DRIFT REPORT** - three lines is often enough:
- **Confirmed:** what matched.
- **Drifted:** what changed since the document was written, and how.
- **Unverifiable:** what you could not check, and why.

Keep it. You will give it to the user in phase 5 and fold it into the handover in phase 6.

---

## Phase 3 - Establish your capability delta

The previous agent may have had tools you lack, or vice versa. Work out the difference before you plan.

For every mechanism the document depends on - subagents, background jobs, inter-agent messaging, a
plugin or MCP server, a specific CLI, network access, a scheduler - determine whether you have it.

- **If a good handover was written, it states a fallback for each.** Use it.
- **If it does not**, find the goal behind the mechanism and achieve it another way. Parallelism is
  usually an optimisation, not a requirement - work you cannot fan out you can usually do serially.
- **Handles are usually session-scoped.** Agent ids, task ids and job handles from another session will
  not resolve. Do not treat that as a blocker: re-dispatch or re-run.
- **Say what you cannot do**, rather than silently skipping it. A step you drop without saying so
  becomes a gap nobody knows about.

---

## Phase 4 - Confirm the goal and choose the next action

Restate, to yourself, in one or two sentences: **what the user wants, and what "done" looks like.** If
the document lists amendments to the original instruction, make sure you are working to the current one -
working to a superseded instruction wastes everything you do.

Then pick the next action:
- **Prefer the document's stated next step** unless your drift report contradicts it. It was chosen with
  context you do not have.
- **If drift invalidates it**, say so explicitly and choose the corrected action.
- **If the document is ambiguous and the user is reachable**, ask - one question, with your recommended
  answer. If they are not reachable (headless, scheduled), take the most conservative reading, state the
  assumption, and proceed.
- **Handle the blocked items** listed for the user: do everything not blocked by them, and surface the
  blockers rather than waiting silently.

---

## Phase 5 - Report before you act

Tell the user, briefly, before doing substantive work:
- what you are picking up, in one line;
- the **drift** you found (this is the valuable part - they may not know work finished or failed);
- what you are about to do first;
- anything that needs them, and what you will do meanwhile.

Keep it short. They want to know you are oriented and where the state differs from what they believed.

---

## Phase 6 - Work, and keep the handover alive

Follow the project's methodology as documented - its loop, its definition of done, its review gate, its
commit and style rules. Where the handover summarises a rule and also links the authoritative document,
**the authoritative document wins** if they conflict; say so if you notice a conflict.

**Keep the handover current as you go.** It is now yours to maintain:
- Update the state table and the next-step section when they change, not at the end.
- Add any gotcha that costs you time - that section is how the cost is paid once instead of repeatedly.
- Mark items done rather than deleting them, so the next reader can see the trajectory.
- **Do not let a status word go stale.** "Running", "pending", "not yet" must be true whenever the
  document is read.

If the project has a handover skill, use it to refresh the document rather than editing by hand.

---

## Anti-patterns

- **Trusting the snapshot.** Acting on "in flight" without checking whether it finished. The most common
  and most costly mistake.
- **Restarting.** Re-deriving what is already done because it is easier than reading it.
- **Silent capability gaps.** Skipping a step because the tool is missing, without saying so.
- **Acting before reading the constraints.** Even one exploratory write can violate one.
- **Treating the handover as authoritative over the code.** The document describes; the repository is.
  Where they disagree, the repository wins and the document gets corrected.
- **Ignoring the reasons.** A handover that says why is telling you which rules are safe to adapt and
  which are not. Read the why, not just the what.
- **Not reporting drift.** The user may believe the state the document describes. If it has moved, they
  need to know before you build on it.

---

## If the handover is poor

You may inherit a thin note rather than a full document. Then:
1. Reconstruct state from the repository, its docs, and its history - and **say that you did**, so
   nobody mistakes your reconstruction for the previous agent's intent.
2. Ask the user for the goal if it is not recoverable and they are reachable. The goal is the one thing
   you cannot infer reliably.
3. Write a proper handover yourself once oriented, so the next pickup is cheaper. That is the moment the
   debt gets paid.
