# Engineering gates - the expert-practice checks the loop enforces

Depth for the production-grade gates referenced from SKILL.md and the loop. These are the practices that separate "code-complete" from "production-ready." Apply each when it is RELEVANT to the stage (a pure-frontend tweak skips migrations; a no-PII utility skips most privacy mechanics) - relevance is judged, never used as an excuse to skip a check that does apply.

## 0. Risk-tier the gate (so it survives contact with real work)

The Hard Gate is heavy on purpose, but a gate that is too heavy for the change gets bypassed - and a bypassed gate is worse than a right-sized one. Scale the RIGOR to the change's risk, never the integrity:

- **Trivial change** (one-line fix, copy edit, comment): a test that would have caught the bug, the touched-area + critical-smoke manual checks, a scoped audit, a 2-minute reflect, a commit. Minutes, not an hour.
- **Standard feature:** the full loop and full Hard Gate.
- **High-risk change** (auth, payments, migrations, data deletion, infra, public input): the full loop PLUS the security, migration, rollback, and (where relevant) privacy gates below, and an extra adversarial review pass.

Right-sizing changes the DEPTH of each check, never WHETHER testing/audit happen. "Too small to test" is never true (rule 2). What is automatable MUST be automated (see section 13) so the cheap gates cost nothing and only the genuinely-manual gates spend human/agent time. Automating a check is additional - it never replaces the unit + integration tests, and any UI element Chrome DevTools can exercise is always hand-tested. Any genuinely-manual check not run in a given stage is logged as not-run-with-reason, surfaced to the user as a WARNING, mirrored in `docs/STATE.md`, and resolved SOON - never silently carried forward; a growing not-run list is itself a gate concern.

## 1. Definition of Ready (entry gate, not just exit)

A stage may START only when: its acceptance criteria are written and user-confirmed; its dependencies (prior stages, decisions, credentials, data) are satisfied; and blocking questions are answered, not parked. If it is not ready, resolve or re-sequence first - do not start a stage you cannot finish. (The Hard Gate is the exit; this is the entry.)

## 2. Security and threat modeling (per feature, not deferred)

Security decisions are made IN the loop, feature by feature - not deferred to the production-readiness catalog. For any stage touching auth, user data, external/user input, payments, admin, file upload, network calls, secrets, or permissions:

- **Threat model the surface:** assets (what is worth attacking), trust boundaries (where untrusted meets trusted), abuse cases (who attacks this and what they want), mitigations, and residual risks. Record in `docs/SECURITY.md` or the stage notes.
- **Secure defaults:** validate + normalize all input at the boundary; encode output for its sink (XSS/SQLi/SSRF/path-traversal/deserialization); authorize every entity access (not just authenticate); deny by default; never log secrets or raw PII.
- **Run the installed `/security-review` skill** on any change touching auth, input handling, file I/O, secrets, or external calls, in addition to the Codex/Claude audit.
- Gate: threat model updated + secure-defaults verified + `/security-review` clean for risky surfaces.

## 3. Dependency and supply-chain hygiene

Adding a dependency is one of the highest-risk routine actions. Before adding/upgrading one: justify it (is std-lib or an existing dep enough?), and check its license compatibility, maintenance health, and known CVEs. After: commit the updated lockfile in the SAME commit. In CI: run SCA (`pip-audit` / `osv-scanner` / `npm audit --audit-level=high`), secret scanning (gitleaks), license scanning, and stale-generated-client checks; produce an SBOM for release artifacts and scan container images. A new dependency with an incompatible license or an unpatched critical CVE blocks the stage. Gate: new/upgraded deps vetted, lockfile committed, SCA clean.

## 4. Database / schema migration safety

For any schema or data migration: write AND test the down-migration (or document why it is irreversible). Follow expand/contract - add new, backfill, switch reads, drop old across SEPARATE deploys; never a destructive change in the same release as the code that depends on it. Estimate lock time; plan the backfill; dry-run against production-like data. A data-destroying or irreversible migration requires an explicit backup + user sign-off (it is irreversible - rule 1). This operationalizes the skill's own "reversibility shapes risk tolerance" value. Gate: migration has a tested rollback path + expand/contract + backup-and-sign-off for destructive changes.

## 5. Observability outcomes (not just emission)

Emitting logs/metrics/spans is necessary but not sufficient - telemetry no one looks at is just cost. For each new user-facing or scheduled surface: define at least one SLI and a target SLO (e.g. p95 latency < X, error rate < Y); wire at least one dashboard query or saved log search; wire one alert/SLO candidate where applicable; and write a runbook note (what to check, how to roll back) for the expected failure modes. Gate (backend/user-facing/scheduled work): success/failure signals + one dashboard-or-search + alert candidate + runbook note exist.

## 6. Rollback and release reversibility

For any change that ships to a running environment, state the rollback BEFORE shipping and confirm it works: revert-commit + redeploy, the down-migration, or flip the feature flag off. A change you cannot cleanly undo is not shipped without explicit sign-off. Gate (deploying stages): rollback path stated and verified.

## 7. Feature flags

Flag risky or incomplete features behind a runtime flag (default off). This decouples deploy from release, enables dark launches and gradual rollout, and gives an instant kill switch (pairs with the rollback gate). Remove the flag once the feature is proven; track flag debt in `docs/STATE.md` like any other debt. This is the operational sibling of the taste prior's "user-togglable variants" pattern.

