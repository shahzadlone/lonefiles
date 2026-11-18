# Tech Decision Patterns - the Leveloper engineering-taste prior

> **What this is.** The baked-in record of the _patterns_ and _decision-making style_ the user (Shahzad Lone) prefers when planning a production-ready application. It is technology-agnostic and NOT specific to any product. When a new project starts, this file lets planning begin with strong defaults that match the user's taste, then diverge only where the project's specifics genuinely demand different answers. Always still ask before assuming - this file is a _prior_, not a prescription. Update it when the user's preferences evolve.

---

## How the user approaches tech decisions (meta-preferences)

Patterns observed across an end-to-end planning session covering ~60 architectural, ops, and tooling decisions. Use them as defaults; verify when the new project's context could change the answer.

1. **Synthesis over picking off-the-shelf options.** When presented with 3-4 mainstream alternatives, the user often asks "what's a better option that combines the pros and minimises the cons?" Default to producing a _synthesis_ option that grabs the best from each mainstream choice, paired with the standard breakdowns. Look at _new industry standards_ (libraries / patterns adopted in the last 1-3 years), not just textbook answers.
2. **Thorough breakdowns before locking.** The user reads full pros/cons per option, including specific cost numbers when relevant, before deciding. Don't be terse on the first pass; offer the polished summary after the depth.
3. **Production-ready thinking from day one, even when shipping v0.** Decisions are made with an eye on what the system has to look like when it serves real customers. Defer specific work (e.g. MFA, billing) but never the _shape_ (data model, auth seam, multi-tenancy support).
4. **Future-scale escape hatches matter.** The user explicitly asks "would this still work at thousands of concurrent users post-acquisition?" - decisions are evaluated on whether they trap us at v0 scale or migrate cleanly.
5. **User-togglable variants where decisions are nuanced.** When two reasonable defaults exist for a behavioural choice (e.g. dollar vs share volume, SPY vs sector benchmark), the user often picks "ship both with a UI toggle" rather than "pick one and defer the other." Capture the choice as a per-operation parameter for reproducibility.
6. **Help tooltips on every confusable element.** Technical UIs should be self-documenting via inline `?` help marks (tooltip / popover) on metrics, thresholds, toggles, jargon, chart axes, and empty states. The UI itself is the glossary.
7. **Reproducibility is non-negotiable.** Every operation (scan, query, analysis) records its full parameter set so the result can be re-derived byte-identically later. Hashes of parameter dicts are first-class.
8. **Transparency over silent best-guess.** Whenever two or more views of the same fact exist (multi-source data, cached vs recomputed, third-party API vs local model), surface disagreements rather than silently picking a winner. Build a dedicated reconciliation / data-quality view in the product.
9. **Cost-conscious in v0; not cheap in principle.** The user defers paid services (backups, observability paid tiers, marketing site) until they're justified - but doesn't compromise on correctness. "I want to focus on developing and testing" is a common rationale for deferral, paired with explicit production-migration notes.
10. **Build the auth muscle now if the project is real.** When choosing between "Cloudflare-handles-auth-for-v0" and "build-real-auth-now," the user picks real auth even though it costs more v0 effort - because the production-ready path is the binding constraint, not v0 velocity.
11. **Observability and structured logging are first-class.** Build them in from day one. "Useful logs" and "easy access to the observability stuff" are explicit goals during development, not afterthoughts.
12. **Strict terminology discipline.** When a domain word is overloaded (e.g. "backtest" meaning scanner-backtest vs trading-strategy-backtest), the user wants explicit qualifiers everywhere - code, docs, commits, PRs, chat. Update working agreements + memory accordingly.
13. **Document everything in canonical locations.** Working agreements live in a project-root `AGENTS.md`/`CLAUDE.md` (or equivalent). Architectural decisions live in `docs/planning/`. Brand and design in `DESIGN.md`. Memory captures cross-session rules. Update these as decisions are made, not after.
14. **Brand voice matters in technical products.** Even backend-heavy decisions consider how they affect the brand expression (e.g. "snappy" feel justifies React Compiler + canvas charts + virtualisation). The product's voice is part of the technical spec.
15. **Reversibility shapes risk tolerance.** Reversible choices (e.g. private->public repo) can be made quickly. Irreversible-ish choices (e.g. public->private, vendor lock-in) get more deliberation.

