# Lonevault backup and recovery

Use this procedure before the first production migration, when a recipient or device changes, and when restoring onto another machine. Keep the actual backup destinations, recipient fingerprints and private inventory in your own recovery records. This document is public.

## What to keep

| Where | Contents |
| --- | --- |
| Bare dotfiles (`lit`) | Public rules, this guide, both empty markers, resolver code, public consumer references and the two GPG cache settings. A checkout restores the layout. |
| Private pass store | One entry per independently issued machine token. Store the bare value on the first line. The inference key uses `ai/gateway/inference`. Discord bots use `discord/bots/<role>`. The Discord adapter adds the single required `Bot ` prefix. OpenClaw uses `openclaw/gateway/token` and, if configured, `ai/providers/moonshot/api-key`. A Kimi subscription login is separate from such an API key. |
| Encrypted data backup | The complete `~/.lonevault/store/` tree, including all hidden and nested `.gpg-id` recipient files and any signatures. Also back up the private route and inventory of issuers, consumers and rotation steps in encrypted storage. Include separately encrypted documents if used. Entry names and routing metadata can be sensitive. Decide separately whether to retain private audit logs. |
| Independent recovery kit | A usable, passphrase-protected private GPG encryption key, or a separately held recovery private key whose public key was included as a recipient of every relevant entry. Keep the public key and verified fingerprint for identification, plus a protected revocation certificate. Keep unlock material separately from the key backup. |
| Existing owners | Use each harness's subscription login on a new machine. SSH stays in `~/.ssh/` or its hardware signer. Enroll a replacement device key where possible. A non-reissuable SSH key needs its own protected backup or spare authenticator. |

## First setup in a private terminal

1. Choose an independently recoverable encrypted destination for versioned store snapshots, and a separate protected location for the key backup. An encrypted removable drive kept offline is one option. Verify you can unlock the destination independently of Lonevault.
2. Import your existing private GPG encryption key from trusted media or run `gpg --full-generate-key`. Choose a key with an encryption subkey and a strong passphrase. Use `gpg --list-secret-keys --with-subkey-fingerprint` locally to find the primary fingerprint and check for a usable encryption subkey marked `[E]`. Keep private keys and passphrases in your terminal or pinentry. The public fingerprint is enough to initialize the store.
3. On a fresh machine, set a private umask before checking out the vault markers. Ensure the vault root, store and GnuPG directory are owned by you and mode 0700. Git does not restore directory permissions. Set up the audit helper and read the vault rules before other vault operations.
4. Initialize only the new, empty store. On an existing store, `pass init` can change recipients and re-encrypt entries. Use the restore procedure below for an existing backup.

The examples below use a private interactive shell. For an agent-run operation, supply that agent's actual harness, model, short session description and originating project instead. The fingerprint prompt takes a public identifier.

```sh
umask 077
export LONEVAULT_HARNESS=human LONEVAULT_MODEL=none
export LONEVAULT_SESSION='Vault setup or recovery' LONEVAULT_PROJECT="$PWD"
vault="$HOME/.agents/scripts/lonevault.py"
store="$HOME/.lonevault/store"
"$vault" read --purpose 'Read vault rules' -- cat "$HOME/.lonevault/AGENTS.md"
read -r -p 'Public GPG primary fingerprint: ' recipient
"$vault" add --purpose 'Initialize new password store' -- env PASSWORD_STORE_DIR="$store" pass init "$recipient"
"$vault" add --purpose 'Create harmless restore check' -- env PASSWORD_STORE_DIR="$store" pass insert recovery/check
```

Use a harmless single-line test value for `recovery/check`. Record its expected value independently. After a successful restore drill, insert real credentials through the same audited `add` operation and the native `pass insert` hidden prompt. Keep values out of command arguments and chat. Rotate a key previously shared in chat at its issuer. Migrate one consumer at a time, verify its identity and a successful audited lookup, and keep the prior working route available during verification.

## Make two independently recoverable copies

**Store snapshot.** Mount and unlock the chosen encrypted backup medium. Confirm it is mounted at the expected location, has enough space and is writable. In the following commands, set `snapshot` to a **new** dated directory on that mounted medium. With the helper and environment from above, these commands make an archive of the store without decrypting entries. Run while the store is idle. If a write fails, keep previous backups and repeat in a new directory.