## 8. Accessibility (concrete bar + automated gate)

For UI stages, meet WCAG 2.1 AA (target 2.2 AA) for the touched surface: keyboard-only path, logical focus order + visible focus, accessible names/roles/semantics, sufficient contrast, reduced-motion honored. Run an automated a11y check (axe-core / Lighthouse a11y / pa11y) in CI that gates the merge, AND do manual keyboard + screen-reader + reduced-motion verification as a TESTING_CHECKLIST item (use the /audit and /harden skills). "Accessible" is a measured bar here, not an aspiration. Gate (UI stages): WCAG AA on the touched surface, automated a11y check green, manual a11y checklist items passed.

## 9. Performance budgets (real numbers, set at Bootstrap)

A budget with no number is not a budget. At Bootstrap, write explicit budgets for THIS project (e.g. mobile LCP < 2.5s, INP < 200ms, CLS < 0.1, JS bundle < N KB gzipped, backend op p95 < M ms) into `docs/SPEC.md` or `docs/planning/`, and encode them as CI-enforced thresholds (Lighthouse CI on previews, bundle-size checks, pytest-benchmark). Failures gate the merge. "Fast" is a number, not a vibe.

## 10. Privacy and PII (per feature)

The decisions that create privacy debt (what to log, store, or send to third parties) are made feature by feature. For any stage touching personal/sensitive data: identify what PII it collects; minimize collection (do not collect what you do not need); ensure structured logging redacts PII/secrets; state retention + deletion/export path; and flag anything needing a consent/lawful-basis decision. Data you should not have is a finding. Keep a running data inventory (categories, purpose, retention, processors, PII-in-logs policy, analytics/cookie policy) in `docs/SECURITY.md` or a `docs/privacy.md`.

## 11. API contracts and versioning

Treat a shipped API schema as a contract. Keep the `/v1/` path prefix; auto-generate the OpenAPI schema and the typed client; in CI, diff the schema against the base and FAIL on an unannounced breaking change. A breaking change to a shipped endpoint requires a new version path + a deprecation note (never an in-place break). Keep error-envelope shape, pagination/filtering conventions, and idempotency keys (for mutating endpoints) stable. Gate (API stages): OpenAPI regenerated + diffed; breaking changes have an ADR + version/deprecation plan; generated client fresh.

## 12. Release and versioning

Cutting a release (not every stage) is its own checklist: bump the SemVer version (breaking -> major); move `docs/CHANGELOG.md` `[Unreleased]` entries under the new dated version; tag the commit (`vX.Y.Z`) from protected main; record migrations, feature-flag state, rollback path, and operator/user-facing notes; build immutable artifacts. Stamp the deployed app with its version + git sha (ties into reproducibility).

## 13. CI/CD governance (machine-enforce the gate)

The Hard Gate must not live only in this prompt - a prompt-only gate is the one that gets skipped at 2am. Mirror the cheap gate boxes as REQUIRED CI checks with branch protection so neither a human nor a tired agent can merge around them:

- Protect the default branch: required status checks (lint, typecheck, tests, SCA + secret scan, build, migrations check, and perf/a11y budgets where relevant); no direct pushes except logged emergencies; CODEOWNERS + required review for risky areas.
- Work on a feature branch per stage - never run the loop directly on the default branch.
- Pre-commit hooks run the fast checks locally; the same checks run in CI (`pre-commit run --all-files`).
- Automate every check that CAN be automated, so the manual gates (visual QA, threat modeling, judgment) are the only human cost.

## 14. Flaky tests

Flaky tests are bugs, not nuisances. A test that fails intermittently is NEVER fixed by a blind retry to make the gate pass - investigate the race/timing/ordering cause. Tests must be deterministic: control clocks, seeds, and async ordering (the reproducibility discipline gives you the seeds). A flake that cannot be fixed immediately is a P1 finding: quarantine it EXPLICITLY (tagged, an owner, a tracking stage in `docs/STATE.md`, an expiry), keep coverage via an alternate check, and never delete or silently skip a test to go green. A green achieved by re-running a flaky test is a gate failure.

## 15. Spikes (handling genuine unknowns)

Not every unknown is a buildable stage. A SPIKE is a timeboxed, explicitly-throwaway investigation to resolve an unknown (feasibility, library choice, a perf question) BEFORE a stage can be framed. A spike is exempt from the full Hard Gate (its output is knowledge, not shippable code) BUT: it is timeboxed; its code is marked throwaway and is deleted or quarantined (never silently promoted to production); and its CONCLUSION is recorded (an ADR, a roadmap update, or a newly-framed stage). The exemption is the conclusion-capture, not a license to ship untested code.

## 16. Long-running and parallel work

One stage in flight is the default (focus + clean state). Genuinely independent stages MAY be parallelized only if each keeps its own branch and its own full Hard Gate, and `docs/STATE.md` tracks each separately - never let two in-flight stages share a working tree. Long-running operations (large backfills, background Codex reviews) run detached; continue other safe work and reconcile when they finish, rather than blocking idle.

---

Each gate above maps to a Hard Gate checkbox in SKILL.md (applied when relevant). When a gate does not apply to a stage, say so explicitly in the stage notes ("no schema change - migration gate N/A") rather than leaving it ambiguous - an unstated skip reads as an oversight.
