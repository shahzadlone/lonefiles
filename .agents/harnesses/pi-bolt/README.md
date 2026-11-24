# Pi-Bolt - future integration

No pi-bolt or pibolt executable was found on PATH during the 2026-11-18 inventory.
No package, profile, extension or authentication state was installed or changed.

Identify the actual fork/version and supported profile paths before adoption.
Reuse the Pi integration only for behavior documented as compatible in that
version. Keep Bolt-only settings and package/extension ownership explicit.
Qualify shared skill discovery, companion-resource access, instruction
precedence, preservation, idempotence and rollback independently. Do not infer
complete compatibility from the name or copy a free-token reserve as a 300K
used-token threshold.

Add a generator target only after the native baseline passes; the common
sources and skill format need no redesign for this future tool.

The OpenSec Pi-Bolt distribution documents a shared default `~/.pi/agent`
directory and identifies the upstream Pi release for each build. Test its
profile-directory override and tool/skill behavior on an isolated copy before
using it for the same gateway. The Pi qualification covers the bundled Node
CLI on this machine. [Pi-Bolt documentation](https://pi-bolt.opensec.in/docs/)
