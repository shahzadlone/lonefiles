# Lonevault backup and recovery

Use this procedure before the first production migration, when a recipient or device changes, and when restoring onto another machine. Keep the actual backup destinations, recipient fingerprints and private inventory in your own recovery records. This document is public. Document the machine credential workflow here. Omit personal account inventories and private backup locations.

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
3. On a fresh machine, set a private umask before checking out the vault markers. Ensure the vault root, store and GnuPG directory are owned by you and mode 0700. Git does not restore directory permissions. On a personal clean account, pre-create private directories before checkout with `install -d -m 700 "$HOME/.gnupg" "$HOME/.lonevault" "$HOME/.lonevault/store"`. If the checkout has already been performed, confirm these paths are real directories you own and correct their modes. Set up the audit helper and read the vault rules before other vault operations.
4. Initialize only the new, empty store. On an existing store, `pass init` can change recipients and re-encrypt entries. Use the restore procedure below for an existing backup.

Run the examples below in a private Bash terminal, including on macOS. For an agent-run operation, supply that agent's actual harness, model, short session description and originating project instead. The fingerprint prompt takes a public identifier.

```bash
umask 077
export LONEVAULT_HARNESS=human LONEVAULT_MODEL=none
export LONEVAULT_SESSION='Vault setup or recovery' LONEVAULT_PROJECT="$PWD"
vault="$HOME/.agents/scripts/lonevault.py"
store="$HOME/.lonevault/store"
"$vault" read --purpose 'Read vault rules' -- cat "$HOME/.lonevault/AGENTS.md"
```

For a new store only, continue below. Verify the destination contains only its empty marker. During recovery, skip this block entirely.

```bash
read -r -p 'Public GPG primary fingerprint: ' recipient
"$vault" add --purpose 'Initialize new password store' -- bash -eu -o pipefail -c '
  store=$1
  [[ -d "$store" && ! -L "$store" ]]
  count=$(find "$store" -mindepth 1 ! -path "$store/.keep" -print | wc -l)
  [[ $count -eq 0 && ! -L "$store/.keep" && ! -s "$store/.keep" ]] || { echo "Initialization requires an empty store" >&2; exit 1; }
  PASSWORD_STORE_DIR="$store" pass init "$2"
' bash "$store" "$recipient" &&
  "$vault" add --purpose 'Create harmless restore check' -- env PASSWORD_STORE_DIR="$store" pass insert recovery/check
```

Use a harmless single-line test value for `recovery/check`. Record its expected value independently. After a successful restore drill, insert real credentials through the same audited `add` operation and the native `pass insert` hidden prompt. Keep values out of command arguments and chat. Rotate a key previously shared in chat at its issuer. Migrate one consumer at a time, verify its identity and a successful audited lookup, and keep the prior working route available during verification.

## Choosing or importing a GPG key

The GPG key pair belongs to the store. The public part lets pass encrypt entries. The secret encryption subkey unlocks entries when GnuPG decrypts them. A provider API token is one replaceable value inside the store. Rotating that token normally leaves the GPG key pair and fingerprint unchanged. An ordinary data snapshot captures the new ciphertext. Refresh the independent key backup when the key material or its protection changes.

For a new local software key on a modern machine, choose ECC with signing and encryption in `gpg --full-generate-key`, then Curve 25519 when offered. This typically yields an Ed25519 primary and a cv25519 encryption subkey. Look for `[E]` on the secret subkey listing. A two-year expiration is a reasonable starting choice if you schedule a renewal reminder. Expiry limits future encryption and certification. An intact expired private key can still decrypt its old ciphertext. Keep the primary secret key recoverable so you can renew the key or issue another subkey.

For explicit roles, these interactive commands work with the GnuPG 2.4.5 tested here. Use a local label and the full primary fingerprint from the listing. GnuPG opens pinentry for passphrase entry when needed.

```bash
gpg --quick-generate-key 'Lonevault' ed25519 cert 2y
gpg --list-secret-keys --with-subkey-fingerprint 'Lonevault'
# Substitute the full public primary fingerprint in the next command.
gpg --quick-add-key PRIMARY_FINGERPRINT cv25519 encr 2y
gpg --list-secret-keys --with-subkey-fingerprint 'Lonevault'
```

A certification-only primary authorizes its subkeys. A signing-capable primary can also sign ordinary data. This vault needs encryption and can use either primary configuration. RSA with an encryption subkey is an alternative when older software or hardware requires it. A hardware-held decryption subkey requires a compatible device and a planned recovery recipient or protected offline original. An offline primary reduces exposure of certification authority but adds key maintenance and recovery steps. A signing-only key alone cannot encrypt the store. Symmetric file encryption uses another storage workflow.

