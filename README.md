# dotfiles

Personal dotfiles and Arch Linux workstation automation managed with Ansible,
`uv`, and `go-task`.

[![ansible](https://github.com/tenhishadow/dotfiles/actions/workflows/ansible.yml/badge.svg)](https://github.com/tenhishadow/dotfiles/actions/workflows/ansible.yml)
[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/tenhishadow/dotfiles)

The default workflow is user-level and sudo-free. Privileged workstation and
browser policy changes remain explicit opt-ins. The former
`tenhishadow/ans-workstation` automation now lives here under that boundary.

## Requirements

- `git`, `go-task`, and `uv` for the default user install
- `python3` on PATH for `go-task doctor`, `go-task dotfiles:plan`, the system
  and policy reports, the Actions dependency report and repository validation
- Arch Linux and `sudo` for the opt-in system and policy layers
- Docker for full local validation
- Node.js and npm for repository validation; `go-task doctor` checks the version
  required by the pinned Renovate. npm and a Node.js release that satisfies the
  `engines` fields in the managed Codex/MCP lockfiles for those runtimes
- Go and Neovim for the complete local dependency-upgrade workflow

On Arch Linux:

```bash
sudo pacman -Syu --needed git go-task python uv
```

The default task checks for Git and uv before uv sets up the locked Python
environment. It never invokes `sudo`. Environment support and test coverage are defined in
[`docs/architecture.md`](docs/architecture.md).

## Quick Start

```bash
git clone https://github.com/tenhishadow/dotfiles.git "$HOME/.dotfiles"
cd "$HOME/.dotfiles"
go-task dotfiles:plan   # what would change, conflicts first
go-task dotfiles:check  # full dry run; stops on the same conflicts
go-task                 # apply
go-task dotfiles:plan   # every path now reads "keep"
```

`go-task` runs `playbook_install.yml` only. It checks every destination before
the first write and lists conflicts at managed paths. Local regular files at
copy-once destinations keep their contents. [Adoption](docs/adoption.md#existing-files) explains how
to keep such a file, for example the `~/.bashrc` of a new account. The run then
links payloads from `dotfiles/` into `$HOME` and removes only explicitly listed
legacy symlinks that resolve into the repository payload.

Before using this repository on another account or fork, review
`inventory/host_vars/this_host/dotfiles.yml`. Before any privileged apply,
inspect the read-only reports:

```bash
go-task doctor
go-task system:report
go-task browser-policies:report
```

## Execution Layers

| Layer | Check or report | Apply | Privileged |
| ----- | --------------- | ----- | ---------- |
| User dotfiles | `go-task dotfiles:check` | `go-task` | No |
| Arch workstation | `go-task system:check` | `go-task system` | Yes |
| Browser, Thunderbird, and VS Code policies | `go-task browser-policies:check` | `go-task browser-policies` | Yes |
| All layers | Individual checks above | `go-task all` | Yes |

`go-task all` is an explicit aggregate, not the default. The canonical layer
and safety model is in [`docs/architecture.md`](docs/architecture.md).

## Common Tasks

This table is the canonical operator command reference. Other public tasks
remain discoverable with `go-task --list`; internal helpers stay hidden.

| Command | Purpose |
| ------- | ------- |
| `go-task` | Apply user-level dotfiles only. |
| `go-task all` | Apply user dotfiles, system configuration, and policies in order. |
| `go-task dotfiles:check` | Dry-run the user-level playbook with diff output. |
| `go-task dotfiles:plan` | Preview paths, timer enablement and legacy cron removal, conflicts first; add `-- --strict` to fail on a conflict. |
| `go-task update` | List incoming changes to live files, fast-forward the clone, and apply user-level dotfiles; `dotfiles-update` runs it from any directory. |
| `go-task doctor` | Report tool paths, versions, and readiness for the user install, repository validation, system layers, and agent tools; fail when the user install is not ready, or any group with `-- --strict`. |
| `go-task system:check` | Dry-run the opt-in Arch workstation playbook. |
| `go-task system` | Apply the opt-in Arch workstation playbook. |
| `go-task system:list` | List system playbook tasks. |
| `go-task system:report` | Report managed system paths and relevant local services. |
| `go-task browser-policies:check` | Dry-run policy management. |
| `go-task browser-policies` | Apply system policy files. |
| `go-task browser-policies:report` | Report expected policy paths and installed applications. |
| `go-task test:system` | Validate package targets and convergence of all layers in a disposable Arch container. |
| `go-task test:python` | Run pytest through the locked environment; pass selectors after `--`. |
| `go-task test:agent-tooling` | Validate managed Codex configs, dependency locks, and hook behavior. |
| `go-task deps-upgrade` | Update every managed dependency pin and lock locally without committing or pushing. |
| `go-task ci:static` | Run the shared cheap CI gate without Neovim, Docker, or host writes. |
| `go-task verify:fast` | Run static repository checks without Docker or managed-host writes. |
| `go-task verify` | Run the full local validation aggregate, including Docker-backed checks. |
| `go-task lint` | Run `ansible-lint`. |
| `go-task lint:markdown` | Lint tracked and untracked, nonignored Markdown with the shared repository rules. |
| `go-task lint:python` | Run the shared Ruff, formatting, and Pylint pre-commit hooks. |
| `go-task yamllint` | Lint YAML through the locked Python environment. |
| `go-task vint` | Lint Vimscript with Neovim syntax enabled. |
| `go-task test:nvim` | Run the isolated Neovim smoke test. |
| `go-task test:nvim:profile` | Run the Neovim smoke test and report startup metrics. |
| `go-task docs:nvim-keymaps` | Regenerate the Neovim keymap manual. |
| `go-task docs:nvim-keymaps:check` | Verify that the keymap manual is current. |
| `go-task superlinter` | Run Super-Linter locally in Docker. |
| `go-task codex:install` | Install lockfile-resolved Codex, Context7, and Playwright packages. |
| `go-task codex:mcp:install` | Install only the lockfile-resolved MCP packages. |
| `go-task pacdiff` | List pending pacman `.pacnew` and `.pacsave` files. |

For GitHub API access, `go-task deps-upgrade` uses `PINACT_GITHUB_TOKEN`, then
`GITHUB_TOKEN`, then an authenticated `gh` CLI. It never stores credentials,
creates commits, or pushes.

## Neovim Formatting

`:Format` formats the current buffer on demand. Use `:ConformInfo` to inspect
formatter resolution; formatting never runs on save or falls back to LSP.

## Repository Layout

| Path | Purpose |
| ---- | ------- |
| `dotfiles/` | Canonical user payload linked into `$HOME`. |
| `inventory/host_vars/this_host/` | Dotfiles mappings, system values, security values, and policy overrides. |
| `roles/dotfiles/` | Default user-level role. |
| `roles/system/` | Opt-in Arch workstation role, including TuneD integration for Plasma profiles and periodic TRIM. |
| `roles/browser_policies/` | Opt-in policy role. |
| `.test/` | Static checks, isolated fixtures, and the Arch convergence harness. |
| `.agents/skills/` | Canonical repository workflows for Codex and other agents. |
| `.claude/skills/` | Claude Code discovery links to the canonical repository skills. |
| `AGENTS.md` | Canonical repository instructions for AI agents. |
| `CLAUDE.md` / `GEMINI.md` | Native provider adapters importing `AGENTS.md`. |
| `docs/` | Architecture, ADRs, security, privacy, adoption, and migration notes. |

## AI Tooling

Repository rules live in the root `AGENTS.md` and applicable ancestor files;
nested rules add scope-specific guidance. Skills load task-specific workflows
on demand, keeping the always-on instructions focused.

| Client | Repository instructions | Skill discovery |
| ------ | ----------------------- | --------------- |
| Codex | Startup `AGENTS.md` chain; consult the root map for deeper paths | `.agents/skills/` |
| Claude Code | `CLAUDE.md` imports `AGENTS.md`; consult the root map for scoped rules | `.claude/skills/` links to the canonical skills |
| Gemini CLI | `GEMINI.md` imports `AGENTS.md`; consult the root map for scoped rules | Native `.agents/skills/` alias |
| GitHub Copilot | `AGENTS.md` and concise `.github/` review instructions | `.agents/skills/` |

Codex builds its [instruction chain](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
from the repository root to the working directory at startup; the root map
identifies deeper instructions to read before editing those paths.
Claude Code v2.1.277+ can read `AGENTS.md` natively when no ancestor `CLAUDE.md`
or `CLAUDE.local.md`
takes precedence. The small import adapter remains supported and preserves
compatibility with sessions that do not enable native discovery. It imports
the root contract, not every nested file. See the upstream
[instruction-loading rules](https://code.claude.com/docs/en/memory#agentsmd).

`validate-dotfiles-change` selects checks for the affected contract;
`write-markdown` maintains documentation; the two dotfiles-test skills write
or review validation code. `prepare-dotfiles-pr` handles reviewed commits and
PR preparation within the user's publication scope.
`go-task docs:instructions:check` checks recognized
references, native imports, and Claude skill links. It includes the managed
user skills and excludes generated Neovim workspaces. The root map is the
fallback for nested rules. The check verifies the files and references,
while each client controls which instructions it loads in a session.

Only Codex has a managed command hook. The Google configuration targets
Gemini CLI. It does not configure Antigravity CLI or manage account settings.

The managed user payload places a locally adapted, explicit-only Ponytail skill
in `~/.agents/skills/`, the cross-agent user skill
location. It defaults to lite and Codex cannot invoke it implicitly. Codex
profiles, hooks, launchers, manifests,
and lockfiles are linked from `dotfiles/`; writable authentication, trust,
history, databases, credentials, and `~/.codex/config.toml` remain local.
`go-task codex:install` uses `npm ci`; agent startup never downloads packages.
`go-task test:agent-tooling` checks managed configs, exact npm lock agreement,
integrity hashes, and the hook's real JSON interface. `go-task test:python`
runs the complete pytest regression suite.

Context7 and the official OpenAI documentation server are sufficient for this
repository's public documentation work. Playwright, Grafana, and GitHub writes
remain disabled unless a dedicated profile enables them. See
[`docs/privacy-policy-surfaces.md`](docs/privacy-policy-surfaces.md).

The formats and discovery paths follow the
[Agent Skills specification](https://agentskills.io/specification) and upstream
[Codex](https://learn.chatgpt.com/docs/build-skills),
[Claude Code](https://code.claude.com/docs/en/skills),
[Gemini CLI](https://geminicli.com/docs/cli/using-agent-skills/) and
[Copilot](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)
skill documentation, checked on 2026-09-30. The vendored Ponytail skill records
its upstream version and commit in its own metadata.

## Validation

Use the narrowest command that observes the changed behavior. Run spelling and
format hooks before expensive integration jobs. Contract tests must also work
from a clean checkout without ignored runtime installations; a warm local
workspace cannot substitute for CI setup. Broad changes finish with:

```bash
go-task verify
```

`go-task verify` does not apply configuration to the local workstation. It
runs static checks, isolated Neovim checks, convergence of all three Ansible
layers in a disposable Arch container, and Super-Linter. The convergence test
requires a successful first apply, post-install assertions, and a second apply
with zero changes. Check mode remains a preview, not an idempotency proof.

Python tests use pytest functions and fixtures; the same locked runner and
pre-commit hooks run locally and in CI. For a focused run, for example:

```bash
go-task test:python -- .test/test_ssh_config.py -q
```

Test value, removal criteria, Python style, and layer boundaries are recorded in
[`docs/adr/0001-validation-strategy.md`](docs/adr/0001-validation-strategy.md).

To use private caches on this host, copy `local.env.example` to `local.env`,
then uncomment and set the entries you need. The file is loaded automatically
by the user-level install targets and by the container test, ignored by Git,
and masked from the Super-Linter container. Without it, public upstream
sources remain the default. The legacy `.test/system/local.env` location is
still read when no root `local.env` exists.

```bash
cp local.env.example local.env
chmod 600 local.env
go-task test:system
```

The pacman URL must be an HTTPS `Server` template containing literal `$repo`
and `$arch` placeholders. The Python URL must be an HTTPS PEP 503 index. The
harness exports exact requirements and hashes from `uv.lock`, installs them
through that index, and disables later project syncs so a private URL cannot
enter the lock file. Configured mirrors fail closed instead of falling back to
public sources. Select another env file for a one-off run with
`DOTFILES_TEST_ENV_FILE=/absolute/path go-task test:system`.

## Operator Documentation

- [`docs/architecture.md`](docs/architecture.md): layers, environments, and safety boundaries
- [`docs/adoption.md`](docs/adoption.md): first-use, forking, and [2.x upgrade](docs/adoption.md#upgrading-from-2x) guidance
- [`docs/security-notes.md`](docs/security-notes.md): personal-baseline security caveats
- [`docs/privacy-policy-surfaces.md`](docs/privacy-policy-surfaces.md) describes managed privacy and AI-client surfaces.
- [`docs/privacy-package-review.md`](docs/privacy-package-review.md) lists package network behavior, controls and evidence.
- [`docs/migration-from-ans-workstation.md`](docs/migration-from-ans-workstation.md): former repository location map
- [`roles/dotfiles/README.md`](roles/dotfiles/README.md): user role contract
- [`roles/system/README.md`](roles/system/README.md): system variables, paths, validation, and rollback
- [`roles/browser_policies/README.md`](roles/browser_policies/README.md): policy targets, validation, and rollback

GitHub Actions gates expensive checks behind the static validation job. It
selects Neovim, container convergence, and Linux/macOS user installation checks
from the changed paths; scheduled checks also detect rolling Arch breakage.
Super-Linter covers complementary formats after the static gate. Local
`go-task verify` retains full validation without applying the workstation.

One weekly workflow opens or refreshes a consolidated dependency PR, including
Python and npm locks, Neovim plugins, hooks, Actions, and repository tools.
Renovate's competing PR producer is disabled. `go-task deps-upgrade` performs
the same refresh locally without committing or pushing. See
[Dependency Updates](docs/dependency-updates.md) for coverage, compatibility
boundaries, and the `RELEASE_TOKEN` setup needed to publish automated PRs.
[Contributing](CONTRIBUTING.md) defines branches, PR titles, squash merges,
labels, and release behavior for people and AI agents.
