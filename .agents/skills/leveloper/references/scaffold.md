# Project scaffold - the canonical files and their templates

The "Full production set" the user chose, consolidated under ONE `docs/` folder so all Leveloper-managed artifacts live in one place. On Bootstrap, create these (adapt to the project; never dump them blindly - fill real content as you go). On Adopt, create only the missing ones without disturbing working code. Every file is plain ASCII.

Only the files that tools and platforms REQUIRE at the repo root stay at root; everything else is consolidated under `docs/`.

Layout:

```
repo/
  README.md                 # root: engaging front door (links into docs/)
  AGENTS.md                 # root: cross-tool working agreements for AI coding agents
  CLAUDE.md                 # root: Claude-specific context (points at AGENTS.md)
  LICENSE                   # root: added at the public-flip
  DESIGN.md                 # root: brand + design system (created via /makeover)
  docs/
    README.md               # the workspace index: what each doc is + current-state pointer
    STATE.md                # where we are (see references/memory-and-state.md for template)
    SPEC.md                 # the full feature set, source of truth for scope
    TESTING_CHECKLIST.md    # manual checks, run every committable stage
    ASSUMPTIONS.md          # every assumption made, with date + sign-off
    DESCOPED.md             # everything cut, with reason + sign-off
    CHANGELOG.md            # human-readable change history (Keep a Changelog)
    SECURITY.md             # how to report vulns; security posture (GitHub detects in docs/)
    CONTRIBUTING.md         # how to work in this repo (GitHub detects in docs/)
    SEO.md                  # SEO + discoverability learnings (public web projects)
    qa/
      screenshots/          # visual-regression evidence captured via Chrome DevTools (keep a .gitkeep)
    planning/
      roadmap.md            # the staged plan in prose (STATE.md is the live tracker)
      production-readiness.md  # v0 -> paying-customers catalog
      decisions/
        0001-record-architecture-decisions.md   # ADR template + first ADR
```

**Why these five stay at root:** `README.md` (GitHub renders it as the front page), `AGENTS.md` (the cross-tool standard - agents look for it at the repo root), `CLAUDE.md` (Claude Code auto-loads it from root), `LICENSE` (GitHub license detection), and `DESIGN.md` (/makeover writes and reads it at root). `SECURITY.md` and `CONTRIBUTING.md` are special-cased by GitHub at root OR `docs/` OR `.github/`, so they live in `docs/` and are still auto-detected. Everything else is ours to place, so it goes under `docs/`.

`AGENTS.md` is the universal instruction file for AI coding agents (cross-tool). `CLAUDE.md` holds only Claude-specific notes and points at `AGENTS.md` for everything shared, so there is one source of truth. Both point at `docs/STATE.md` as the live tracker.

In the templates below, canonical docs referenced by basename (STATE.md, SPEC.md, ASSUMPTIONS.md, DESCOPED.md, TESTING_CHECKLIST.md, CHANGELOG.md, SEO.md, SECURITY.md, CONTRIBUTING.md) all live under `docs/`; the five root files are the exception.

**Makefile (recommended for dev projects).** A root `Makefile` of THIN wrappers makes the common commands one word and consistent across every project: `make install`, `make dev` / `run`, `make build`, `make test`, `make check` (typecheck), `make lint`, `make format`, `make e2e`, `make ci` (the local gate mirroring CI), `make doctor` (toolchain versions), `make clean`, plus a `make help` that lists targets. It makes running, testing, and lint-checking the app easy and uniform. Keep targets thin (wrap pnpm/uv/cargo/etc.) - ergonomics, not logic. (Tooling configs - the Makefile, package manifest, lockfile, framework config, .gitignore - live at the root alongside the five canonical files.)

---

## README.md (root)

