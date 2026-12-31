# dotfiles

User-level role for validating and linking the repository `dotfiles/` payload
into `$HOME`.

This role is the default workflow behind `playbook_install.yml` and `go-task`.
It must stay local, sudo-free, and limited to user-owned paths.

## Variables

Host-specific mappings live in `inventory/host_vars/this_host/dotfiles.yml`.

Core defaults:

| Variable | Purpose |
| -------- | ------- |
| `dotfiles_home` | Destination home directory, normally `ansible_facts.user_dir`. |
| `dotfiles_location` | Repository payload directory used as the symlink source root. |
| `dotfiles_owner` / `dotfiles_group` | Owner and group for created user directories. |
| `dotfiles_directory_mode` | Mode enforced on parent directories of managed files, including existing ones, and the default for extra directories. |
| `dotfiles_mapping` | Managed symlink declarations. |
| `dotfiles_legacy_directory_links` | Exact repository-owned directory links migrated before file linking. |
| `dotfiles_baseline_files` | Copy-once files that applications or hosts may mutate. |
| `dotfiles_directories` | Extra directories not implied by mapping destinations. |
| `dotfiles_cleanup_paths` | Narrow legacy paths removed by the role. |
| `dotfiles_adopt_paths` | Exact existing paths renamed to `*.before-dotfiles` instead of stopping the run. |
| `dotfiles_nvim_restore_timer_enabled` | Enable daily restore under the user systemd manager. |
| `dotfiles_legacy_cron_names` | Exact Ansible cron entries to retire. |

Each mapping item uses a compact model:

```yaml
dotfiles_mapping:
  - name: bashrc
    payload: .bashrc
    dest: "{{ dotfiles_home }}/.bashrc"
```

`payload` is always relative to `dotfiles_location`; the role computes `src`
at apply time. An optional boolean `enabled` on a link defaults to true.
False skips that mapping and leaves any existing destination untouched.
Parent directories for mapping destinations are derived from
`dest` and created automatically. `dotfiles_baseline_files` uses the same item
shape plus an optional `mode`; it copies missing files without overwriting local
changes. A legacy symlink is migrated only when it points to that baseline's
repository payload. `go-task dotfiles:plan` compares existing regular files
with their payloads byte for byte. It reports differences or an unavailable
comparison without printing file contents. Both keep the local file.
Use `dotfiles_directories` only for extra directories that
are not implied by a managed destination.

`dotfiles_legacy_directory_links` supports narrow migrations from an old
directory link to individual managed files. The role removes the old link only
when its normalized target is the declared repository payload. It leaves normal
directories untouched and rejects links to any other target.

Use `dotfiles_cleanup_paths` for narrow, explicit legacy symlink removals. The
role removes only symlinks whose normalized targets are beneath
`dotfiles_location`; it preserves user-owned symlinks, regular files, and
directories so applying this host inventory on another account cannot erase
unrelated local data.