For an **existing key**, import the protected secret-key export directly from your trusted medium with `gpg --import "/path/on/private-medium/recipient-secret.asc"`. Compare its full primary and encryption subkey fingerprints with an independent record. Confirm the private encryption subkey is usable; a public export can encrypt but cannot restore reads, and a card stub needs its card. Perform the clean read-and-write drill below. Pinentry is the GnuPG dialog or terminal UI that asks for a private key's passphrase. The passphrase protects the stored software secret key against someone obtaining the key file. Enter a long, unique passphrase there. A blank passphrase makes possession of a usable private key file sufficient for decryption. The GPG agent caches an unlock for the configured interval.

## Snapshot destination, cadence and retention

Keep the live store at `~/.lonevault/store/`. Choose a dedicated `lonevault/snapshots/` directory on an **independently encrypted, mounted backup volume**. Example paths are `/mnt/backup/lonevault/snapshots/` on Linux, `/mnt/e/lonevault/snapshots/` on WSL when E: is your unlocked encrypted external drive, and `/Volumes/Backup/lonevault/snapshots/` on macOS. Check the mount and volume identity before writing. On WSL a directory elsewhere in the same distro still shares the distro disk. Give each snapshot a unique UTC timestamp and keep its archive and checksum together. Keep the protected GPG key backup on a separate medium.

**Proposed policy (manual today).** Take a full snapshot after initialization, each successful credential or recipient change, and before a migration affecting multiple entries. During routine use skip unchanged days. If automation is added, take a daily catch-up snapshot only when the store differs from the last verified backup. Keep the last 7 snapshots, the newest snapshot in each of the last 4 completed weeks with changes, and the newest in each of the last 3 completed months with changes. Use calendar windows; an empty week or month contributes no snapshot. One snapshot may fill several slots. That is at most 14 distinct snapshots per destination after pruning. Keep the last known-good snapshot when offline and prune only after a successful replacement backup and verification. A second offline destination has its own retention. No scheduler or pruning is installed.

With GNU tar in a synthetic test using short names, one recipient, and an encrypted 64-byte value per entry, 10 entries occupied 20 KiB per full archive, 100 occupied 110 KiB and 1,000 occupied about 0.99 MiB. Fourteen 100-entry archives total about 1.5 MiB per destination, before checksums and filesystem overhead. Attachments, long paths, additional recipients, and other backup payloads increase the cost. After the first real snapshot, measure its byte length with `wc -c < "$snapshot/store.tar"`. Compare that with allocated directory space using `du -sh "$snapshot"`.

**First rotation rehearsal.** After the key setup, seed an innocuous test entry with value A, take snapshot A, update the same entry to a distinct harmless B, and take snapshot B. Restore each into its own fresh profile and verify the expected value through the helper. Confirm both use the same GPG recipient. Then, if a live test is wanted, issue a replacement provider token privately, validate it at the issuer, switch the consumer, take a snapshot, and revoke the old token after successful cutover. An old snapshot can recover old bytes; only the issuer determines whether that token still works.

## Back up the store and its decryption key

**Store snapshot.** Mount and unlock the chosen encrypted backup medium. Confirm it is mounted at the expected location, has enough space and is writable. In the following commands, set `snapshot` to a **new** dated directory on that mounted medium. With the helper and environment from above, these commands make an archive of the store without decrypting entries. Run while the store is idle. If a write fails, keep previous backups and repeat in a new directory.

```bash
mkdir -m 700 -- "$snapshot" &&
  "$vault" backup --purpose 'Archive complete encrypted store' -- tar -cf "$snapshot/store.tar" -C "$HOME/.lonevault" store &&
  (cd "$snapshot" && sha256sum store.tar > store.tar.sha256)
```

On macOS use `shasum -a 256` where this guide uses `sha256sum`. The checksum detects accidental damage. Keep the medium under your control. The tar archive itself adds no encryption. Back up any private routing file and interim file-backed credentials through your protected backup process as well. Take another snapshot after each insertion, recipient change or rotation. Retain a version offline where a failed sync or deletion on the workstation cannot erase it.

**Key backup.** For an exportable software key, mount a separate protected destination. Set `key_backup` to a new private directory there and keep your chosen public primary fingerprint in `recipient`. Use GnuPG's output option so private key bytes never appear in the terminal. Arrange coverage for every nested recipient group. One recoverable private key per group is sufficient if it is an actual encryption recipient. Verify that coverage with a separate check entry for each group. Confirm both commands succeed, then unmount the medium. Keep the passphrase or its offline recovery instructions in separate custody.

