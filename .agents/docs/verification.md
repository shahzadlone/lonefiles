# Rollout verification

Checked on 2026-11-18. This document records completed checks and explicit gaps;
version/help output and source inspection alone are not live compatibility.

| Check | Result |
| --- | --- |
| Original staged changes | 16 paths reviewed; baseline f99ee8a; private SSH rule externalized |
| Structure publication | dcb9ba1; 243 intended paths scanned; no credential-pattern findings |
| Rulesync 43.9.1 | Project pilot, global dry-run allowlist, generation and idempotence pass |
| Missing/invalid sources and drift | Refused/detected; fixture rollback restored exact bytes |
| Linked output guard | Refused; unmanaged fixture sentinel unchanged |
| Mandatory policies | Original secret safeguards retained; Rust section preserved |
| Public skill library | 46 unique portable entries; metadata, syntax and local links pass |
| Private personal skills | 2 outside .agents; native links untracked; portability path checks and 83 existing helper tests pass |
| Relocated scripted skill | Helpers byte-identical; 279 + 29 + 4 + 63 = 375 tests pass |
| Native field merge | 300K Claude/Codex controls; unrelated values preserved; reapply byte-idempotent |
| Codex 0.169.0 | Strict startup, native skill/config API and authenticated resource smoke pass |
| Claude 2.1.325 | Local 300k, 46 canonical commands plus two manual legacy launchers, and authenticated resource smoke pass |
| Kimi Code 2.6.3 | Upgrade/doctor pass; live session deferred by user; login and watcher capacity remain prerequisites |
| Gents 0.18.5 | 46 import/reimport, AgentContext binding and source-resource checks pass in isolated runtime |
| Gents cleanup | Fixture server stopped; temporary identity/database removed; default runtime untouched |
| Pi and Pi-Bolt | Not installed; qualification recipes only |
| Final Opus review | Full and closing exact-model xhigh audits complete; no blocking/high/medium issues remain |

Claude review compaction was observed at 272460 tokens with an explicit 300K
window, reducing context to 17720. No controlled exact-300K-boundary, summary-
quality, cost or recovery benchmark ran. No
whole client directory, private settings, archive, transcript or authenticated
state was published. No push, history rewrite or Rust build was performed.

Old implementations and configuration are retained privately pending final
approval. The active generated native instruction files and discovery links
remain required. Detailed diagnostics, source manifests and review metadata
are private outside this tree; this report is curated evidence, not a transcript.


Claude's per-model precedence was checked with a temporary 350K top-level
window and a 300K Opus entry: the local diagnostic selected 300K. No persistent
settings were changed by that probe. Codex base defaults were re-read as
300000 after removing a temporary profile fixture. The app-server diagnostic
does not accept --profile in 0.169.0; profile precedence was not claimed as a
live test. The profile file was removed and the native defaults preserved.


Closing publication checks cover 256 explicit paths with zero credential-
pattern findings and no staged whitespace errors. Eight negative/positive skill
validation fixtures cover missing dependencies/resources and alias collisions.
Nested bullet hierarchy was restored to the previously reviewed indentation;
only leading whitespace changed. Final native generation and source checks
passed after the doc fold and review fixes.
