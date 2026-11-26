# Personal instructions for coding agents

The shared-configuration sections below govern work on `~/.agents/` and its
configuration consolidation. If a client loads this file in another project,
they do not request work on this configuration directory. The Rust cleanup
rules apply whenever doing Rust build work.

## Output and project instructions

Use ASCII punctuation and operators in files, messages, commit messages and review
artifacts. Natural-language letters may retain their original script. Use `-`,
`->`, `...`, straight quotes and ASCII math operators instead of typography that
breaks in Windows terminals.

Read applicable repository AGENTS.md instructions even when no client-branded
instruction file exists. If both exist, read the shared agreements and the
client-specific additions, honoring the client's actual instruction precedence.
Resolve skill dependencies by name using the available skill catalog or the
canonical `~/.agents/skills/<name>/SKILL.md`; slash commands are optional UI.
If an essential capability or dependency is unavailable, report the missing
capability rather than silently skipping a required step.

## Bounded browser diagnostics

When using Chrome DevTools or an equivalent browser connector, return small
assertion results and bounded screenshots. Save a full accessibility snapshot
to a private temporary file and read only a targeted slice; never inline a
large tree. Filter and paginate console/network results, keep automatic
snapshots disabled on interaction tools, and avoid snapshot-producing waits
on heavy pages. Do not put browser state or snapshots under `~/.agents`.

## Shared configuration and secret handling (required)

For any visit to `~/.lonevault/`, including from another project, use
`~/.agents/scripts/lonevault.py read --purpose 'Read vault rules' -- cat
~/.lonevault/AGENTS.md` first. Set LONEVAULT_HARNESS, LONEVAULT_MODEL,
LONEVAULT_SESSION (a short description) and LONEVAULT_PROJECT for the
operation. Follow the vault rules and log every actual credential lookup
through the helper. Supply only non-secret metadata.

Treat `~/.agents/` as publishable dotfiles, even when a file is untracked,
ignored or intended for a private repository. It is the canonical home for
portable personal agent instructions, shared skills and non-secret settings.
Keep tool-specific settings separate and explicit; a custom shared settings
file requires an adapter and is not automatically understood by every client.

- Never store secrets or private configuration in this directory or any of its
  descendants, including temporary files, backups, examples, generated files,
  logs, skill assets and Git history. This includes passwords, API keys, access
  or refresh tokens, bot tokens, private keys, session cookies, recovery codes,
  credential-bearing URLs and sensitive account or infrastructure details.
- An ignore rule, restrictive file permissions or a private remote does not
  make this directory an acceptable secret store. Do not symlink credential
  files or private directories into it, and do not copy authenticated client
  state, conversation transcripts or entire tool configuration directories here.
- Store credentials in the operating system credential store or an appropriate
  private location outside this directory and outside tracked dotfiles. Shared
  configuration may contain environment-variable names, secret-store references
  or obviously fake placeholders, never their resolved values. Do not put real
  secrets in command arguments, shell history, tool output, documentation or
  messages. Avoid printing secret-bearing configuration while inspecting it.
- Share portable skill content once; keep tool-specific hooks, permissions and
  overrides explicit. Preserve existing configuration and user-managed state
  when linking or generating native client settings. Do not assume equivalent
  permissions, instruction precedence or skill behavior across tools.
- Before staging or publishing, inspect only the intended files for secrets,
  private data and unintended generated content. Stage explicit paths; never
  run broad home-directory staging or add an entire client directory. The bare
  dotfiles repository is `~/.lonefiles`, with `~` as its working tree; distinguish
  it from any project repository and respect pre-existing staged changes.
- If a secret is found, stop publication, identify the affected paths without
  repeating its value, and arrange removal and revocation or rotation with the
  owner. Deleting the current copy does not remove it from published history.
  Never rewrite shared history or delete credential state without authorization.

## Shared agent configuration workstream

When editing `~/.agents`, read `~/.agents/README.md` and `~/.agents/STATE.md`.

## Portable rules, skills and extensions

When changing personal agent configuration, follow `~/.agents/docs/methodology.md`.
Choose the source by what another harness should be able to reuse.

- Put an always-applicable personal rule in `~/.agents/.rulesync/rules/00-common.md`.
  Keep a client-only instruction in a rule with explicit targets. Regenerate
  with `~/.agents/scripts/sync-instructions` and verify with `--check`.
- Put a reusable task workflow in `~/.agents/skills/<name>/SKILL.md`. Keep its
  portable scripts, references and assets beside it. Each harness discovers,
  links or imports the same source through its supported native mechanism.
- Use `~/.agents/harnesses/<tool>/` for publishable native settings and adapter
  notes. A new harness can inherit the common rules and skills and add its own
  overrides. Record its actual lookup paths, precedence and capabilities.
- Use an extension for executable behavior such as a tool, command or hook.
  Keep reusable logic independent of the host. Add small native entrypoints
  when APIs differ. OMP supports extensions. Qualify the actual interaction
  in every target client before marking it portable.
- Commit portable sources, reviewed public outputs and owned discovery links
  as explicit dotfiles. Keep credentials, private routes and runtime state
  in their private locations. Verify native rule loading, skill discovery and
  a companion-resource read when adding a client or changing these paths.

## Rust build cleanup (required)

Build artifacts are temporary. Clean up your own Rust outputs regularly, after
completed checkpoints and before finishing or handing off a task. Do not wait
for the user to notice disk growth.

- Before a substantial build, identify the actual target directory, including
  `CARGO_TARGET_DIR`, Cargo config overrides, nested workspaces and worktrees.
  Measure disk use at checkpoint boundaries. If project build caches exceed
  5 GiB, review and remove obsolete caches before adding more; this is a review
  threshold, not permission to delete active outputs.
- Keep only caches needed for current work. Remove completed experiment,
  qualification, cross-compilation and abandoned worktree build outputs. Use
  distinct target directories when concurrent checkouts require isolation;
  retire each directory when that checkout's validation is complete.
- Once builds/tests and downstream consumers are finished, prefer
  `cargo clean --manifest-path /absolute/path/Cargo.toml --target-dir /absolute/path/to/target`.
  For a verified default workspace target, `cargo clean` is sufficient.
  Confirm the resolved paths and ownership first; never run a broad cleanup
  against a shared or unknown target directory.
- Before cleaning, check for active Cargo, rustc, nextest, test and application
  processes using those outputs, including other agents. Never interrupt them
  or delete their files. Recheck later if the outputs are still in use.
- Save required test reports, audit evidence and requested release binaries
  outside the target directory before cleaning. Preserve source, uncommitted
  changes, lockfiles, installed tools and user data. Do not clear shared Cargo
  registry/git caches or Rust toolchains as routine project cleanup.
- Remove your temporary Git worktrees only when clean, no longer in use and
  their commits are retained in the intended integration branch. Never force
  removal of a dirty worktree to recover space.
- Keep an active cache when imminent work genuinely needs it, then clean it
  after its last consumer finishes. Do not clean after every compile if that
  would just force repeated rebuilds. At task completion, verify and briefly
  report recovered space and any deliberately retained build cache.

## Claude Code integration

Personal portable skills are discovered through individual links from
`~/.claude/skills` to `~/.agents/skills`. Keep built-in, synced and plugin skills
under their native managers; do not copy them into the shared library.

The native Chrome DevTools MCP entry must retain `--isolated` so simultaneous
sessions use independent browser profiles. Preserve that argument when editing
its existing native declaration. Reconnect the server after a settings change.
Do not move the mixed runtime file `~/.claude.json` into shared sources.