`tasks/plan.yml` decides the action for every destination, each of its parent
directories, legacy links, and cleanup paths before the first write. Its action
table is the ownership contract: only symlinks into `dotfiles_location` are
replaced or removed, and anything else in the way is a conflict that stops the
run. A parent directory linked to `dotfiles_location` or below it and a path that
belongs to another user are conflicts too. List a path in `dotfiles_adopt_paths`
to keep a copy instead; see
[Existing Files](../../docs/adoption.md#existing-files).

A managed link has to name its payload directly. One that reaches the payload
through another path is replaced, because it would break once that path goes. Two
managed paths that a linked directory leads to the same file are a conflict, and
a cleanup path that leads to a managed file is skipped.

Public role variables use the `dotfiles_` prefix; loop variables and registered
facts are also role-prefixed to keep validation output clear.

## Managed Tool Configs

This role now includes safe user-level configs for tools already represented in
the workstation package manifest, including Gemini CLI, K9s, Git Delta,
Terraform CLI, bat, ripgrep, btop, direnv, npm, Yarn, pip, HTTPie, and VLC.
Applications rewrite Gemini CLI settings, VLC first-run answers, KDE keyboard
settings, MIME associations and user configuration for npm, Yarn and pip.
The role seeds those files once. See [package manager settings](../../docs/adoption.md#package-manager-settings)
for the migration and rollback procedure.
See [desktop migration](../../docs/adoption.md#desktop-and-signing-settings)
for existing links and rollback.

Codex ships a secret-free base-configuration example, task-focused profiles,
a deterministic command-safety hook, and an opt-in Ponytail skill. The example
MCP surface is limited to Context7 and the official OpenAI documentation server.
The live `~/.codex/config.toml` is deliberately not linked because Codex writes
project and hook trust state into it; bootstrap a new host from
`dotfiles/.codex/config.example.toml`, then keep its live config local and
owner-only. Grafana and Playwright are disabled unless their dedicated profile
is selected; GitHub writes require the explicit, non-destructive
`github-write` profile. Ponytail's three portable files are linked below the
cross-agent `~/.agents/skills/ponytail` directory. Its local policy defaults to
lite and prevents implicit Codex invocation.
The `codex` launcher prefers the exact dependency graph installed from the
checked-in npm lock, falls back to an existing system Codex, and applies an
owner-only umask before startup so newly created histories and databases do not
inherit a permissive workstation default.
Context7 and Playwright resolve from checked-in npm lockfiles and never download
packages while Codex is starting. After applying the dotfiles on a new machine,
run `go-task codex:install` once to populate the CLI and MCP runtime directories.
A later update changes only the linked manifests. `go-task doctor` reports
installed packages that no longer match them; run the same command again then.

These files are normal dotfiles under `$HOME` or XDG config paths. They do not
include kubeconfigs, tokens, cloud credentials, Terraform registry credentials,
npm tokens, pip indexes, AI account state, MCP credentials, local histories, or
runtime profiles.

Codex authentication, conversation and memory state, hook trust state, MCP
credentials, and the Grafana URL and service-account token file are deliberately
local. The hook does not read workspace files or inject extra model context.
It blocks only unmistakably broad recursive removals and destructive Git
worktree operations at the top command level. It is an accidental-damage guard,
not a shell security boundary or a substitute for secret-handling rules.
Review new or changed hooks with `/hooks` before trusting them.

K9s is configured with `readOnly: true`, so the managed default is intentionally
read-only. Git Delta is the Git pager whenever `delta` is installed. The npm
baseline sets `audit=false`. Run `npm audit` explicitly when needed.

Two payloads assume a Linux workstation. `environment.d` points `SSH_AUTH_SOCK`
at the socket of the `ssh-agent` user service, which the system layer enables;
without that layer, enable such a service yourself. `gpg-agent.conf` names
`/usr/bin/pinentry-curses`. The inventory disables this link on macOS.
Keep the local agent configuration there and verify that the chosen pinentry
can prompt during an interactive signature.

Review `inventory/host_vars/this_host/dotfiles.yml` before applying on another
account.

## Neovim Restore

The host inventory enables `dotfiles-nvim-restore.timer`. The user role
links both units and the enablement link under `timers.target.wants`. When the
user manager is available, apply reloads the units and starts the timer.
Otherwise the next login activates it. A missed daily run can start then.
An alternate `dotfiles_home` only stages files and leaves the session alone.

The oneshot service runs only when `/usr/bin/nvim` is executable. It sets
`NVIM_DOTFILES_RESTORE=1` and `NVIM_USE_MASON=off`, has a 15-minute timeout
and writes to the user journal. Systemd serializes activations of this unit.
Inspect the timer and the last run with

```bash
systemctl --user status dotfiles-nvim-restore.timer
journalctl --user -u dotfiles-nvim-restore.service -n 50
```

Set `dotfiles_nvim_restore_timer_enabled: false` and reapply to remove the
enablement link and stop the timer in a running session. The units stay linked.
The role retires the named legacy jobs when crontab is installed. It preserves
unrelated entries and leaves the system cron service unchanged.

`config.restore` validates one snapshot of `lazy-lock.json` before startup.
It fetches missing or drifted Git plugins, retries builds at verified pins
and checks the resulting commits. Missing pins, invalid specs, reported task
errors and commit mismatches fail the service. Restore never prunes plugins
or rewrites the linked lockfile. Upgrades belong to the
[dependency update workflow](../../docs/dependency-updates.md).

## Role Flow

The role keeps the default install path deterministic:

1. Validate role variables, mapping entries, and every payload source.
2. Classify every destination and stop with the full list of conflicts.
3. Rename adopted paths, then remove repository-owned legacy and cleanup links.
4. Create extra and managed-file parent directories, then link payloads.
5. Migrate repository-linked baselines, then seed missing baseline files.
6. Reconcile the user timer and retire named cron jobs.

## Validation

```bash
go-task dotfiles:check
go-task lint
go-task verify
go-task diff-check
```

These checks preserve the developer's managed home state. The container phase
of `go-task verify` applies the role only to its disposable test account.
