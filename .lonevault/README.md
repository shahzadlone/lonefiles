# Lonevault

Lonevault stores machine credentials as GPG-encrypted entries. A harness asks for one entry by name. A managed write saves a local recovery point. To recover on another machine, you need the encrypted entries, a matching secret encryption key, and the passphrase for your copy of that key.

[Set up your keys](#first-setup) | [Understand the two pairs](#the-two-key-pairs) | [Passphrases and rotation](#what-changes-when) | [Snapshots and recovery](#snapshots-and-recovery) | [Harness access](#harness-access)

For a migration or real restore, use the [backup and recovery runbook](RECOVERY.md). Agents follow the [vault access and audit rules](AGENTS.md).

## First setup

**What do I need to do myself?** Choose a long, unique passphrase and create or import your key in a private terminal. To create the selected non-expiring configuration, run:

```bash
gpg --quick-generate-key 'Lonevault' ed25519 cert never
gpg --list-secret-keys --with-subkey-fingerprint 'Lonevault'
```

Find the full **primary** fingerprint below the `sec` line. In that same Bash session, enter the public fingerprint when prompted:

```bash
read -r -p 'Public primary fingerprint: ' recipient
gpg --quick-add-key "$recipient" cv25519 encr never
gpg --list-secret-keys --with-subkey-fingerprint "$recipient"
```

Look for `sec` with `[C]` (certify) and `ssb` with `[E]` (encrypt). Verify both have no expiry. Pinentry asks for the passphrase when needed. If importing a usable existing secret key instead, follow the [import instructions](RECOVERY.md#choosing-or-importing-a-gpg-key) and verify its fingerprint and encryption capability.

**What does the setup agent need?** Once the encryption subkey exists, say **"GPG key ready."** If several keys are available, identify the intended one by its public primary fingerprint. Keep the secret-key export, passphrase, and real provider tokens private. The next steps are to initialize the store, add a dummy entry, back up the key, and prove recovery before a live token cutover.

## The two key pairs

![The primary private key certifies the encryption subkey. The public encryption subkey encrypts entries and its private half decrypts them.](../assets/lonevault/key-pairs.svg)

**Why have two pairs?** The primary pair gives the vault a stable identity. The private primary key certifies the encryption subkey; the public primary key lets writers verify the binding. The encryption subkey is a second, distinct pair. Its public half encrypts entries. Its private half recovers those entries. Both public halves travel together in one public certificate. One protected secret-key export can include both private halves.

**Do I have to save two private-key files or memorize two passphrases?** For this software-key setup, one protected secret-key export can contain the primary and the encryption subkey. You can use the same strong passphrase for both. Verify the export by restoring it and checking both fingerprints. A public certificate contains only public material; keep a usable private export or another enrolled recovery recipient.

**Could one pair do both jobs?** A suitable dual-purpose key can. It gives you one pair to manage, and replacing it also replaces the identity trusted by each writer. With two pairs you can add a new encryption subkey under the existing primary fingerprint and distribute the updated certificate. The selected Ed25519 certification-only key needs a separate encryption subkey. For normal use, `pass` selects the subkey for you.

**What extra protection does separation buy?** You can keep the private primary key offline and give the workstation just the private encryption subkey. A compromised workstation could then expose its entries while the offline certification authority remains protected. If you keep both private halves together, a usable copy of the whole export grants both capabilities. Backing them up together is the simpler starting point.

**Must I rotate a subkey? What does "never" mean?** Neither key has scheduled expiry in this setup. You can keep using both, add a subkey later, or revoke a compromised key. GnuPG saves revocation certificates through the tracked directory link into `~/.lonevault/revocations/`. Copy them to protected offline media. A fixed expiry creates a renewal deadline; it does not make old ciphertext unreadable to someone holding its matching private key. Hardware-held keys add a physical access requirement and need an enrolled recovery recipient or recoverable offline original. [Key choices and tradeoffs](RECOVERY.md#choosing-or-importing-a-gpg-key)

## What changes when?

| What changed? | What to update | What reads an earlier snapshot? |
| --- | --- | --- |
| GPG passphrase | Apply the change locally and export a fresh protected copy of the same secret key. Update the separately held passphrase recovery record. | The same private subkey. Use the passphrase belonging to the particular export you restored. |
| Encryption subkey | Add a new pair, distribute the updated public certificate to writers, and refresh the protected key backup. The primary fingerprint stays stable. | Retain the old private subkey, or another recipient originally included for those entries. |
| Primary key | Verify and distribute the new certificate, update recipient policies, and migrate entries to the new recipient. | Keep the matching old decryption material for retained snapshots. |
| Provider API token | Update one pass entry through the managed helper, test the consumer, and revoke the old token at the issuer. | GPG can still recover the old token's bytes. The issuer decides if the recovered token works. |

![Monday's export opens with the old passphrase and Friday's export opens with the new passphrase. Both contain the same private encryption subkey.](../assets/lonevault/passphrase-change.svg)

**Is the re-export the exact same key?** Yes. The underlying key and fingerprints stay the same; the protection on the exported bytes changes. Imagine Monday's encrypted entry contains `restore-test-A`. On Friday you change your passphrase. Friday's passphrase unlocks Friday's export, and GnuPG uses the recovered private subkey to read Monday's entry. Monday's export still opens with Monday's passphrase.

**Why a new dated backup directory?** You can prove the new export works before retiring the old one. Run `gpg --change-passphrase "$recipient"` and enter the passphrases in pinentry. Then use the [key backup commands](RECOVERY.md#back-up-the-store-and-its-decryption-key) with a new directory on protected media. If someone already has a usable old export and its passphrase, changing your local passphrase cannot withdraw that copy.

## Snapshots and recovery

![Restore a completed store snapshot and a separately backed-up secret key in a fresh account. Check that a known entry can be read and a new one can be written.](../assets/lonevault/snapshot-recovery.svg)

**What should I actually keep?**

| Keep | Where or how | Purpose |
| --- | --- | --- |
| Public README, rules, runbook and the four empty `.keep` markers | Track with `lit`. Public diagrams live under `assets/lonevault/` in the dotfiles repo. | Restore the layout and procedures. |
| Complete store snapshots, including recipient lists | Automatically under `~/.lonevault/snapshots/`. Copy selected completed timestamp directories to an independent, protected machine or medium. | Recover entry contents and store policy. Back up the sibling revocation directory separately. The tar contains ciphertext; names and directory structure remain visible. |
| Protected secret-key export, public certificate, verified fingerprints and revocation certificate | Keep in an independently recoverable private key backup. Keep the passphrase recoverable separately. | Recover the key pairs, identify them, or revoke the certificate. |
| Private routes and any credentials still using a file-backed adapter | Back up separately through a protected process. SSH stays in its native location or hardware signer. | Restore state outside the pass store. |

**Do 100 tokens mean 100 files to manage?** Each logical entry gets one encrypted file. You update it by name and back up the whole store in one snapshot. Ordinary files elsewhere under `~/.lonevault/` need their own encryption and backup.

**When do snapshots happen?** Managed changes check the encrypted store before and after a successful write. A changed state produces a timestamped archive and checksum. Reads and unchanged writes produce no duplicate snapshot. After a direct `pass` write or a post-write snapshot error, use the helper's `snapshot` action after following the access rules. External copying is manual. [Snapshot commands](RECOVERY.md#snapshot-destination-cadence-and-retention)

**How many, and how large?** Keep the last 7 snapshots plus the newest from each of the previous 7 completed UTC days, 4 weeks, and 3 months. Overlap gives at most 21 managed snapshots. In the measured 100-token example one full archive was 110 KiB, or about 2.3 MiB for 21 copies. Copy a specific pre-migration version before a batch of changes. Local snapshots share the live disk's failure risk.

**What is a "clean profile" and a "harmless entry"?** Use a fresh OS account or disposable VM with an empty keyring, a separate GPG agent, and an empty Lonevault store. A new terminal normally shares your existing keys. Import only the backup export and restore a chosen snapshot there. Read `recovery/check` and compare it with the known dummy string `restore-test-A`. That string grants access to nothing. Then add and read a second dummy entry in the disposable store to verify encryption also works. [Full restore drill](RECOVERY.md#restore-drill-and-new-machine-recovery)

## Harness access

**Where does the secret go in a config?** Publish a logical entry reference through the harness's supported credential mechanism. Named entries use the audited Lonevault helper. OMP and the Pi family have command-backed provider fields. Other clients may need a native credential provider or a process-scoped launcher. The installed CLI uses `lonevault.py lookup`. The previously discussed `!lonevault get ...` is a proposed shorthand. Keep each raw token in one entry and apply a required prefix such as `Bot ` once at the consumer. [Adapter details and current migration state](../.agents/docs/gateway.md)

**Where does the passphrase prompt appear? Do I need secret-tool?** On a cache miss, GnuPG's agent launches pinentry on the machine doing the decryption. Depending on the launcher it may appear in a private terminal or separate GUI window. The GPG cache is 30 minutes idle and 8 hours maximum. Each managed credential lookup is logged even when the key is unlocked. An application can reuse a token it has already received. The selected pass backend needs no secret-tool configuration. [Prompt behavior](../.agents/docs/lonevault.md#where-the-prompt-appears)

**Can a background agent or a shared team session access only one credential?** A longer cache only extends the time a key is unlocked. For enforced single-item access, give the service its own isolated identity and a scoped token, or use a broker that performs one permitted operation. A shared Herdr pane can expose anything printed there to its observers. Unlock in private and keep key material and token output out of the pane. [Unattended access](../.agents/docs/lonevault.md#three-ways-to-handle-unattended-use) and [team sessions](../.agents/docs/lonevault.md#herdr-for-teams)

**What is the first real test?** Use two dummy values and two snapshots. Restore A and B separately, verify the expected value in each, and confirm the same GPG key works for both. After that drill, test a real provider token through its intended harness. [First rotation rehearsal](RECOVERY.md#snapshot-destination-cadence-and-retention)