```
# <Project Name>

<One vivid sentence: what this is and who it's for.>

<A short, engaging paragraph: the problem, the promise, why it's good. Brand voice on.>

## Highlights
- <feature / value prop>
- <feature / value prop>
- <feature / value prop>

## Quick start
\`\`\`bash
<the few commands to run it locally>
\`\`\`

## How it's built
<one paragraph on the stack and the shape, link to docs/ and DESIGN.md>

## Project docs
Everything else lives in docs/ (the project workspace):
- docs/SPEC.md - the full feature set
- docs/STATE.md - where development is right now
- docs/planning/ - roadmap, production-readiness, decisions (ADRs)
- AGENTS.md (root) - conventions for contributors and AI agents
- DESIGN.md (root) - brand and design system

## Status
<v0 / what works today / what's next - keep honest>
```

Keep the README genuinely readable and engaging - it is the front door, not a dump. Update its Status as stages complete.

---

## docs/README.md (the workspace index)

```
# Project workspace (docs/)

This folder holds the Leveloper-managed planning and tracking docs. Start with STATE.md.

- STATE.md - where we are right now (source of truth for stage + status)
- SPEC.md - the full feature set and scope
- TESTING_CHECKLIST.md - manual checks run every committable stage
- ASSUMPTIONS.md - assumptions made, with sign-off
- DESCOPED.md - anything intentionally cut, with sign-off
- CHANGELOG.md - human-readable change history
- SECURITY.md - how to report vulnerabilities; security posture
- CONTRIBUTING.md - how to work in this repo
- SEO.md - SEO + discoverability learnings (public web projects)
- planning/roadmap.md - the staged plan in prose
- planning/production-readiness.md - the v0 -> paying-customers catalog
- planning/decisions/ - Architecture Decision Records (ADRs)

Root-level files (kept at root so tooling finds them): README.md, AGENTS.md, CLAUDE.md, LICENSE, DESIGN.md.
```

---

## docs/SPEC.md

```
# <Project> - Specification

> The full feature set and scope, source of truth for WHAT we build. Update in the same stage that changes scope.

## Vision
<2-4 sentences: the product and its purpose.>

## Principles
<the non-negotiables for this product - e.g. free, no ads, max UI/UX, SEO-first, accessible on every device.>

## Personas / audiences
- <who uses this and what they need>

## Feature set
For each feature: id, name, description, acceptance criteria, status (planned / in-progress / done / descoped), and a link to its stage.

### F01 - <Feature name>  [status]
- What: <description>
- Acceptance: <observable done conditions>
- Notes / edge cases: <pointers>

### F02 - ...

## Non-goals (this version)
- <explicitly out of scope, to prevent scope creep; cuts go to DESCOPED.md>

## Glossary
<domain terms with strict, single definitions (terminology discipline).>
```

---

## AGENTS.md (root)

```
# AGENTS.md - working agreements for AI coding agents

> Universal, cross-tool instructions for any AI agent (Claude, codex, others) working in this repo.
> Claude-specific notes live in CLAUDE.md, which points here for everything shared.

## What this project is
<one paragraph + link to docs/SPEC.md and docs/STATE.md>

## Where things live
- docs/STATE.md - current stage and status (READ FIRST)
- docs/SPEC.md - the full feature set
- docs/ - all planning/tracking docs (TESTING_CHECKLIST, ASSUMPTIONS, DESCOPED, CHANGELOG, SECURITY, CONTRIBUTING, SEO)
- docs/planning/ - roadmap, production-readiness, decisions (ADRs)
- DESIGN.md (root) - the design system; this file (AGENTS.md, root) - conventions

## How we work here (Leveloper)
- This project is built with the Leveloper workflow. Every feature runs the loop and the Hard Gate (see /leveloper).
- Always know the current stage: read docs/STATE.md first.
- Ask before assuming; log assumptions to docs/ASSUMPTIONS.md. Descoping is a last resort - ask the maintainer FIRST, never cut scope unilaterally; only an explicit sign-off cuts anything (logged in docs/DESCOPED.md). Testing and the audit are never descoped.
- Testing is never skipped: unit + integration + the manual docs/TESTING_CHECKLIST.md, edge cases before and after.
- Deep audit before advancing: a Codex review (codex-plugin-cc /codex:review or /codex:adversarial-review, else the codex CLI) plus an independent review, reconciled.

## Stack and conventions
- Languages/frameworks: <fill>
- Package managers / tooling: <fill>
- Lint/format/typecheck commands: <fill>
- Test commands: <fill>
- Run-locally commands: <fill>

## Code conventions
- <interface boundaries, error handling, naming, file layout>
- Observability: structured logging only (no print/console.log), named events, metric hooks, span/timer wrapping. <fill specifics>
- Reproducibility: operations record params + params_hash + code version. <fill specifics>
- Help-tooltips: every confusable UI element ships its `?` explanation.
- Transparency: surface disagreements between two views of a fact; never silently pick.

## Terminology (strict)
- <overloaded word> -> always qualify as <X> vs <Y>. No synonyms for domain terms.

## Design
- DESIGN.md is the authority for all UI. Consume tokens, not literals. Build for every device/browser.

## Commits
- Conventional Commits. Commit and push each reviewed, tested change automatically to the feature branch.

## Lessons learned
- <date> - <what went wrong> -> <how to avoid it next time>. Append every time a mistake is made (a bug, wrong assumption, tool/process misstep); never repeat a logged mistake. Promote general/cross-project lessons to persistent memory too.

## Writing rules
- ASCII only (no em dashes, smart quotes, arrows, bullets). Use ` - `, `->`, `+/-`, straight quotes.
```

