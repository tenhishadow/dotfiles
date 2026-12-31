---
name: validate-dotfiles-change
description: >-
  Select and run repository checks after a change or CI failure. Use to verify
  behavior, investigate a failed check, or assess validation coverage.
---

# Validate Dotfiles Changes

Run from the repository root. The root `AGENTS.md` validation matrix selects
the checks. Read `docs/adr/0001-validation-strategy.md` only when the matrix
does not settle which layer to use.

## Workflow

1. Read `git status --short` and the affected diff, including untracked files.
   Pick the smallest matrix check for each changed contract; use
   `go-task verify` only for broad cross-layer changes.
2. Run cheap format and spelling hooks first, then the selected checks and
   `go-task diff-check`. Send long output to a temporary log; read its exit
   status and tail, and search the log only after a failure.
3. Work in the current session. Start subagents only when the user asks for
   them, and set `model: sonnet` for running checks and reading logs.
4. Fix failures and rerun only the affected checks. For a CI failure, reproduce
   its checkout and setup. Add a regression assertion only for changed behavior
   or a demonstrated gap.

Use locked dependencies; never refresh locks to make a check pass. Run apply
behavior only in the disposable harness, never on the workstation. Check facts
about external tools against the primary source and the locked version.

## Completion

Report passed, failed, and blocked checks separately. Do not claim a skipped
check passed, and keep check mode, container, and VM evidence apart.
