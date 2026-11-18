# Gents

Installed version: 0.18.5, release commit 530bc0d1e8f8bc8fa02703125b1372f7254e0d60.
Qualified on 2026-11-18. The default local runtime is not initialized; no user
database or configuration was changed.

Gents imports SKILL.md into native Skill documents. It does not consume a
symlinked database. Use its native config skill import against the explicitly
selected runtime, retaining the canonical source_directory so companion files
remain available. The runtime tool root must permit those resources.

Dry-run parsing accepted all 46 public skills with zero errors. A disposable
loopback-only runtime then imported all 46, returned frontend-design with its
canonical source directory, and had its typography resource available under
the read-only tool root. No model inference was attempted. The test server was
stopped and its fixture identity/database removed; the user's default home was
untouched. This qualifies the import mechanism, not a production agent setup.

Common behavioral instructions, tool permissions, inference/profile settings
and compaction stay in native documents. Select the real agent and database
before production adoption. Never commit database files, credentials, private
endpoints, identity keys or exported authenticated state. Do not use prune or
reset as a configuration update.

The installed `gents config skill import --help` and `gents config --help`
provide the version-matched interface. Requalify source-directory semantics,
idempotence, resource permissions and removal on upgrades.


The fixture also reapplied the import and retained exactly 46 Skill documents.
The installed schema calls its context collection AgentContext. The fixture
explicitly bound and verified all 46 skill_ids there. Import alone does not
establish that an active behavior can see the skills.
In this CLI version, import upserts by directory-derived skill_id, so check
collisions before using an existing multi-agent database. A dedicated fixture
is not evidence that another agent's existing records would be preserved.

Pinned source: [skill import](https://github.com/gents-ai/gents/blob/v0.18.5/crates/gents-cli/src/commands/config/skill.rs).
