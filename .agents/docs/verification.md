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
| Shared skill library | 48 unique portable entries pass metadata, syntax and resource checks |
| Lource consolidation | 83 offline helper tests pass. All 18 external reference files match the originals. Six checks cover environment and CLI data directory selection across the three ledger consumers |
| Relocated scripted skill | Helpers byte-identical; 279 + 29 + 4 + 63 = 375 tests pass |
| Native field merge | 300K Claude/Codex controls; unrelated values preserved; reapply byte-idempotent |
| Codex 0.169.0 | Fresh native catalog lists 48 shared skills and five system skills. The original rollout verified config and an authenticated resource read |
| Claude 2.1.331 | Fresh native catalog registers all 48 `my:` skills and three legacy launchers. A live Skill call loaded `my:handover` and Read returned its template through the plugin link. The original rollout verified 300k on 2.1.325 |
| Kimi Code 2.6.3 | Upgrade/doctor pass; live session deferred by user; login and watcher capacity remain prerequisites |
| Gents 0.18.5 | 46 import/reimport, AgentContext binding and source-resource checks pass in isolated runtime |
| Gents cleanup | Fixture server stopped; temporary identity/database removed; default runtime untouched |
| Gents default database | Existing local data; the read-only Skill query could not reach the service. Contents unverified |
| OpenClaw 2026.2.9 | Default profile lists 38 eligible links to canonical public skills and 49 bundled entries. A second profile lists only bundled entries |
| Pi and Pi-Bolt | Future clients on November 18. See the November 24 qualification below. |
| Final Opus review | Full and closing exact-model xhigh audits complete; no blocking/high/medium issues remain |

On 2026-11-24 the Pi CLI bundled with OpenClaw was qualified on the new
Chat Completions gateway. Its loader found the common instructions and all
48 canonical skills. An actual model-driven tool read and a local companion
resource check passed. Native gateway compatibility and the per-model context
budget are recorded in [model routing](gateway.md).

Later on November 24 the standalone Pi 1.6.0, matching Pi-Bolt 1.3.0
and OMP 19.1.1 each returned the expected fixture from a GLM tool call.
All three returned independent live Opus 5.5 and GPT-6.2 Astra replies with
the intended provider/model. Within one running RPC process per client, the
model picker selected GLM, Anthropic and OpenAI Codex successively. Each
registered the same small TypeScript extension and exposed all 48 canonical
skill commands. Each used its native read tool to open the shared frontend
typography reference and returned its first level-two heading. A local probe
saw the new portability guidance in Pi and Pi-Bolt's assembled system prompts
and in OMP's outgoing GLM payload before transmission. Only the assertion
was recorded. These tests did not exhaust a subscription or benchmark a
compaction boundary. [Pi family guide](pi-clients.md)

After consolidating Lource, a fresh Codex session opened the shared standup
entry and both companion guides. Claude Opus 5.5 invoked `lource-standup`
and read the same two guides with zero tool errors after its usage reset.
Both checks used only shared skill files. A separate local query read all
2,474 ledger records using the explicit ledger path and an empty test data
directory.

The follow-up inventory compared the retained 38 shared skill directories and
12 personal Claude directories with the then-separate public and private libraries.
All original directory names were accounted for, including the two duplicate
entries. OpenClaw contributed 38 links to existing sources. The inspected
Windows Codex user skill root contained only system skills. Claude's local
synced catalogs held 13 distinct names across two copies. Plugin installations
and synced catalogs keep their native update paths.

A filename scan of WSL user projects found 10 skill entries across five
project-level directories, with nine distinct names. One name also appears in
the public library. These directories have project scope. The scan skipped
dependency, build and cache trees. The counts describe the checked locations.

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
