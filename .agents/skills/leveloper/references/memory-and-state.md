# Memory and state - resume cold, always know the stage

Two complementary mechanisms keep a Leveloper project resumable and self-aware:

- **`docs/STATE.md`** (a plain file under `docs/`) - the single source of truth for "where are we," visible to the user, to Claude, and to other tools (codex, other AI agents via AGENTS.md). It is the authority.
- **Persistent memory** (Claude's per-project memory) - a mirror of the durable, cross-session facts so a fresh Claude session recalls context before even reading the repo. It points at `docs/STATE.md` and never contradicts it.

When the two disagree, `docs/STATE.md` wins, and you surface the disagreement and fix the memory (transparency principle).

**Keeping both current is MANDATORY, not optional.** Updating `docs/STATE.md` AND persistent memory is part of the Hard Gate: a stage does not advance until both reflect reality. Stale state or stale memory is a gate failure, exactly like a failing test - and "we'll update it later" is the failure mode this skill exists to prevent. This is the mechanism that makes "always know what stage we're in" and "resume cold" actually true.

## docs/STATE.md - the format

Keep it short, current, and scannable. Update it at the end of every stage (and whenever the plan changes). Template:

```
# Project State

> Single source of truth for where this project is. Update at every stage boundary.
> If this file and memory disagree, this file wins.

## Snapshot
- Project: <one line - what it is>
- Phase: <e.g. v0 / v0.x / production-hardening>
- Current stage: <NN - name>  (status: in-progress)
- Last updated: <YYYY-MM-DD>
- Next action: <the very next concrete step>

## Stage plan
- [x] 01 - <name> - done (<date>, commit <sha>)
- [x] 02 - <name> - done (<date>, commit <sha>)
- [>] 03 - <name> - IN PROGRESS - <what's left>
- [ ] 04 - <name> - <one-line scope>
- [ ] 05 - <name> - <one-line scope>

## Open blockers / decisions needed from the user
- <blocker or question awaiting an answer>

## Recent assumptions / descopes (pointers)
- See ASSUMPTIONS.md (latest: <date>) and DESCOPED.md (latest: <date>)

## Notes for the next session
- <anything a cold-starting session must know>
```

Markers: `[ ]` not started, `[>]` in progress (exactly one), `[x]` done, `[~]` descoped (see DESCOPED.md). The `ASSUMPTIONS.md` / `DESCOPED.md` referenced here are co-located in `docs/`.

## Persistent memory - what to store

Mirror only the durable, not-derivable-from-code facts (per taste pattern 20):

- **Product context:** what the project is, who the user is, what phase we're in, the domain.
- **Resume pointers:** that `docs/STATE.md` is the source of truth; where the planning docs and SPEC live; where DESIGN.md is.
- **Working agreements:** terminology rules, stack decisions locked, conventions that apply across sessions.
- **The why behind locked decisions:** the reasoning that isn't visible in the code (link to the ADR).

Update memory in the same conversation (and same stage) that introduces something memory-worthy - it is gated (see above), never deferred. Recalled memory reflects what was true when written - verify a named file/flag still exists before relying on it.

## First-30-seconds protocol for a resuming session

1. Read `docs/STATE.md` -> know the current stage, next action, blockers.
2. Read `AGENTS.md` (root) -> know the conventions and where everything lives.
3. Skim `docs/SPEC.md` -> know the full feature set and what's done.
4. Glance at `docs/ASSUMPTIONS.md` and `docs/DESCOPED.md` -> know what was assumed and cut.
5. Reconcile with memory; if anything is stale, fix it before continuing.
6. State out loud: "We're in stage NN (<name>); done: ...; next: ...; blockers: ...". Then continue the loop.

This is what "always know what stage we're in" means in practice - it is a protocol, not a vibe.
