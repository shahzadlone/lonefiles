# DefraDB GoLang bump history and templates

Use this as a baseline, then inspect any newer merged bump before acting. GitHub discussion matters:
the commit diff alone has missed issue checklists, linked cleanup tickets, and review corrections.

## Established chain

| Go | Commit | PR | Tracking issue | Notable work and review lesson |
| --- | --- | --- | --- | --- |
| 1.22 | `af15a33e32` | `#2913` | `#2431` | Updated routine pins and AWS AMI; removed Go 1.22 loop-variable copies/TODOs. A review removed an odd `1.2x.3` explanatory comment. The issue explicitly required searching the tree for its TODOs. |
| 1.23 | `755f48dde6` | `#3444` | `#2912` | Routine four-surface bump and next-ticket checklist. AMI CI exposed an expired token, fixed operationally by changing the GitHub credential type. |
| 1.24 | `43383a311f` | `#3946` | `#3442` | Routine pins plus the Go Wasm helper relocation from `misc` to `lib` and a playground prerequisite. Review caught an incorrect duplicate issue link. The issue called out awareness of Go concurrency/test changes. |
| 1.25 | `e732238934` | `#4260` | `#4257` | Routine four-surface bump and next ticket `#4258`. Review linked `#4205`, the target-specific `secp256r1` cleanup issue, which was closed with the bump. |

The repository guidance says DefraDB normally stays one Go version behind current stable. Historical
bumps pin the newest available target patch in exact-patch surfaces while minor-only surfaces retain
minor tags.

## Recurrent version surfaces

The last bumps repeatedly touched:

- `go.mod`;
- the AWS AMI Packer template under `tools/packer/aws/`;
- `tools/configs/golangci.yaml` and, when needed, linter installer/workflow pins;
- `tools/defradb.containerfile`;
- release-specific locations such as README/playground prerequisites, the JS/Wasm executor path,
  cross-build platform lists, and source TODOs.

Do not treat the four recurrent files as an exhaustive allowlist. Release-specific work is exactly
why the issue, source TODO, release-note, platform, and tool-compatibility audits are mandatory.

## PR title and body pattern

Use the immediately previous bump PR in the description. Add or remove compatibility bullets so the
body describes the actual diff.

```markdown
## Relevant issue(s)

Resolves #<current-issue>

## Description

- This is a routine version bump of GoLang, the previous bump was done in (https://github.com/sourcenetwork/defradb/pull/<previous-pr>)
- Also updates the GoLang version for AWS AMI generation.
- <actual target-specific compatibility change, if any>

### Routine Todo(s)

- [ ] Open ticket for next GoLang version bump (#TBD)
```

After the next issue exists, replace the last line with:

```markdown
- [x] Open ticket for next GoLang version bump (#<next-issue>)
```

The established PR title is:

```text
chore: Bump to GoLang v1.N
```

## Next-issue pattern

The historical title pattern is:

```text
Bump GoLang to v1.N, when v1.(N+1) is released
```

Recommended body shape:

```markdown
Bump GoLang to v1.N when v1.(N+1) is released, keeping DefraDB one version behind the latest stable Go release.

### Version-specific Todo(s)

- [ ] Review the final Go 1.N release notes and repository usage before editing.
- [ ] <concrete compatibility check derived from Go 1.N and DefraDB usage>
- [ ] Verify all golangci-lint pins support Go 1.N and were built with Go 1.N or newer.
- [ ] Search the tracking issue, related issues/PRs, and tracked code for Go 1.N TODOs and resolve them after the routine bump commit.
- [ ] Open the Go 1.(N+1) bump ticket for when Go 1.(N+2) is released.
```

Use the repository's current `bump` label and assignee convention. Do not mark speculative changes as
mandatory: every release-specific item should cite an actual release-note change and a DefraDB code,
test, build, or platform surface that could be affected.
