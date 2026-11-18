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
| Private personal skills | 2 outside .agents; native links untracked; portability path checks pass |
| Relocated scripted skill | Helpers byte-identical; 279 + 29 + 4 + 63 = 375 tests pass |
| Native field merge | 300K Claude/Codex controls; unrelated values preserved; reapply byte-idempotent |
| Codex 0.169.0 | Strict startup, native skill/config API and authenticated resource smoke pass |
| Claude 2.1.325 | Local 300k report and all 46 skill names pass; authenticated smoke pending reset |
| Kimi Code 2.6.3 | Upgrade/doctor pass; live session pending login and host watcher availability |
| Gents 0.18.5 | 46 import/reimport, AgentContext binding and source-resource checks pass in isolated runtime |
| Gents cleanup | Fixture server stopped; temporary identity/database removed; default runtime untouched |
| Pi and Pi-Bolt | Not installed; qualification recipes only |
| Final Opus review | Exact Opus 5.5 xhigh pending the authorized usage reset |

No actual 300K-boundary, summary-quality, cost or recovery benchmark ran. No
whole client directory, private settings, archive, transcript or authenticated
state was published. No push, history rewrite or Rust build was performed.

Old implementations and configuration are retained privately pending final
approval. The active generated native instruction files and discovery links
remain required. Detailed diagnostics, source manifests and review metadata
are private outside this tree; this report is curated evidence, not a transcript.
