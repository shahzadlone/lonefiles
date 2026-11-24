# Pi-Bolt

Start `pi-bolt`. Release 1.3.0 is built from Pi 1.6.0 and reads the same
`~/.pi/agent` settings, skills, OAuth store and model picker as the standalone
Pi 1.6.0 installation. Use the [Pi fragment](../pi/settings.json) for edits.
Avoid editing native settings concurrently in both clients. The binary and
its runtime files belong under `~/.pi-bolt` outside dotfiles.

Check the upstream Pi version reported by `pi-bolt --version` on upgrades.
A small extension command and a live gateway tool call were verified on
this build. Test larger extension dependencies on both runtimes.
[Family runbook](../../docs/pi-clients.md), [Pi-Bolt configuration](https://pi-bolt.opensec.in/docs/configuration.html)
