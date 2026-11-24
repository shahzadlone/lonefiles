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

On 2026-11-24 the non-Flash gateway passed a streamed Pi tool round trip
using the Pi CLI bundled with OpenClaw. Subsequent verification covered all three
plain launchers, 48 canonical skills, the model pickers and a portable test extension.
See [Pi family setup](docs/pi-clients.md). The deployment reports a 262144-token maximum input.
Its effective Pi compaction target is 229376 under the shared 300000 policy.
Both native gateway aliases stop because their required APIs returned HTTP
400. Key rotation, vault migration and client qualification are documented
in the [gateway runbook](docs/gateway.md).

A subsequent inventory found OpenClaw already consuming 38 shared
skills in one profile. Its other checked profile listed bundled skills only.
The Gents default database inventory is unverified while the service is
offline. See the [harness verification](docs/verification.md).

No push or history rewrite is part of this rollout. Private runtime evidence
and retained originals remain outside this publishable tree.
