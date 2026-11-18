# Writing a handover for an unknown receiving agent

You do not control who reads this. Write so that any competent agent, in any harness, can act on it.
The notes below are about tendencies and constraints, not about quality - assume the receiving agent is
capable and treat these as portability engineering, not condescension.

---

## The universal rules

These matter more than any model-specific note.

1. **Absolute paths, always.** The receiving agent's working directory is unknown. Flag anything unusual
   about a path (spaces, unusual characters, a symlink, a directory that is not a repository root).
2. **Exact commands, including the interpreter.** `run the tests` is useless. `cd /abs/dir && /abs/venv/bin/python -m pytest tests -q`
   is portable. State required environment variables inline.
3. **Goal before mechanism.** Say what must be true, then how you achieved it. An agent with different
   tools can meet the goal a different way, but only if it knows the goal.
4. **Give the reason with every rule.** A justified rule survives a reader who reasons differently. An
   arbitrary one gets routed around the moment it is inconvenient.
5. **Never rely on conversation history, harness memory, or your own recall.** If it matters, it is in
   the document.
6. **Mark provenance.** VERIFIED (measured this session) versus CLAIMED (reported, not re-checked).
   Different agents will weigh these differently, and all of them need to know which is which.
7. **Assume it may be non-interactive.** A scheduled or headless run cannot ask a question. Separate
   "needs a human" from "can proceed now".
8. **Make sections independently readable.** Readers skip. A section that silently depends on an earlier
   one will be misread.

---

## Harness capability, and the fallback pattern

Anything that is not a shell command may not exist for the reader. Common harness-specific things:
subagents/task tools, background jobs, inter-agent messaging, plugin or MCP tools, skills/slash
commands, web access, file-edit tools with their own semantics.

**Write every such instruction in the fallback pattern:**

> **Goal.** <what must happen>
> **In this harness:** <the tool and how it was used, including any id>
> **If unavailable:** <a shell command, or a serial/manual procedure that achieves the same thing>

Handles, task ids, agent ids and session paths are usually **session-scoped**. Say so explicitly, and
say what to do when they stop resolving - normally "re-dispatch with this prompt" or "re-run this
command", so the reader is never stuck holding a dead reference.

If parallelism was used (several workstreams at once), say whether it is required or merely faster. A
reader without subagents can usually do the same work serially, but only if told that is acceptable.

---

## Notes on specific receiving agents

Treat these as hints for emphasis, not rules. Never write a document that only works for one of them.

**Claude models (Opus / Sonnet / Haiku) in Claude Code**
- Skills are invoked as `/name`; also give the skill's file path so a different harness can read and
  follow it manually.
- Long documents are fine, but the top of the file still carries the most weight - keep goal,
  constraints and state first.
- Persistent memory may exist per-project and may not be loaded for the reader. Summarize load-bearing
  memory in the handover; do not merely link it.

**Fable**
- Favour crisp, structured, operational writing: tables, imperative lines, explicit next actions.
- State the aesthetic or output conventions explicitly if the project has them, rather than assuming
  they will be inferred from surrounding files.

**Kimi (K2/K3 and similar)**
- Be explicit about tool availability and give shell fallbacks; do not assume a specific agentic
  toolset.
- Keep the critical path compact and near the top; put reference material later.
- Prefer enumerated steps over narrative for any procedure.

**Codex / GPT-sol runners**
- Often run **headless or via CLI**, sometimes on a schedule, frequently without interactive
  authentication. Interactively-authenticated integrations may simply be absent.
- May operate with a repo-scoped view: absolute paths and explicit repo boundaries matter more.
- Content filters can interrupt long security-related analysis mid-run. If the workflow depends on such
  a run, say what a truncated run looks like and that it must be re-run rather than trusted.
- Assume no conversational back-and-forth: everything needed must be in the document.

**Smaller or local models**
- Shorten the critical path: a "DO THIS FIRST" block near the top that stands alone.
- Avoid deep cross-references; repeat a short fact rather than pointing three sections away.
- Prefer one command per line over compound pipelines.

**Any future model**
- Nothing above should be load-bearing. If the document only works because you guessed the reader
  correctly, it is not portable. The universal rules are the contract.

---

## Character sets, formatting and project style

If the project imposes an output convention - a character set, a language, a comment style, a commit
format - **the handover itself must obey it**. A document that violates the project's own rules teaches
the next agent to violate them too, and is often the first thing they copy from.

Check before finishing. If the project is ASCII-only, scan the finished document for non-ASCII and fix
it, describing any character you must refer to by name or codepoint rather than pasting it.

---

## A quick portability self-test

Before you finish, read your document as if you were an agent with: a different model, only a shell, no
memory, no conversation history, and no ability to ask questions. Then check:

- [ ] Can I tell what the user actually wants? (section 2)
- [ ] Do I know what I must not do, and why? (section 3)
- [ ] Do I know what is true right now, and what is merely claimed? (section 4)
- [ ] Can I take one concrete action in the next five minutes? (section 7)
- [ ] Can I find every file mentioned? (section 8, all paths absolute and existing)
- [ ] Can I run every command as written? (sections 8-10)
- [ ] If a tool named here does not exist for me, do I have another way? (fallback pattern)
- [ ] Do I know what needs a human, and what I can do without one? (section 12)

If any answer is no, fix the document rather than hoping the reader improvises.
