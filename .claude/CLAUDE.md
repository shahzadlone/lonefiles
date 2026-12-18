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

## Commit and push during development

Automatically commit and push your own changes in small, frequent, coherent
increments. Each commit should cover one logical change, include the relevant
tests or documentation, and pass focused checks. Use Conventional Commits.
Review the staged diff and outgoing history for secrets, unrelated work and
private data before publishing. Preserve other people's staged and unstaged
edits. Use the intended repository, remote and branch, and verify the remote
tip after each push. Honor explicit local-only requests and branch protections.
Report a blocked push and preserve the local commit. Never force-push or
rewrite published history without explicit authorization.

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

## Rust code shape (required)

- Put trait bounds in a `where` clause on functions, impls, types and traits,
  not inline in the generic parameter list.
- Use named callback traits or `type` aliases, with meaningful lifetime names.
- Use only `thiserror` for errors. Each crate derives its own top-level error
  enum and defines its own `Result`; public fallible APIs return that `Result`,
  while internal helpers may use narrower specific errors.
- Convert dependency errors at the owning crate's public boundary. Preserve
  typed causes and existing conversions. Do not pull a higher crate's error into
  a lower crate, and keep required external trait signatures unchanged.
- Do not use `anyhow`, `eyre`, or `Box<dyn Error>` in signatures. Tests return
  `()` and assert, or return the crate's `Result`.

## Rust build cleanup (required)

Build artifacts are temporary. Keep an inventory of the build and scratch
paths you create, their owners, and the checks that still need them. Clean
completed outputs throughout the task and before handoff.

- Before starting a substantial build, resolve the actual target and build
  directories. Check Cargo metadata, `--target-dir`, `CARGO_TARGET_DIR`,
  `build.build-dir` and `CARGO_BUILD_BUILD_DIR`, including nested workspaces,
  worktrees and tool wrappers. Include Dylint targets, alternate profiles,
  cross-compilation targets and test scratch. Use a dedicated target for each
  concurrently used checkout. Record paths and measurements outside the targets.
- Measure allocated space with `du -xsh` and filesystem headroom with `df -h`.
  On WSL also check the Windows volume holding the distro's VHDX (usually
  `/mnt/c`). Linux free space and Windows free space are separate budgets.
  Estimate the next build's growth and reserve at least 20 GiB on each known
  backing volume after that growth. If headroom is insufficient, reclaim idle
  task outputs or use a smaller check. Defer the large build if it still will
  not fit. Do not change VM disk settings or stop the distro for cleanup.
- On a memory-constrained or shared machine, run one heavy build, test, model
  checker or benchmark job at a time. Start Cargo with at most two compile
  jobs and no incremental compilation for broad validation, and choose the
  lightest profile that verifies the change. Reduce test concurrency when
  tests launch subprocesses or databases. Check available RAM and swap before
  starting and while the job runs. If available RAM falls below 2 GiB or swap
  grows quickly, defer other heavy jobs and reduce concurrency for the next run.
- Measure again at each completed check and periodically during long builds
  (about every five minutes). When the combined task caches exceed 5 GiB,
  account for the growth and retire obsolete profiles, fixtures and targets
  before starting more compilation. The threshold triggers review. Keep a
  larger cache only for a named imminent consumer and clean it after that use.
- Check for active consumers using exact target arguments, environment and
  open files or executables. Include Cargo, rustc, nextest, test subprocesses
  and other agents. Never interrupt active consumers or remove their files.
  Save test results, audit evidence and requested binaries outside the target.
- Prefer `cargo clean --manifest-path /absolute/path/Cargo.toml --target-dir
  /absolute/path/to/target` after verifying ownership and the resolved path.
  For a verified default workspace target, `cargo clean` is sufficient. If a
  wrapper created a target without Cargo's cache marker, inspect its contents
  and remove only the exact, verified task-owned directory once it is idle.
  Preserve source, lockfiles, tools, shared Cargo registries and Git caches,
  Rust toolchains and user data. Never delete by a broad name glob.
- Remove temporary worktrees only when clean, idle and their commits are
  retained. At handoff, verify reclaimed bytes, explain any retained caches,
  and on WSL report host free space separately. Freeing blocks inside WSL
  may require separate offline maintenance to reduce the VHDX on Windows.

## Task scratch lifecycle (required)

Every task-owned scratch path is disposable. Record it in the task manifest
with `~/.agents/scripts/task-scratch record ... --manifest /tmp/task-scratch/
<task>.json` before growing it: Cargo targets are `cargo-target` with a
`manifest=/absolute/Cargo.toml` reason; browser profiles, test scratch,
reports, screenshots and diagnostics use their matching kinds. Use only `/tmp`
or `~/.cache/agent-task-scratch`; never record user data, shared caches,
source trees or credential-bearing state.

- Run `task-scratch check --manifest ...` before a substantial build and after
  every completed check. The default 5 GiB total and 20 GiB filesystem-free
  thresholds trigger retirement, not more accumulation. If a larger cache is
  required, name its imminent consumer, keep it only through that use, then
  retire it immediately.
- After each check, retire outputs that no longer serve the next check. On
  interruption or handoff, run `retire-all` unless a named consumer still needs
  the cache. `retire` removes only an exact recorded path after checking for
  active command-line consumers; never interrupt a live job or use a broad
  deletion pattern.
- Keep logs, reports and evidence the user requested outside the scratch path.
  At handoff, report recorded bytes, reclaimed bytes and any intentionally
  retained cache plus the check that still needs it. On WSL, report Linux and
  Windows free space separately; compacting the VHDX is an owner action.

## Claude Code integration

Invoke shared personal skills as `my:<name>` with the Skill tool or
`/my:<name>` at the prompt. The local `my` plugin reads `~/.agents/skills`
through `~/.claude/skills/my/skills`. Keep canonical names in portable
workflows. Keep account-synced and vendor skills under their native managers.

The native Chrome DevTools MCP entry must retain `--isolated` so simultaneous
sessions use independent browser profiles. Preserve that argument when editing
its existing native declaration. Reconnect the server after a settings change.
Do not move the mixed runtime file `~/.claude.json` into shared sources.