```bash
mkdir -m 700 -- "$key_backup" &&
  gpg --armor --output "$key_backup/recipient-public.asc" --export "$recipient" &&
  gpg --armor --output "$key_backup/recipient-secret.asc" --export-secret-keys "$recipient"
```

A hardware key or a GPG stub may have no exportable private decryption material. Use a separately enrolled recovery recipient or the original protected offline key in that case. A public key, revocation certificate or stub cannot decrypt the store. Only a clean restore proves the backup works. GnuPG normally creates the primary key's revocation certificate in `~/.gnupg/openpgp-revocs.d/`. Save it separately on protected media. For signed recipient lists, retain the public verification key and trusted signer fingerprint policy. Arrange recovery of the signing capability for future policy changes. Keep older decryption keys for retained snapshots, and refresh exports when subkeys or expiration dates change. Keep a second independent store snapshot for data that cannot be reissued.

## Restore drill and new-machine recovery

1. Use a clean account or machine with its own home and GPG agent. Install GnuPG, pinentry, pass and the dotfiles helper. Set `umask 077` before restoring public dotfiles. Set up the private directories as in first setup. Run only the environment and audited rules-read block from that section. Point `snapshot` and `key_backup` to the trusted backup copies. Leave the working vault untouched.
2. In the trusted private terminal, import the secret key with `gpg --import "$key_backup/recipient-secret.asc"` or connect the enrolled recovery device. Compare the fingerprint with your independent record and confirm the encryption subkey is available. Unlock through pinentry.
3. On the clean destination, verify the snapshot and restore it into the vault containing just its public files and empty store marker. Extract only an archive you created and trust. Preserve restrictive permissions. Avoid extracting over an initialized store.

```bash
(cd "$snapshot" && sha256sum -c store.tar.sha256) &&
  "$vault" restore --purpose 'Restore trusted store into empty destination' -- bash -eu -o pipefail -c '
    store=$1
    [[ -d "$store" && ! -L "$store" ]]
    count=$(find "$store" -mindepth 1 ! -path "$store/.keep" -print | wc -l)
    [[ $count -eq 0 && ! -L "$store/.keep" && ! -s "$store/.keep" ]] || { echo "Restore requires an empty store" >&2; exit 1; }
    tar -xf "$2/store.tar" -C "$3" store
  ' bash "$store" "$snapshot" "$HOME/.lonevault"
```

4. Test the expected harmless value through the real helper. In Bash, this checks the producer's exit status and compares with the reference without printing the retrieved value. Enter only the harmless marker at the prompt.

```bash
read -r -p 'Expected harmless restore check: ' expected
( set -o pipefail
  env -u PASSWORD_STORE_DIR "$vault" lookup --purpose 'Verify restored canary' --consumer restore-drill --entry recovery/check |
    EXPECTED="$expected" python3 -c 'import os,sys; sys.exit(sys.stdin.buffer.read() != (os.environ["EXPECTED"]+"\n").encode())'
)
```

5. A zero exit status confirms the canary matched. Next, create a new harmless entry on the **disposable restored profile** using audited `add` and `pass insert recovery/write-check`, with the store explicitly selected for administration. Repeat the same lookup comparison for `recovery/write-check`. This proves the restored installation can encrypt as well as decrypt. If encryption reports an untrusted recipient, verify the full fingerprints and review GPG validity and trust. For your own recovered primary key only, you can restore your original ownertrust or set its ownertrust through `gpg --edit-key "$recipient"` and the `trust` command. For someone else's key, verify and certify it according to your trust policy. Avoid blanket trust overrides. Restore private routing separately. Run one intended consumer with a harmless check or a least-privilege credential and confirm the corresponding begin/success audit pair. Start with OMP for inference. Recheck any independent recipient groups with their own canaries. Record the snapshot date and drill outcome privately. Test after key changes and before relying on a replacement machine.
6. Reissue or revoke credentials at their issuers if a device, recipient or backup was exposed. Re-encryption changes future access to the store. Older snapshots and any previously copied bearer tokens still exist. Retire old copies only after validating the replacement.

**After a cold start.** From your private terminal, set the session metadata as above and run the audited `lookup` for `recovery/check` with stdout redirected to `/dev/null`. Enter the GPG passphrase in pinentry, then retry the consumer. The normal cache expires at 30 minutes idle or 8 hours maximum. Check which pinentry opens from the actual launcher on each machine. An always-on job needs its own scoped service credential and cold-start test.

See the [vault rules](AGENTS.md), [design and tradeoffs](../.agents/docs/lonevault.md), [gateway migration](../.agents/docs/gateway.md), [pass documentation](https://www.passwordstore.org/) and [GnuPG key management](https://www.gnupg.org/documentation/manuals/gnupg/OpenPGP-Key-Management.html).
