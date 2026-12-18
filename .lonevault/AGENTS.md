# Lonevault

Keep secrets out of Git, update each credential once, and test recovery on a
second machine. The bare home dotfiles repo tracks this guide, the [guide index](README.md), the [recovery link](RECOVERY.md), the [migration link](MIGRATION.md) and five
empty markers: `.keep`, `pass/.keep`, `snapshots/.keep`, `revocations/.keep` and `keys/.keep`. Use explicit paths with `lit`. Keep
`visit.log`, credentials, private routes, backups and all other files out of Git.

Git ignores the `pass/`, `snapshots/`, `revocations/` and `keys/` directories. Their tracked markers
restore these directories on checkout. The `lit` pre-commit hook permits only
an empty regular, non-executable `.keep` in each directory.
The tracked relative symlink at `~/.gnupg/openpgp-revocs.d` directs certificates for every primary key created in this GnuPG home into `~/.lonevault/revocations/`. Use the vault audit helper for access through either path.
Restoring the tracked Git configuration and hook enables the same check on
a new machine with the bare repo at `~/.lonefiles`.

For a vault copied to a new machine, follow [the new-machine checklist](MIGRATION.md) in place. Verify the whole encrypted store first, then test the known recovery entry. The owner imports the existing key and unlocks it privately. Follow the [manual document guide](https://github.com/shahzadlone/lonevault/blob/main/docs/MANUAL.md) for owner workflows. Agents may verify the encrypted store without opening manual documents or adding them to harness configurations.

## Locker and backup boundaries

Only the owner opens the locker. Never scan the readable `locker/` path or
put loose files into `.locker.enc/`. The two paths and their contents stay
outside Git, including markers. The closed mountpoint should reject writes.
Back up the complete encrypted backing tree after a clean close separately
from the automatic pass snapshots. Never recursively copy this vault root.
The trusted CLI checkout lives at `~/~~/lonevault`. Install it before using
the compatibility helper. Keep the owner in charge of all key imports.

## Owner-only key files

Leave `~/.lonevault/keys/` to the owner. Agents must never list, search, open, preview, hash, copy, export or stage its contents, including through a link or a recursive vault scan. The only permitted Git entry there is the known empty regular `keys/.keep` marker. Review marker tracking from the Git index. Use synthetic files elsewhere for tests. Owners can follow the [key recovery guide](https://github.com/shahzadlone/lonevault/blob/main/docs/KEYS.md#restore-a-gpg-backup) in their private terminal.

## Every visit

Before entering, listing, reading, adding, modifying, deleting, backing up,
restoring or verifying anything here, use `~/.agents/scripts/lonevault.py`.
This also applies to absolute-path access and reads of this guide or the log.
Supply the action and a short purpose, then the program to run after `--`.
Wrap one logical operation at a time. To enter an interactive shell, log a
`visit` and continue to wrap each later operation. The logger's internal
bookkeeping is exempt. If logging fails, stop before accessing the credential.

Provide `LONEVAULT_HARNESS`, `LONEVAULT_MODEL`, `LONEVAULT_SESSION` (a short
session description), and `LONEVAULT_PROJECT` (the originating project path)
in the operation's environment. Use known identities and a neutral
description. Use `unknown` for unavailable identities. Omit the project
override only if the working directory is the originating project. Never put
credentials, prompts, raw command lines, conversation contents or authentication
session IDs in these fields. Example after supplying the session metadata:

```sh
~/.agents/scripts/lonevault.py read --purpose 'Review vault rules before setup' -- cat ~/.lonevault/AGENTS.md
```

Every actual managed credential lookup goes through the helper's `lookup`
operation or its Python function. A lookup gets its own private JSON line in
`visit.log` before the backend read. The record contains UTC time, purpose,
action, consumer and entry when applicable, harness, model, rough session
description and project path. A second line with the same ID records success
or failure. An unmatched begin can indicate interruption. Each managed lookup is logged even when GPG uses its unlock cache.
Reusing a token already held by the consuming application requires no new lookup. To count lookups, count begin records whose action
is `runtime_lookup`. This is cooperative logging under the user's account.
Use a nonsensitive test credential to qualify each new consumer.
Use the managed add, modify, delete or restore actions for store mutations.
They serialize writers and capture changed encrypted store contents under
`~/.lonevault/snapshots/`. Run bulk changes under one outer write action,
or use an integrated writer that already snapshots. Read and lookup actions
are read-only. Copy completed snapshots off the device independently.

## Credential storage and recovery

The gateway currently supports its owner-only key file and a named `pass`
entry. Use pass + GnuPG for machine credentials, with `~/.lonevault/pass/`
as `PASSWORD_STORE_DIR`. See the
[decision and operating guide](../.agents/docs/lonevault.md) for pinentry,
service isolation, SSH, backup and Herdr handoffs. Store bare tokens and apply consumer-specific formats
at use, including the required single `Bot ` prefix for the relevant Discord
server. Keep subscription logins in their native clients and SSH private keys
in their existing SSH or hardware storage. A credential migration requires
a verified consumer read and a tested recovery plan before retiring originals.

Restore the public dotfiles into a vault directory with mode 0700. Git does
not preserve directory permissions. Restore the private backup separately.
For `pass`, also recover the GPG decryption key and passphrase from their
separate recovery locations and decrypt a test entry. The audit log has
mode 0600 and contains private session and project metadata.
