---
name: defradb-bump-golang
description: Prepare DefraDB Go version upgrades using its historical release policy, official Go releases, complete version-surface changes, compatibility checks and isolated validation. Use for a DefraDB Go bump or upgrade PR.
argument-hint: '[target Go minor] [current issue URL or number]'
---

# DefraDB GoLang bump

Carry the bump through implementation, commits, validation, and copy-ready handoff. Do not stop at
editing `go.mod`. Read `references/history-and-templates.md` before changing files; it records the
established PR chain and review lessons that define this workflow.

Treat `$ARGUMENTS` as optional hints, not unquestioned truth. When arguments are absent, infer the
target from the active bump issue, repository policy, branch name, and official stable releases.

## Invariants

1. DefraDB normally stays exactly one Go minor behind the latest stable release. Confirm the policy
   in the current repository guidance because it can evolve.
2. Select the newest stable patch of the target minor from the official Go downloads feed. The
   developer's installed patch is evidence that the target can run, not the repository pin.
3. Preserve unrelated tracked and untracked work. Never stage the whole `.claude/` tree or use a
   destructive cleanup command.
4. Make the routine version bump the first commit. Put all explicit target-version TODO work and
   required target-version compatibility fixes in a subsequent commit. Never use an empty second
   commit when no such work exists.
5. Do not turn an upgrade into a broad modernization. `go fix` suggestions, style rewrites, newer
   APIs, unrelated TODOs, dependency refreshes, and optional refactors stay out unless the issue or
   target release requires them.
6. Push each clean, verified commit to the intended feature branch. Obtain explicit authorization
   for issue creation, force-pushes and other GitHub mutations. Always provide ready-to-paste issue and PR text.
7. Verify claims empirically. A failing command is not a regression until prerequisites,
   concurrency, platform limitations, and pre-existing behavior have been ruled out.

## Phase 1: establish the exact bump

1. Locate the repository root and read `AGENTS.md`, contributor guidance, release guidance, and
   relevant Make targets. Record the branch, HEAD, remotes, Go environment, and both tracked and
   untracked status. If existing tracked changes overlap the bump, pause; otherwise work around
   unrelated state.
2. Inspect the supplied issue's body, checklist, comments, linked issues, and linked PRs. If no issue
   was supplied, find the open GoLang bump issue for the inferred target. If several plausible
   issues disagree, resolve the ambiguity before editing.
3. Inspect the latest merged GoLang bump commits and their GitHub PRs, not only their diffs. Read the
   issue, PR body, review comments, and follow-up links. Start with the history in the reference,
   then include any newer bump that has landed since the skill was written.
4. Query official Go sources for:
   - the newest stable major/minor release;
   - the newest stable patch in the target minor;
   - the target minor's release notes;
   - the exact archive used by the AWS Packer build.
   Use primary sources for technical claims. Ignore release candidates and betas. Confirm that the
   target is one minor behind latest; if not, explain the policy mismatch before proceeding.
5. Confirm the selected toolchain actually runs. `go env GOVERSION` must resolve to the selected
   patch, using `GOTOOLCHAIN=auto` when repository policy permits. Do not silently validate with an
   older compiler.

## Phase 2: inventory version surfaces and target-specific work

Build a written inventory before editing. Compare historical bump diffs with a tracked-file search
for the current exact and minor versions. Check at least:

- `go.mod` (`go` and any `toolchain` directive) and `go.work` files;
- Packer/AMI provisioning and direct Go archive URLs;
- Containerfiles, Dockerfiles, devcontainers, build images, and release images;
- golangci-lint language configuration, installer pins, and every CI action input;
- CI setup-go inputs, workflow matrices, reusable workflows, and scripts;
- README prerequisites, playground instructions, contributor docs, examples, and generated docs;
- cross-build targets, `GOOS`/`GOARCH` assumptions, Wasm tooling, and copied standard-library tools;
- release, packaging, Nix, Homebrew, and other toolchain declarations that exist in the current tree.

Do not blindly replace every occurrence of a number. A dependency version that happens to match the
old Go version is not a Go pin. Exact-patch surfaces and minor-only surfaces should retain their
existing convention unless official tooling requires otherwise.

### Mandatory TODO audit

Perform both halves of this audit even when the issue has no checklist:

1. **Issue audit:** read all current-issue comments and task lists, then search related open and
   closed repository issues/PRs for the target spellings (`Go 1.N`, `GoLang v1.N`, `go1.N`) and the
   current issue number. Follow references from the previous bump PR because historical TODOs have
   sometimes lived in separate issues.
2. **Tracked-code audit:** search tracked files, case-insensitively where useful, for the issue URL,
   `#<issue>`, the target version spellings, and TODO/FIXME/HACK/NOTE comments associated with the
   target. Also inspect nearby comments whose wording names the feature or behavior instead of the
   version. Use `git grep` or an equivalent tracked-only search so unrelated worktrees and generated
   files do not create false positives.

Record every candidate with source and disposition:

- **Explicit target TODO:** current issue/checklist or code marker says to act at this target. It is
  in scope and must be resolved after the main bump commit.
- **Required compatibility change:** release notes or a reproduced failure proves the target breaks
  an existing build, platform, tool, or behavior. It is in scope for the follow-up commit even if no
  TODO marker existed.
- **Optional modernization:** code still works and only a new API or modernizer is suggested. Leave
  it unchanged.
- **Unrelated/stale TODO:** not target-specific, or already resolved. Do not edit it; report stale
  issue text separately when relevant.