---

## CLAUDE.md (root)

```
# CLAUDE.md - Claude-specific context

See AGENTS.md for all shared working agreements; this file holds ONLY Claude-specific notes.

- Use the /leveloper skill to drive development; it owns the loop, the gate, and the file tracking.
- Use /makeover and /frontend-design (and the action skills) for any UI/brand/asset work.
- Persistent memory mirrors docs/STATE.md and the locked decisions; reconcile if they drift.
- Honor the user's global rules (ASCII-only; crash-safe Chrome DevTools usage).
- <any Claude-only context, e.g. which subagents to prefer for review>
```

---

## docs/TESTING_CHECKLIST.md

```
# Testing Checklist (living manual regression inventory)

> Append-only inventory: every feature, integration, and edge case lands here once and is NEVER deleted.
> After EVERY committable stage, RE-RUN THE ENTIRE checklist (all prior entries + the new ones) before advancing. Mandatory; never descoped for time.
> IN ADDITION to automated unit + integration tests - this captures the manual and visual flows automation cannot. Automating this manual walk (a sweep script) is a convenience ON TOP of the unit + integration tests, never a replacement for them.
> Status markers are ASCII (no emoji, per the no-mojibake rule): PASS | FAIL | PARTIAL | PENDING.
> TWO independent runs per stage: the BUILDER runs and stamps "Last run"; the SECONDARY REVIEWER independently re-runs and stamps "Verified". An item is green for the stage only when BOTH stamps are PASS and dated this stage.
> Always hand-test any UI element Chrome DevTools can exercise. Items not re-run this stage are surfaced as warnings (see "Not run this stage") and resolved soon - never silently skipped. Even with a green sweep script, do a full by-hand pass periodically (every phase/release boundary at least).

## Last full re-run
- <YYYY-MM-DD HH:MM:SS UTC> - <summary: automated counts green; every route/flow walked; bugs found + fixed>. Builder: <who>. Reviewer: <who> (independent re-run).
- (prior) <YYYY-MM-DD HH:MM:SS UTC> - <summary>

## Not run this stage (warnings - resolve SOON, never ignore)
> Any checklist item genuinely not re-run this stage is listed here with the reason and a target to resolve, mirrored into docs/STATE.md, and REPORTED to the user as a warning at the stage checkpoint. This is tracked debt, not background noise - resolve each ASAP (next stage at the latest). A growing list is a gate concern.
- (none) | <ID> - not run because <reason> - resolve by <stage/date>

## Conventions
Each entry has this shape (visual/UI items add the "(visual - Chrome DevTools)" tag):

### <ID> - <one-line title>   (visual - Chrome DevTools)
- **What:** what is tested (1-2 sentences).
- **Why:** the failure mode it guards against.
- **How:** manual steps, an automated test ref (file::test), or both. For visual/UI items, the exact Chrome DevTools check, CRASH-SAFE per the user's global rules - a filePath snapshot, a small evaluate_script JSON payload, or a bounded screenshot, NEVER an inline take_snapshot - plus the saved screenshot path.
- **Last run (builder):** <YYYY-MM-DD HH:MM:SS UTC> - PASS/FAIL - <who> - <evidence: counts / screenshot path / console + network clean>.
- **Verified (reviewer):** <YYYY-MM-DD HH:MM:SS UTC> - PASS/FAIL - <secondary reviewer> independently re-ran - <evidence>.
- **Status:** PASS | FAIL | PARTIAL | PENDING

Timestamp rule: every stamp is the REAL wall-clock UTC of when the check actually ran (e.g. `date -u`). Never copy a stale stamp forward - a stamp that did not move this stage means the check was not run, which is a gate failure.

## Global regression (run every stage)
### G-001 - App builds and starts with no errors/warnings
- **What:** clean build + dev server up.
- **Why:** the fastest signal the tree is healthy.
- **How:** <build/run command>; expect exit 0, console clean.
- **Last run (builder):** <stamp>
- **Verified (reviewer):** <stamp>
- **Status:** PENDING
### G-002 - Critical end-to-end flows still work: <list them>
### G-003 - No broken links / 404s on primary navigation

## Visual UI/UX (re-verify LIVE in Chrome DevTools every stage)
> Never assume a visual/UX item is still stable - re-resolve EACH one live in Chrome DevTools every stage, following the user's global crash-safe rules (the chrome-devtools MCP runs with --isolated; use filePath snapshots / small evaluate_script payloads / bounded screenshots; paginate list_console_messages + list_network_requests; NEVER inline a take_snapshot). Save a screenshot to docs/qa/screenshots/ for visual-regression review. ALWAYS hand-test any UI element Chrome DevTools can drive - automation supplements this, never replaces it.
### V-001 - <route/component> renders correctly: mobile + tablet + desktop, light + dark   (visual - Chrome DevTools)
- **What:** layout, brand tokens, no overflow / no layout shift at each breakpoint and color scheme.
- **Why:** visual regressions DOM checks and unit tests cannot see.
- **How:** Chrome DevTools (crash-safe) - load <url>; emulate <devices>; screenshot to docs/qa/screenshots/<name>.png; assert via evaluate_script (small JSON: counts / text / bounding boxes); console + network clean (paginated).
- **Last run (builder):** <stamp + screenshot path>
- **Verified (reviewer):** <stamp - reviewer re-walked live>
- **Status:** PENDING
### V-002 - Empty / loading / error / success states all render correctly   (visual - Chrome DevTools)
### V-003 - Keyboard-only nav + visible focus; screen-reader labels present; reduced-motion respected

## Cross-cutting
### X-001 - Works on the committed device/browser matrix: <list>
### X-002 - Slow-network and offline behavior is graceful
### X-003 - Refresh and back-button mid-flow behave correctly

## Per-feature checks
### F01-001 - <feature>: <concrete, observable check>
### F01-002 - <feature>: <edge case from the Frame step, manually verified>
```