---

## Standard tech stack defaults

The user's _baseline_ answers for a production-ready application in 2026. Each entry includes the answer, the reasoning, and notes on when to diverge.

### 1. Backend language & runtime

**Default:** **"Modern" language-of-the-ecosystem with library-level performance.** For data-heavy / ML-adjacent apps that's Python 3.13 with Rust-powered libraries (Polars, Pydantic v2, DuckDB, orjson, httpx). For pure-services apps Go or Rust may be cleaner.

**Reasoning:** the user values ecosystem reach (libraries, AI assistance, hiring pool) but also performance. The modern Python stack is _de facto_ a Rust orchestration layer - all hot paths run in Rust under the hood while the developer experience stays Python.

**Diverge when:** the project's domain has a stronger ecosystem in a different language (e.g. real-time embedded -> Rust; high-concurrency services with no data work -> Go; full-stack JS where types-across-stack outweighs ecosystem -> TypeScript).

**Toolchain:**

- Package management: **uv** (Rust-based; 10-100x faster than pip)
- Lint + format: **ruff** (Rust-based)
- Type check: **pyright strict**
- Runtime async: native asyncio with GIL-releasing C extensions; PEP 703 free-threaded build available
- Escape hatch for hot paths: PyO3 + maturin

### 2. Frontend stack

**Default:** **"Modern React" synthesis.** Next.js 15 (App Router) + React 19 + React Compiler + TypeScript strict + Tailwind v4 + shadcn/ui + TanStack Query + TanStack Virtual + canvas-based charts (TradingView Lightweight Charts for trading; uPlot for time-series; D3+Canvas for custom).

**Reasoning:** the user wants the largest ecosystem (React/Next), brand-aligned designed-component primitives (shadcn copies into your repo, not impose-its-look), and snappy performance achieved through:

- Canvas-based chart libraries (framework-agnostic, 60fps regardless of framework)
- React Compiler auto-memoization (eliminates manual `useMemo` / `useCallback`)
- TanStack Virtual for large lists
- Streaming SSR + React Server Components for static parts
- Million.js as a per-component escape hatch

**Diverge when:** the project is _purely_ content-heavy and not interactive (Astro); a non-React team's velocity dominates (SvelteKit); platform-specific (React Native; Phoenix LiveView).

**Toolchain:**

- Package manager: **pnpm**
- Node version: latest LTS
- TypeScript: **`strict` + `noUncheckedIndexedAccess` + `verbatimModuleSyntax` + `noImplicitAny`**
- API client: auto-generated from backend's OpenAPI schema via **`@hey-api/openapi-ts`**

### 3. Type sharing across stack

**Default:** **Backend Pydantic v2 models (or equivalent) -> OpenAPI schema (auto-emitted by FastAPI/Litestar) -> TypeScript types via `@hey-api/openapi-ts` codegen.** The data contract is defined exactly once in the backend; types flow downstream automatically; the frontend gets a typed fetch client for free.

**Reasoning:** end-to-end type safety without the cost of writing types twice. Eliminates the single biggest pro of "TypeScript end-to-end" stacks without giving up the backend ecosystem.

**Diverge when:** team uses gRPC + Protobuf as the cross-language schema (preferred for multi-service architectures with non-HTTP transports).

### 4. Database / storage

**Default:** **Hybrid hot/cold split.** Hot relational store (Postgres) for OLTP / metadata / transactional data. Cold analytical store (Parquet on disk or object storage, queried in-process by DuckDB) for bulk columnar / time-series data. Cache (in-process LRU in v0; Redis at production).