Searches returning zero matches are a result, not a reason to skip reporting. State explicitly that
the issue and tracked tree contained no marked target TODOs.

### Release-note compatibility audit

Read the full target release notes and test applicable categories: removed ports, compiler/language
changes, runtime/GC changes, `GODEBUG` removals, standard-library behavior and error text, crypto and
randomness semantics, `go` command/module changes, vet analyzers, cgo, Wasm/JavaScript layout, and
platform minimums. Search the repository for affected APIs or settings before deciding a note is
irrelevant.

Check developer tooling separately. In particular, the golangci-lint binary must be built with a Go
version at least as new as the module's language version. First preserve the project's pinned
linter policy by using the action's `goinstall` mode everywhere so the existing linter is compiled
with the selected toolchain, then run the entire lint suite. If that linter cannot parse or analyze
the target release correctly, move to the first explicitly compatible minor and account for every
new diagnostic or configuration semantic change; do not jump to latest and import hundreds of
unrelated style rules. Keep installer and CI pins consistent whenever the version really changes.

## Phase 3: implement with a hard commit boundary

### Commit 1: routine bump

Update only the routine version surfaces proven by the inventory. This normally includes:

- the `go.mod` language/toolchain version using the selected latest patch;
- the AWS Packer archive/version pin using that exact patch;
- Go base-container tags using the target minor;
- golangci configuration's target Go language version;
- directly stated minimum Go prerequisites and other genuine Go toolchain pins.

Run formatting or a mechanical tidy only where required. `go mod tidy -diff` should normally be
empty; investigate any module or checksum change instead of accepting it reflexively. Review the
staged diff, stage only intended files, and commit with the established title:

```text
chore: Bump to GoLang v1.N
```

### Commit 2: target-specific follow-up

After commit 1 exists, resolve all explicit target TODOs and required compatibility changes found in
Phase 2. Remove or update the corresponding TODO markers when their condition is satisfied. Add
focused tests when behavior changes. Keep unrelated cleanup out.

Use a descriptive commit per independently reviewable concern, or group small coupled compatibility
items under the established default:

```text
chore: Handle Go v1.N compatibility changes
```

The main requirement is chronological separation: target-specific TODO/compatibility commits must
come after the routine bump. If none exist, do not fabricate a commit; document the zero-result
audit in the handoff.

## Phase 4: validate from a clean view

Untracked directories beneath a Go module are included by `./...` and can create false failures. If
the user's worktree is not completely clean apart from this task, create a uniquely named detached
temporary worktree outside the repository at the bump HEAD. Validate there, keep logs outside the
source tree, and remove only that exact owned worktree when finished. Never delete user-owned files
to make tests pass.

Run the repository's current equivalents of this sequence:

1. `go env GOVERSION` and `go version`; require the selected patch.
2. `go mod tidy -diff`; require no unexplained diff.
3. Verify the Packer archive exists and its architecture/OS/checksum convention is correct.
4. `go tool dist list`; compare all hard-coded cross-build targets and reproduce any suspected
   removed target. Syntax-check modified shell/YAML/container files.
5. Install declared lint prerequisites, print the linter version/build Go version, verify every
   golangci config, then run the repository lint target.
6. Install declared test prerequisites before running tests; this includes generated Rust/Wasm lens
   artifacts when required. Run the repository's normal Go test target, then its JS/Wasm target.
7. Build the normal binary and at least one representative supported cross target. Validate a
   container or Packer configuration when the local tools are available; otherwise call out the CI
   check that remains.
8. Optionally run `go fix -diff ./...` as a discovery aid. Do not apply thousands of optional
   modernizer edits merely because the newer tool suggests them.

If a broad test run fails, rerun the exact failed package or test after satisfying prerequisites.
Use serial execution for suites that allocate fixed ports or shared resources. For copied temporary
modules, distinguish VCS stamping failures from compilation failures and use the repository's normal
test harness before considering a local `-buildvcs=false` diagnostic. Report commands as pass,
fail, or unavailable; never hide a failure behind a generic "tests pass" statement.

Recheck the final diff, commit order, selected version occurrences, TODO searches, and status. The
only new tracked changes should belong to the requested bump and its skill maintenance.

## Phase 5: prepare the next issue and current PR

Recommend the next issue even when not authorized to create it:

- target the current latest Go minor after the following Go minor is released;
- title it `Bump GoLang to v1.N, when v1.(N+1) is released`;
- apply the repository's current bump label/assignee convention;
- include concrete TODOs derived from that Go release's notes and actual DefraDB usage, not a generic
  speculative checklist;
- always include re-auditing release notes, tooling support, target-specific code markers, and the
  tracking issue at execution time.

Draft the current PR using the latest established structure in the reference. Link the correct
current issue with `Resolves`, link the immediately previous bump PR, mention AWS AMI generation,
summarize real follow-up compatibility work, and include the routine next-ticket checkbox. Leave the
checkbox unchecked and use `#TBD` until the issue actually exists; once created, insert its number
and mark it complete.

## Final handoff

Lead with the completed bump and commit hashes. Then provide, concisely but completely:

- selected Go patch and why;
- files/version surfaces changed by each commit;
- every explicit TODO candidate and its disposition, including a clear zero result;
- release-note compatibility findings and why optional modernizations were excluded;
- exact validation commands and any honest CI-only/unavailable checks;
- copy-ready next-issue title/body/labels;
- copy-ready PR title/body;
- remaining human TODOs: create the next issue, replace `#TBD`, open the PR, and watch the
  platform, container, Packer/AMI, lint, Go, and JS/Wasm CI jobs.
