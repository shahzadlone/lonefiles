# Current state

The shared configuration rollout is implemented and verified. Full and closing
Opus 5.5 xhigh reviews are complete; no blocking/high/medium issues remain.
The final low-severity cleanup and staged checks pass. Architecture, operations,
methodology, research and review results are linked from README; completed
handover documents were consolidated.

Verified: 48 shared skills, 458 existing helper tests,
eight validator guard fixtures, Codex/Claude discovery and authenticated
resource reads, native 300K controls, observed Claude compaction and legacy
command compatibility. See [verification](docs/verification.md) for limits.

Claude Code now exposes shared skills as `/my:<name>` through one local
plugin. The three manual legacy commands retain their original names.

Lource and its standup workflow are maintained with the other skills. Their
database and historical references live in Lource's private data directory.
Restoring dotfiles restores the workflows. Restore the data directory
separately for historical lookups.

The remaining user decision is whether to delete retained old skill/config
copies. Active native files, canonical links, compatibility launchers and
provenance remain required. No deletion is authorized by a model review.

Kimi live testing is deferred by the user; preserve all its legacy client,
data and rollback copies. Gents production was not adopted; its isolated
fixture passed. Plain Pi, Pi-Bolt and Oh My Pi are installed.

On 2026-11-25 the gateway moved to a replacement deployment using the existing
key. All three API probes returned the requested model. Pi, Pi-Bolt and OMP
each completed a live read-tool round trip. The verified maximum input is
524288 tokens and the effective compaction target is 300000. See the
[gateway runbook](docs/gateway.md) and [Pi family setup](docs/pi-clients.md).

A subsequent inventory found OpenClaw already consuming 38 shared
skills in one profile. Its other checked profile listed bundled skills only.
The Gents default database inventory is unverified while the service is
offline. See the [harness verification](docs/verification.md).

No push or history rewrite is part of this rollout. Private runtime evidence
and retained originals remain outside this publishable tree.

The selected machine credential store is pass + GnuPG under Lonevault.
Backend selection is approved; live
gateway cutover, service isolation and restore qualification are pending.
See the [decision and operating guide](docs/lonevault.md).