**Reasoning:** each tool does what it's best at. Postgres handles transactional writes + jsonb + concurrent connections + multi-user. Parquet+DuckDB handles bulk analytical reads at 10-50x the speed of row stores. Forcing one to do both jobs is an anti-pattern.

**Diverge when:**

- The project has no bulk analytical workload (skip the cold store).
- The project has no transactional needs (skip the hot store).
- Specific extensions (PostGIS for geo, pgvector for embeddings) tip the balance.

**Migrations:** **Alembic** (auto-generation from SQLAlchemy / SQLModel models; pairs cleanly with managed Postgres at production migration). Migration safety is a gate, not an afterthought: write and TEST the down-migration, follow expand/contract (never a destructive change in the same release as the code that depends on it), and require a backup + explicit sign-off for irreversible changes (see `references/engineering-gates.md` section 4).

**Secrets:** **SOPS + age key on the box** (encrypted in git; decrypted at deploy time; future-proof via cloud-KMS backends). Avoid plain `.env` files.

**Backups:** **None in v0 if cost is a concern + data is mostly reproducible.** Migrate to **Restic** to an off-provider object store at production-ready time. Always keep a separate cold backup of any irreplaceable key (e.g. the age decryption key).

### 5. Auth & multi-tenancy

**Default for v0:** **Real in-app auth from day one** (not Cloudflare-Access-style perimeter auth). Single OIDC provider (Google) via the backend + an auth library. Real user table in the database. Allowlist via env var for the small invite circle. The auth seam is built once with a `get_current_user()` dependency that v0 backs with the real OIDC user (production swaps it for multi-provider).

**Default for production:** multi-provider OIDC (Google + GitHub + Microsoft + Apple) + email + password fallback + MFA (TOTP) + password reset + email verification + session management with refresh tokens + audit logging + rate limiting + RBAC + multi-tenancy (orgs / teams / workspaces).

**Reasoning:** real auth in v0 costs 1-2 days of work and _every line_ of that code is reused at multi-customer scale. Perimeter auth is easier in v0 but defers all the auth work that needs doing anyway.

**Diverge when:** the v0 user pool is genuinely _one person only_ and there's never a customer-facing road map. (Rare.) Also diverge for a _public, no-login_ utility/content site, where the relevant "auth" work is abuse prevention and rate limiting rather than user accounts.

**Multi-user-ready data model from day one:** every entity that belongs to a user carries an owner identifier; even if v0 uses a constant `"default"`, the schema supports real users additively.

**API paths refer to entities, not users:** `GET /scans/123` not `GET /users/me/scans/123`. The implicit user is resolved by middleware.

### 6. APIs & real-time

**API framework default:** **FastAPI** (Python). Litestar is a credible alternative. Both emit OpenAPI cleanly; both pair with Pydantic v2.

**API versioning:** **`/v1/` path prefix from day one.** Future v2 runs alongside. Treat a shipped schema as a contract: CI diffs the OpenAPI schema and FAILS on an unannounced breaking change; a breaking change needs a new version path + a deprecation note, never an in-place break (see `references/engineering-gates.md` section 11).

**Real-time transport:** **Hybrid SSE + WebSocket.** SSE for server-push-only event streams (progress, notifications, live data); WebSocket for genuinely bidirectional / interactive sessions (collaborative editing, what-if re-runs, live sessions). Both plug into a fanout substrate (in-process queue in v0; Redis pub-sub at production).

**Reasoning:** SSE handles the bulk of "tell me what's new" through standard HTTP infrastructure with free auto-reconnect and `Last-Event-ID` replay. WebSocket adds the bidirectional channel only where actually needed. Polling is silently sluggish; pure-WebSocket throws away SSE's HTTP-friendliness.