```sh
mkdir -m 700 -- "$snapshot" &&
  "$vault" backup --purpose 'Archive complete encrypted store' -- tar -cf "$snapshot/store.tar" -C "$HOME/.lonevault" store &&
  (cd "$snapshot" && sha256sum store.tar > store.tar.sha256)
```

On macOS use `shasum -a 256` where this guide uses `sha256sum`. The checksum detects accidental damage. Keep the medium under your control. The tar archive itself adds no encryption. Back up any private routing file and interim file-backed credentials through your protected backup process as well. Take another snapshot after each insertion, recipient change or rotation. Retain a version offline where a failed sync or deletion on the workstation cannot erase it.

**Key backup.** For an exportable software key, mount a separate protected destination. Set `key_backup` to a new private directory there and keep your chosen public primary fingerprint in `recipient`. Use GnuPG's output option so private key bytes never appear in the terminal. Confirm both commands succeed, then unmount the medium. Keep the passphrase or its offline recovery instructions in separate custody.

```sh
mkdir -m 700 -- "$key_backup" &&
  gpg --armor --output "$key_backup/recipient-public.asc" --export "$recipient" &&
  gpg --armor --output "$key_backup/recipient-secret.asc" --export-secret-keys "$recipient"
```

A hardware key or a GPG stub may have no exportable private decryption material. Use a separately enrolled recovery recipient or the original protected offline key in that case. A public key, revocation certificate or stub cannot decrypt the store. Only a clean restore proves the backup works.

## Restore drill and new-machine recovery

1. Use a clean account or machine with its own home and GPG agent. Install GnuPG, pinentry, pass and the dotfiles helper. Set `umask 077` before restoring public dotfiles. Use the audited rules read from the setup example. Point `snapshot` and `key_backup` to the trusted backup copies. Leave the working vault untouched.
2. In the trusted private terminal, import the secret key with `gpg --import "$key_backup/recipient-secret.asc"` or connect the enrolled recovery device. Compare the fingerprint with your independent record and confirm the encryption subkey is available. Unlock through pinentry.
3. On the clean destination, verify the snapshot and restore it into the vault containing just its public files and empty store marker. Extract only an archive you created and trust. Preserve restrictive permissions. Avoid extracting over an initialized store.

```sh
(cd "$snapshot" && sha256sum -c store.tar.sha256) &&
  "$vault" restore --purpose 'Restore trusted store into clean profile' -- tar -xf "$snapshot/store.tar" -C "$HOME/.lonevault" store
```

4. Test the expected harmless value through the real helper. In Bash, this checks the producer's exit status and compares with the reference without printing the retrieved value. Enter only the harmless marker at the prompt.

```sh
read -r -p 'Expected harmless restore check: ' expected
( set -o pipefail
  env PASSWORD_STORE_DIR="$store" "$vault" lookup --purpose 'Verify restored canary' --consumer restore-drill --entry recovery/check |
    EXPECTED="$expected" python3 -c 'import os,sys; sys.exit(sys.stdin.buffer.read() != (os.environ["EXPECTED"]+"\n").encode())'
)
```

5. A zero exit status confirms the canary matched. Restore private routing separately. Run one intended consumer with a harmless check or a least-privilege credential and confirm the corresponding begin/success audit pair. Start with OMP for inference. Recheck any independent recipient groups with their own canaries. Record the snapshot date and drill outcome privately. Test after key changes and before relying on a replacement machine.
6. Reissue or revoke credentials at their issuers if a device, recipient or backup was exposed. Re-encryption changes future access to the store. Older snapshots and any previously copied bearer tokens still exist. Retire old copies only after validating the replacement.

See the [vault rules](AGENTS.md), [design and tradeoffs](../.agents/docs/lonevault.md), [gateway migration](../.agents/docs/gateway.md), [pass documentation](https://www.passwordstore.org/) and [GnuPG key management](https://www.gnupg.org/documentation/manuals/gnupg/Operational-GPG-Commands.html).
