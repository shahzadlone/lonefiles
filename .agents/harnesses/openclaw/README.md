# OpenClaw

OpenClaw 2026.2.9 is installed under a version-managed Node installation.
Check that installation as well as the current shell's PATH when taking an
inventory. Each profile has its own managed skill directory and workspace.

On 2026-11-18, `openclaw skills list --json` reported 38 eligible personal
skills and 49 bundled skills in the default profile. All 38 managed entries
were individual links to the matching directories under `~/.agents/skills/`.
The eight skills adopted from Claude did not appear. A second configured
profile reported only the 49 bundled skills. Both checks used the installed
CLI and loaded the respective profile.

For portable discovery, merge the [native settings fragment](openclaw.json)
into each intended profile's private config. Append `~/.agents/skills` once
to `skills.load.extraDirs`, preserving other directories and settings.
On restore this exposes newly added shared skills without per-skill links.
Workspace, managed and bundled skills win same-name collisions over extra
directories in 2026.2.9. [OpenClaw skill settings](https://docs.openclaw.ai/tools/skills-config)

On 2026-12-08, isolated default and named profiles using this fragment and
zero managed links each listed all 48 shared skills as eligible. The control
without the fragment listed zero personal skills. Both profiles reported
the canonical directory for `handover`, from which the companion template
was read. This checked CLI discovery and resource resolution. Live profile
migration and inference are separate checks.

OpenClaw has no instruction generation target in this setup. To recheck a profile, run
`openclaw --profile <name> skills list --json` and compare each managed entry
with the canonical library. The inventory covers discovery and eligibility.
Model invocation and companion-resource access were not exercised.
