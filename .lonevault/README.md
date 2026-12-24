# Lonevault on this machine

Read [the local access rules](AGENTS.md) before operating on this vault.
The [Lonevault project](https://github.com/shahzadlone/lonevault) owns the CLI,
illustrations, tests and runbooks. The local checkout is `~/~~/lonevault`.
The shared harness adapter calls the same implementation as `lonevault`.

| Task | Guide |
| --- | --- |
| Initialize or rotate a pass entry | [CREDENTIALS.md](https://github.com/shahzadlone/lonevault/blob/main/docs/CREDENTIALS.md) |
| Understand the two GPG pairs and key backups | [KEYS.md](https://github.com/shahzadlone/lonevault/blob/main/docs/KEYS.md) |
| Edit an encrypted note or import a PDF | [MANUAL.md](https://github.com/shahzadlone/lonevault/blob/main/docs/MANUAL.md) |
| Set up and restore the locker with its own passphrase | [OPTION_D.md](https://github.com/shahzadlone/lonevault/blob/main/docs/OPTION_D.md) |
| Understand the two locker paths | [LOCKER.md](https://github.com/shahzadlone/lonevault/blob/main/docs/LOCKER.md) |
| Plan snapshot retention and off-device copies | [BACKUPS.md](https://github.com/shahzadlone/lonevault/blob/main/docs/BACKUPS.md) |
| Rebuild a store or replace a machine | [Recovery](RECOVERY.md) and [migration](MIGRATION.md) |

The local `pass/` contains encrypted entries. The separate `locker/`
mountpoint must be verified before use. Keep `.locker.enc/`, `snapshots/`,
`revocations/`, `keys/` and the visit log private. Never copy the whole root.
