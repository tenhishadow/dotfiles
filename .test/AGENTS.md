# Tests

Follow the root validation matrix and
[ADR 0001](../docs/adr/0001-validation-strategy.md). Keep one owner for each
failure mode. Exercise real behavior at the cheapest layer that observes it.

## Owners

- Use pytest via `go-task test:python` for Python and CLI contracts. Pass
  selectors after `--`. Keep one-off helpers local. Reuse the fixtures in
  `.test/conftest.py` for bounded commands, Git, executable stubs and workflows.
- Extend the disposable homes in `.test/test_dotfiles_role.py` for ownership,
  migration and plan cases. Compare the filesystem and Ansible recap, including
  expected failures. Never point a fixture at the user's home or session.
- Use `.test/role_contracts.yml` for native input and backend selection cases.
  Require the expected rejection reason. Keep runtime checks in the roles.
- Use `go-task test:system` for Arch packages, state and convergence.
  Keep the early container guards in `.test/system/exec.sh`. Never run it or
  its privileged fixtures directly on the workstation. Use
  `.test/assert_ansible_convergence.py` for second passes.
- Run Neovim tasks sequentially. Align fixture names with
  `.test/nvim/smoke.lua` and reuse `config.languages`. Local parsers and
  language servers can be optional. CI requires installed parsers and real
  answers from the servers in `NVIM_LSP_REQUIRED`.

## Isolation

Keep pytest offline and deterministic. Use temporary paths and stub only
external effects. Declare runtime prerequisites in the owning integration job.
Fake facts and service commands prove task logic only.

The hidden Neovim HOME and XDG directories are scratch. Private mirrors belong
in the ignored root `local.env`. Keep test fixtures out of Renovate.