---

## docs/ASSUMPTIONS.md

```
# Assumptions

> Every assumption made during development. Ask before assuming; if you must assume, get sign-off and record it here.

| Date | Stage | Assumption | Why | Sign-off | Status |
|------|-------|-----------|-----|----------|--------|
| YYYY-MM-DD | NN | <what we assumed> | <why we had to> | <user / pending> | open/validated/wrong |
```

When an assumption is later confirmed or invalidated, update its Status (a wrong assumption is deleted from code and noted here).

---

## docs/DESCOPED.md

```
# Descoped

> Everything intentionally cut. Descoping is a last resort for genuinely dire situations - never routine and never unilateral: the agent asks the maintainer FIRST (or flags it at a checkpoint with the reasons) and only an explicit sign-off cuts anything. Testing and the audit are never descoped at all.

| Date | Stage | Item | Reason | Approved by | Revisit when |
|------|-------|------|--------|-------------|--------------|
| YYYY-MM-DD | NN | <what was cut> | <reason> | <user> | <condition to reconsider> |
```

---

## docs/CHANGELOG.md

```
# Changelog

All notable changes to this project are documented here. Format: Keep a Changelog; versioning: SemVer.

## [Unreleased]
### Added
### Changed
### Fixed
### Removed
```

---

## docs/SECURITY.md

