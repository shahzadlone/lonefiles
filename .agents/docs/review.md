# Independent review

## Evidence and scope

The initial architecture review completed on 2026-11-18 as claude-opus-5-5 at
xhigh, with 94 web research calls. The implementation review then independently
examined the public snapshot through f93b923 using the same exact model/effort.
It read all 46 current skill entries in bounded chunks, inspected source and
native artifacts, and made 20 primary-source research calls (16 fetches and
four searches). Process exit was 0 and the final result was not an error.
Native effort status and response metadata support model/effort attribution.

Only public inputs and curated receipts were provided. The reviewer had no
shell, connected MCP, private configuration, private archives or raw session
history. Raw runtime logs/review transcripts remain outside this tree. The
review's live-state conclusions depend on supervising native-client receipts.

## Findings and resolutions

The full review found no blocking or high-severity defects and five medium
findings. Fixes were authorized by the existing implementation request; no
additional approval was needed for these reversible changes.

| Finding | Resolution |
| --- | --- |
| Live installer registry and automatic updates could overwrite curated skills | Retired exact lock into provenance; original retained privately; find-skills fetches project-scoped scratch candidates for reviewed integration |
| Claude and commit evidence was stale | Updated from successful native tool results and current commits; failed Read attempt remains a failed test |
| Global guidance referred to temporary handovers | Reduced to README/STATE entry; folded completed records into durable docs and regenerated native output |
| Dependencies used Claude-only aliases | Portable workflows use canonical names; explicit native alias manifest, canonical links, manual compatibility launchers and dependency/resource checks added |
| Design Context depended on a Copilot file | Shared .impeccable.md and loaded instructions are authoritative; existing Copilot content is optional; malformed sentences repaired |

Additional improvements: npm dependency lock with lifecycle scripts disabled,
no empty backups on a no-op merge, explicit project/profile precedence and
pinned Codex clamp evidence, clearer reference indexes, linked background
research, removal of missing block-file claims and decorative Unicode banners,
and consistent optional metadata-check handling.

The reviewer also listed Kimi, Gents production and absent Pi clients as live
gates. The accepted scope qualifies actual installed integrations incrementally:
Gents was deliberately tested in an isolated fixture; no default runtime was
adopted. Pi/Pi-Bolt were future integrations at the time of this review. The user explicitly deferred
Kimi live testing and its legacy retirement. These limitations remain visible.
The suggested extra approval for fixes was unnecessary under the user's scope.
The suggested HOME override for atomic global staging was not adopted; direct
qualified generation, exclusive maintenance and private rollback remain the
chosen method. Vendor preamble wording and possible global/project duplicate
loading inside this configuration directory are documented limitations.

## Closing review

The closing Opus 5.5 xhigh review completed successfully on 2026-11-18 with
no blocking, high or medium issues. Response metadata again identifies
claude-opus-5-5; process exit 0 and is_error false. The closing pass made 52
Read, 26 Grep, seven Glob and four WebFetch calls against the public snapshot.
It confirmed each M1-M5 resolution and accepted the explicit scope deferrals.

The remaining low-severity notes were addressed: original leading indentation
was restored on 337 nested bullets in 29 files without changing their text or
code fences; portable dependency validation rejects native alias names; the
design-context description and upstream naming now match the library. The
wrapper now prefers the locked runtime over a global PATH installation. A
headless source-fetch fallback is documented. Final status text and staged
checks were refreshed after the review, as requested by the reviewer.

Remaining limitations are explicit: multi-file generation is not atomic, the
vendor preamble is retained, and work inside this configuration directory may
load global plus project guidance. The colon-separated legacy Claude launcher
belongs to this Linux/WSL profile. Native Windows adoption needs its own
qualification; the canonical shared skill names are portable.

Only the user can authorize retirement. Active generated instruction files,
canonical links, compatibility launchers and archival provenance remain in
use. All Kimi legacy client/data/rollback copies remain excluded while live
qualification is deferred.
