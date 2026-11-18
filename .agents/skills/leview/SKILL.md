---
name: leview
description: Conduct a rigorous pull-request or commit-range review with independent reviewers, verified findings, scope checks and review artifacts. Use for deep review, re-review, reply preparation or stacked pull-request analysis.
---

# Leview

## Workflow

1. Read all workflow references before starting a review. They contain the required scope binding, hostile-input handling, isolated worktree protocol, independent-review gates and publication boundaries.
2. Bind the exact repository, base/head revisions and review scope using the supplied helpers; keep private work products outside the skill source.
3. Run the independent reviewers and cross-review the evidence. Verify every finding manually against current lines, scope and a concrete reproducer.
4. Resolve disagreement, deduplicate findings and complete the required clean review rounds before declaring the review complete.
5. Build and validate the requested review artifacts, preserving draft/posting authorization and safe server/worktree lifecycle rules. Resolve scripts relative to this canonical skill directory.

## Workflow references

- [Review safeguards, scope and artifact contract](references/workflow-01.md)
- [Independent review and validation workflow](references/workflow-02.md)
- [Re-review and canonical installation](references/workflow-03.md)