```
# Security Policy

## Reporting a vulnerability
Email <contact> with details. We aim to respond within <N> days. Please do not open public issues for vulnerabilities.

## Supported versions
<which versions get fixes>

## Security posture (v0)
- Secrets: <how managed - e.g. SOPS+age, never plain .env in git>.
- Input validation and authz: <approach>.
- Dependencies scanned in CI (SCA + secret scan + license): <tools>.
- See planning/production-readiness.md for the full hardening checklist.

## Threat model (updated per risky feature)
For features touching auth, user data, external input, payments, admin, file upload, network, or secrets: record assets, trust boundaries, abuse cases, mitigations, and residual risks. (Leveloper engineering-gates section 2.)

## Data inventory / privacy
- Data categories collected + purpose + lawful basis: <fill>.
- Retention + deletion/export path: <fill>.
- PII-in-logs policy (redaction): <fill>.
- Third-party processors + analytics/cookie policy: <fill>.
```

---

## docs/CONTRIBUTING.md

```
# Contributing

## Setup
\`\`\`bash
<clone, install, run>
\`\`\`

## Workflow
- This repo uses the Leveloper workflow (see AGENTS.md and /leveloper). Read docs/STATE.md first.
- Branch per feature; one logical change per commit; Conventional Commits. main is protected: required CI checks (lint, typecheck, tests, SCA + secret scan, build, migrations, perf/a11y where relevant) must be green; no direct pushes except logged emergencies; CODEOWNERS + required review for risky areas.
- Every change: unit + integration tests + the docs/TESTING_CHECKLIST.md (re-run each stage). No skipping tests.
- Run lint/format/typecheck/tests before committing: <commands>.
- Push small, verified commits throughout development and confirm the remote tip.

## Code style
<link to AGENTS.md conventions; ASCII-only writing rule>
```

---

## docs/planning/roadmap.md

```
# Roadmap

> The staged plan in prose. STATE.md is the live tracker; this is the narrative and the rationale.

## Phase v0 - <goal>
1. <stage> - <why, what it delivers>
2. <stage> - ...

## Phase v0.x - <goal>
...

## Later / production
See production-readiness.md.
```

---

## docs/planning/decisions/0001-record-architecture-decisions.md (ADR template)

```
# 1. Record architecture decisions

- Status: accepted
- Date: YYYY-MM-DD

## Context
We need a durable, reviewable record of significant technical decisions and the reasoning behind them, so future sessions and contributors understand the "why," not just the "what."

## Decision
We will keep Architecture Decision Records (ADRs) in docs/planning/decisions/, one file per decision, numbered sequentially. Each records context, the options considered, the decision, and its consequences.

## Consequences
- Decisions are discoverable and their rationale is preserved (taste pattern: document the why).
- Memory and STATE.md link to ADRs instead of re-explaining decisions.

---
## ADR template (copy for each new decision)
# N. <short title>
- Status: proposed | accepted | superseded by ADR-M
- Date: YYYY-MM-DD
## Context
<the forces at play, the constraints, the taste default considered>
## Options
- A: <pros / cons / cost>
- B: <pros / cons / cost>
- Synthesis: <the best-of-each option, if applicable>
## Decision
<what we chose and why>
## Consequences
<what becomes easier/harder, what we deferred, the production-migration note>
```

---

## docs/planning/production-readiness.md

The v0 -> paying-customers catalog (taste pattern 19). Not required for v0; it is the map of real work to public launch. Trim categories that don't apply (e.g. a free no-login site skips billing).