**Schema/typing:** **Pydantic v2** (Rust core via `pydantic-core`). Single source of truth for: API request/response shapes, database models (via SQLModel if desired), filter / config validation, output payloads.

### 7. Reverse proxy + TLS

**Default:** **Caddy + Let's Encrypt (auto-TLS).** Routes `/api/*` to the API service and everything else to the frontend. WebSocket + SSE friendly by default. Caddyfile is version-controlled.

**Reasoning:** auto-TLS without external cert tooling; smallest config of credible options; WebSocket / SSE work out of the box; ~20 MB RAM footprint.

**Diverge when:** specific requirements demand nginx (most ecosystem) / Traefik (Docker-label discovery) / Cloudflare Tunnel (no-public-IP where Tailscale isn't appropriate). Also diverge for static/JAMstack content sites where a CDN/edge host (Vercel, Cloudflare Pages) is the better fit.

### 8. Observability

**Default v0:** **Sentry (free tier) + an uptime monitor + log shipping (free tiers) + local structured-JSON logs to disk.**

**Production target:** Sentry paid tier + Grafana Cloud (or self-hosted Grafana + Loki + Prometheus + Tempo for distributed tracing) + OpenTelemetry instrumentation.

**Cost:** $0/mo at v0; $0/mo through 100-1000 users; ~$50/mo at production scale.

**Observability-first development discipline (working agreement, encode in AGENTS.md):**

- **Structured logging from day one** (Loguru or structlog with JSON sink for Python; pino or equivalent for Node). No `print()`. No unstructured string concatenation.
- **Standard context keys** on every log event where applicable (request_id, user_id, business-domain identifiers).
- **Named structured events** with a controlled vocabulary (`operation_started`, `operation_completed`, `auth_login`, etc.) - not free-text.
- **Log levels used meaningfully** (DEBUG / INFO / WARNING / ERROR / CRITICAL with explicit semantics).
- **Metric hooks wired in v0** (counter/histogram/timing abstractions) even if the metrics backend doesn't ship until production.
- **Span / timer wrapping** for every meaningful operation.
- **Heartbeat URL on every scheduled job** - external monitor pings if a heartbeat is missed.
- **Define outcomes, not just emission** - at least one SLI + target SLO per user-facing surface, one alert wired on it, and a runbook note. Telemetry no one alerts on is just expensive logging (see `references/engineering-gates.md` section 5).

### 9. Deployment

**Default v0:** **Single self-hosted cloud VM at the cheapest credible provider** (Hetzner Cloud is the perennial favorite; ~$5-15/mo for 2-4 vCPU + 4-8 GB RAM + SSD). All services in Docker Compose. SSH via Tailscale for dev/admin paths.

**Production target:** multi-replica deployment behind a load balancer with CDN, managed Postgres + read replica + pooling, managed Redis, object-store cold storage, OIDC auth, multi-region if user geography demands.

**Reasoning:** v0 has known small scale; cheap is appropriate. Migrating to cloud-managed services is additive when traffic justifies (load balancer in front, replicas behind, swap stores at the same URL).

**Local dev:** Docker Compose for the full stack (Postgres + API + frontend + secrets management + Caddy).

**Diverge when:** a static/SSG content site deploys more cheaply and with better global latency on an edge/CDN host (Vercel, Cloudflare Pages, Netlify) - reach for that instead of a VM, and keep any dynamic API as a separate small service or edge functions.

### 10. Testing

**Python:** **pytest + hypothesis (property-based)** for the backend. Property-based tests are gold for pure-function correctness (sub-filters, math, schema round-trips). `pytest-asyncio` for FastAPI tests. `pytest-cov` for coverage. `pytest-benchmark` for performance budgets.

**Web:** **vitest (unit + component) + Playwright (E2E).** vitest is Vite-native and fast; Playwright is the modern multi-browser E2E gold standard.

**Golden files:** capture canonical outputs for known historical inputs; CI asserts byte-identical re-runs. Catches silent math drift - the worst class of bug. Particularly important where output stability is a contract.

**Performance budgets:** enforced in CI (pytest-benchmark for backend ops; bundle-size checks for web; Lighthouse CI on PR previews). Failures gate the merge.

**Profiling tools:** wired but only invoked on demand (`py-spy` for Python; Polars built-in profiling; Chrome DevTools for browser).

### 11. CI/CD

**Default:** **GitHub Actions** (native if the repo is on GitHub; free for public repos and generous minutes for private; massive marketplace).

**Pre-commit hooks:** **`pre-commit` framework** runs `ruff`, `pyright`, `prettier`, `gitleaks`, `check-yaml`, `check-merge-conflict`, `check-added-large-files`, `end-of-file-fixer`, `trailing-whitespace`. Same hooks run in CI via `pre-commit run --all-files`.

**Supply-chain + governance gates:** lockfiles committed and enforced; SCA (`pip-audit` / `osv-scanner` / `npm audit --audit-level=high`) + secret scanning + license scanning fail CI; SBOM produced for release artifacts; the default branch is protected with required status checks + CODEOWNERS, and the Hard Gate's cheap boxes are mirrored as required CI checks so the gate is machine-enforced, not honor-system (see `references/engineering-gates.md` sections 3 and 13).

**Deploy:** SSH-based deploy (single VM); rolling Docker Compose update. At production scale, swap for blue-green via load balancer. For edge/CDN hosts, deploy is a git push with preview deployments per PR.

### 12. Repo & licensing

**Default v0:** **Private repo.** No license file (default copyright applies; collaborators invited individually). Flip to public when (a) the product works end-to-end, (b) you explicitly decide OSS over commercial, or (c) you want community contributions. Private -> public is one click; public -> private is irreversible-ish.

**Licensing at public-flip time:**

- Want maximum adoption: **MIT** or **Apache-2.0**.
- Want commercial product with source-available: **Business Source License** or **AGPL**.
- Want closed: keep private; no license file.

### 13. Brand & marketing

**Default v0:** **No public marketing surface** for an invite-only product. App is invite-only; users learn via direct invitation.

**v0.x:** single landing page at the product domain with value-prop + "Request access" form (manual invite; no public signup).

**Post-MVP:** marketing site (landing + about + pricing) when monetisation is decided.

**Way later:** docs site + blog + community.

**Diverge when:** the project is itself a public, SEO-driven site (content/utility for the masses) - then the "marketing surface" and the product are the same thing, and discoverability (SEO, sitemaps, structured data, performance, shareable OG images) is a first-class v0 concern, captured in `SEO.md`.

**Brand voice + DESIGN.md:** the brand and design spec (typography, color tokens, motion, component primitives) exists from day one and is the authority for all UI work. UI components consume tokens, not literals. The voice / tone is part of the technical spec.

---

## Cross-cutting patterns to bake into every project

### 14. Reproducibility

Every operation (scan, query, computation) carries its full parameter set in its output record:

- The parameter dict (every input that affects the output).
- A `params_hash` for indexing / deduplication.
- The code version that produced the output (git sha + semver of the relevant module).

Same inputs always produce byte-identical output. This is the foundation of reliable comparison views, golden files, and audit trails.

### 15. Transparency principle (multi-view / multi-source data)

Whenever two or more views of the same fact can disagree (multi-source ingestion, cached vs recomputed, adjusted vs unadjusted, third-party API vs local model), the system never silently picks a winner. Every disagreement above a tunable tolerance is:

1. **Logged structurally** (per-field, per-date, per-source/view, with the disagreeing values and magnitude).
2. **Surfaced in the UI** on a dedicated reconciliation / data-quality view.
3. **Highlighted at the candidate / record level** when it affects an output users see.
4. **Resolved by an explicit per-pair rule** (which source/view wins), documented and discoverable in the UI.
5. **Overridable by the user** via configuration with conservative defaults.
6. **Fail-closed when disagreement exceeds a _hard_ tolerance** (exclude the affected output with explanation; never guess).

Every multi-view pair declares its own tolerance, resolution rule, hard-fail threshold, and surfacing severity. New pairs plug into the same reconciliation engine.

### 16. Help-tooltip UX pattern

Every potentially-confusing UI element gets an inline `?` icon that opens a tooltip (short) or popover (longer) with a plain-English explanation. Apply to:

- Metric labels (anything the user couldn't define unaided)
- Threshold values (what does this number mean?)
- Toggle options (what changes when I flip this?)
- Data-quality flags (why is this contested?)
- Chart axes + units
- Empty-state explanations (why is there nothing here?)
- Domain jargon anywhere it appears

The UI itself is the glossary. When you add a new metric / threshold / toggle / flag / chart, you also add its `?` help content - no shipping new technical surface without an in-UI explanation.

### 17. User-togglable options pattern

For decisions with two reasonable defaults (volume measured in shares vs dollars; benchmark broad-market vs sector; etc.), ship both as parameters on the same operation. UI provides a toggle. Per-operation params capture which mode was used.

This serves three goals:

1. Educational - users see how the choice affects results.
2. Operational - power users can explore.
3. Reproducibility - the captured parameter set fully describes the operation.

Distinct from these product toggles, use **feature flags** (default off) to decouple deploy from release - dark launch, gradual rollout, instant kill switch - for risky or incomplete features; remove the flag once proven, and track flag debt in `docs/STATE.md` (see `references/engineering-gates.md` section 7).

### 18. Working-agreement document discipline

A project-root `AGENTS.md` (cross-tool) plus `CLAUDE.md` (Claude-specific) captures all working agreements that apply to every PR:

- Brand and design rules.
- Code conventions (interface boundaries, testability requirements, what's reproducible).
- Observability discipline (logging, metrics, span instrumentation).
- Help-tooltip pattern.
- Terminology rules (strict vocabulary, no synonymising domain terms).
- Backend / frontend stack conventions.

Update these files in the same PR that introduces a new convention, not later.

### 19. Production-ready release checklist

For every project, maintain a _Production-ready release checklist_ in `docs/planning/production-readiness.md` - the explicit list of work between v0 and "real multi-customer SaaS that anyone can sign up for and pay us for." See `references/scaffold.md` for the full template. Categories: auth & identity, authorisation & multi-tenancy, billing & monetisation, security hardening, compliance & legal, operational, admin & support, product polish, brand & UX. This list is not required for v0; it is the catalog of _real engineering work_ between v0 and public-paying-customer launch.

### 20. Memory / context discipline

For long-running projects, maintain persistent memory that captures:

- The product / project context (what is this, who is the user, what phase are we in).
- The planning document locations (so a future session can resume cold).
- Working-agreement rules that apply across sessions (terminology, conventions).
- Decisions that aren't easily derivable from current code (the _why_ behind locked choices).

Update memory in the same conversation that introduces something memory-worthy. Don't let memory go stale. See `references/memory-and-state.md`.

---

## How to use this file in a new project

1. **Start the planning session.** Read this file first to get the user's defaults.
2. **For each decision area** (backend, frontend, auth, storage, etc.), open with: "Based on prior project patterns, the default would be X. Does that fit here, or should we revisit?"
3. **Diverge only when the new project's specifics demand it.** A real-time embedded firmware project rejects "Python spine" outright; a static marketing/content site rejects "FastAPI + Postgres." Use the divergence notes in each section.
4. **Update this file** when the user's preferences evolve. New synthesis options, new tooling preferences, new patterns - add them so future planning inherits them.

This file is a living artifact of the user's engineering taste. Treat it as a strong prior; ask before assuming; update it whenever the user explicitly changes course.
