> Rollout note (2026-11-18): this is the retained planning/research record.
> Current implementation is documented under docs/ and harnesses/; STATE.md
> is authoritative for outstanding work. This record will be consolidated
> after final independent review.

# Independent review brief (completed)

The requested review completed on 2026-11-18 using `claude-opus-5-5`, with
`xhigh` confirmed by supervising native-client checks. See RESEARCH.md for the
curated findings, primary-agent assessment and limitations, and STATE.md for
current work. The brief below records what was requested; it is not an
instruction to rerun the completed review automatically.

## User's request

The user approved the consolidated plan and then asked:

> Okay looks nice to me, but ask opus 5.5 to also research and grill this plan
> to see if it can find any more better more optimial ways to do this, then
> tell me any of those new findings or changes you agree with from this plan

The latest request was to save the entire relevant state, plan, context and
prompt under ~/.agents so a new session there can continue the research and
subsequent work without losing decisions.

At the initial handover no review had run because the earlier temporary side
conversation prohibited consulting other agents. The continuation session
obtained the requested review. Keep its recommendations distinct from primary
agent findings and from installed behavior.

Continuation clarification: the user explicitly requests Opus 5.5 at `xhigh`
effort and authorizes waiting for usage limits to reset before continuing.
Extensibility beyond the named tools is a firm requirement: future tools must
be able to consume applicable common rules and use explicit native overrides
without reorganizing the setup or imposing a universal settings framework.

## Original prompt to reproduce the review

Read AGENTS.md, README.md, STATE.md, CONTEXT.md, PLAN.md and RESEARCH.md before
working. This is the shared personal agent-configuration task, independent of
any language-project work occurring in another session.

Obtain a genuine independent Claude Opus 5.5 review when your active
instructions and available tools allow it. Verify the actual selected model;
request `xhigh` effort and verify the installed harness supports it without
claiming an unverified effective setting. If rate-limited, wait for the reported
reset and retry using the same model and effort. If unavailable for another
reason, report that and keep independent
primary-agent work clearly separate. Do not silently substitute another model.

Use only the curated non-secret documents as review context. Do not pass raw
client configurations, credentials, private MCP identifiers, conversation
transcripts or authenticated runtime state to the reviewer. Use read-only
primary-source research first. Do not mutate live client configuration,
install extensions, apply Gents documents or publish dotfiles merely to review
the plan.

Ask Opus to challenge the plan using the brief below. Then independently assess
its findings, resolve factual disagreements with primary documentation/source
and report the concrete changes you agree with. Distinguish implemented facts,
documented capabilities, untested assumptions and recommendations.

After reporting the review, continue useful authorized planning and preparation.
Do not infer approval for destructive migration, broad permission changes,
secret access, new recurring monitoring or external messages. Follow the active
session's instructions for any eventual configuration changes.

## Brief for Opus 5.5

Independently research and critically challenge this proposed personal,
cross-harness configuration setup:

- Publishable shared source under ~/.agents, tracked through the user's existing
  bare dotfiles repository ~/.lonefiles with home as the working tree.
- Mandatory prohibition on secrets/private configuration anywhere in that
  source, including ignored files, backups and symlink targets.
- Rulesync as the candidate existing translator for shared instructions and
  supported MCP definitions, replacing a custom adapter framework.
- Canonical portable skills under ~/.agents/skills, with exactly one writer
  per path and no competing Rulesync/skill-installer ownership.
- Native formats for model, compaction, UI, permissions and executable
  hooks/extensions where semantics differ.
- Claude Code, Codex, Kimi, Pi, Pi-Bolt and Gents as targets; future harnesses
  must be straightforward independent additions that reuse applicable common
  rules and declare native overrides, without forcing a universal runtime.
- A desired compaction ceiling around 300k tokens, respecting actual model
  capacity, provider accounting and output/tool reserve.
- Optional Basic Memory MCP later for recoverable shared knowledge.
- Existing human-visible messaging for broadcasts; no default gateway,
  automatic Agent Mail adoption or custom coordination service.

Read the complete PLAN.md and RESEARCH.md, not only this summary.

Research current official documentation, pinned releases, relevant source and
tests where needed. Do not rely on popularity, registry marketing or product
feature tables as proof of equivalent behavior.

Compare at least:

1. Minimal native instruction imports plus shared skills.
2. Rulesync for an intentionally narrow set of features.
3. Ruler or another demonstrably simpler existing alternative if relevant.
4. Optional skill installation tooling with clear path ownership.
5. Direct MCP connections versus a shared gateway only where justified.
6. Maintained project checkpoints/search versus a dedicated memory service.

Grill the following risks:

- Secret leakage during inventory, rendering, diff output, imports, backups,
  logging, environment forwarding and dotfiles publication.
- A powerful global source affecting every repository, untrusted project
  configuration expanding permissions, and agents modifying their own policy.
- Source/output aliasing, symlink traversal, duplicate skill names/discovery,
  whole-directory linking, destructive pruning and cross-platform differences.
- Native precedence and settings collisions; arrays, deletion, explicit
  disables, targeted overrides and unsupported field conversion.
- Concurrent/manual edits, atomicity, crash recovery, rollback and reapply drift.
- Version pinning, extension supply chains, update ownership and operational
  costs, including limited RAM.
- Gents database import/replication and companion skill-resource accessibility.
- MCP transport-era compatibility, authentication, origin checks, per-client
  authorization, credential audiences, state ownership and reconnect behavior.
- Memory poisoning/staleness, provenance, project isolation, notification
  delivery and the difference between data and instructions.
- Whether the proposed 300k trigger helps total task cost and continuation
  quality, rather than merely shrinking a conversation.
- Whether each added component solves an observed need or creates maintenance.

Please return:

1. A clear verdict: keep, simplify or replace the architecture, with reasons.
2. Concrete flaws ranked by impact, supported by primary-source links and
   versions/revisions where established.
3. Better alternatives with explicit tradeoffs and migration cost.
4. A minimal recommended source layout, ownership map and native override story.
5. A recommendation for knowledge sharing and messaging separately; say when
   no new MCP is the better choice.
6. The smallest meaningful pilot and acceptance checks.
7. Unresolved facts that require local qualification or user input.
8. Which parts of the prior plan should be removed, deferred or changed.
9. A lightweight process for adding/removing future tools, including common
   rule selection, native precedence/overrides, capability gaps, path ownership
   and small qualification checks, without growing a custom adapter platform.

Do not install software, modify live settings, run broad home-directory scans,
write secrets, stage/push files or contact other people during this review.
Do not claim to have tested client behavior unless an actual authorized test
was performed and its outcome is available.

## Preliminary primary-agent recommendations to challenge

These have not been endorsed by Opus:

- Pilot a pinned Rulesync release on disposable fixtures before global adoption.
- Start with instructions only; add MCP definition generation after checking
  credential references and unrelated settings are preserved.
- Keep permissions and executable hooks native initially.
- Defer shared memory until switching clients reliably loads intended common
  instructions and skills and a remaining knowledge-sharing gap is demonstrated.
- Avoid multiple managers for the same path and avoid moving authenticated
  native client homes into ~/.agents.