```
# Production-readiness checklist

> Work between v0 and a real multi-customer product. Not v0 scope; the catalog we draw from when hardening.

## Auth & identity
- [ ] Multi-provider OIDC (Google + GitHub + Microsoft + Apple)
- [ ] Email + password fallback (argon2/bcrypt, breach-checked)
- [ ] Email verification on signup
- [ ] MFA (TOTP) with recovery codes
- [ ] Password reset / account recovery
- [ ] Session management with refresh tokens; log out everywhere
- [ ] Account deletion / data export (GDPR 17 + 20)
- [ ] Audit logging of every auth event

## Authorisation & multi-tenancy
- [ ] RBAC (owner / admin / member / read-only)
- [ ] Orgs / teams / workspaces with invite flows
- [ ] Per-resource permissions
- [ ] Service accounts / API keys

## Billing & monetisation
- [ ] Payments integration (Stripe or similar)
- [ ] Plan-gated features, usage metering
- [ ] Dunning / failed-payment flow
- [ ] Invoice + tax handling

## Security hardening
- [ ] CSP, HSTS, CORS, SRI headers
- [ ] Rate limiting per IP + per user on sensitive endpoints
- [ ] Abuse / fraud signals (signup velocity, suspicious IPs, CAPTCHA)
- [ ] Secrets rotation policy
- [ ] Dependency scanning in CI
- [ ] Penetration test before public launch

## Compliance & legal
- [ ] Privacy policy + Terms of Service (acceptance tracked)
- [ ] GDPR (lawful basis, SARs, RTBF, DPAs)
- [ ] Cookie consent
- [ ] CCPA for California users
- [ ] SOC 2 foundations
- [ ] Domain-specific regulatory review

## Operational
- [ ] Multi-region deployment + CDN
- [ ] Managed Postgres + read replica + pooling
- [ ] Managed Redis
- [ ] Object-store cold storage
- [ ] Distributed job queue
- [ ] Observability stack (logs + metrics + traces + dashboards + alerts)
- [ ] On-call / incident response; runbooks
- [ ] Disaster recovery with tested restore
- [ ] Status page

## Admin & support
- [ ] Admin dashboard (user search, impersonation with audit, suspend, plan changes)
- [ ] Support inbox integration
- [ ] In-app help / docs
- [ ] Changelog / release notes in-app

## Product polish
- [ ] Onboarding flow
- [ ] Settings page (preferences, notifications, MFA, API keys, billing)
- [ ] Email digests (opt-in)
- [ ] i18n infrastructure
- [ ] Accessibility audit (WCAG 2.1 AA)
- [ ] Performance budgets enforced in CI

## Brand & UX
- [ ] Marketing site separate from the app
- [ ] Public landing page with CTA
- [ ] Brand-aligned email templates
- [ ] Open Graph + Twitter Card metadata
- [ ] Favicon / manifest / PWA icon set
```

---

## docs/SEO.md (public web projects)

Created when the project has a public web surface. The home for SEO and discoverability/marketing learnings plus the recurring checklist, so discoverability is a first-class, tracked concern - not an afterthought. Park any advertising/marketing learnings here too (e.g. things learned that will help a future ad-supported project), even when THIS project runs no ads.

```
# SEO and discoverability

> SEO + discoverability/marketing learnings and the working checklist. Append learnings as we find them.

## Per-page checklist
- [ ] Unique, descriptive <title> and meta description
- [ ] One H1; logical heading hierarchy
- [ ] Canonical URL set
- [ ] Open Graph + Twitter Card tags + a shareable OG image
- [ ] Structured data (JSON-LD) for the page type (FAQ, HowTo, Article, BreadcrumbList, etc.)
- [ ] Internal links to/from related pages
- [ ] Fast: good Core Web Vitals (LCP, INP, CLS) on mobile
- [ ] Accessible (a11y and SEO overlap heavily)
- [ ] Crawlable: in sitemap.xml, not blocked by robots.txt, server-rendered content

## Site-wide
- [ ] sitemap.xml + robots.txt
- [ ] Clean, stable, semantic URLs
- [ ] Mobile-first, responsive, no layout shift
- [ ] hreflang if multi-language
- [ ] Analytics/Search Console wired (privacy-respecting)

## Learnings log
- YYYY-MM-DD: <what we learned and applied>
```
