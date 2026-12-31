# Adoption Guide

Start with the read-only plan:

```bash
go-task dotfiles:plan
```

The first line counts the actions; conflicts and changes to existing paths
follow before new links. The list comes from the role itself, including
timer links and named cron removals. The command succeeds even when it finds a
conflict; `go-task dotfiles:plan -- --strict` does not.

The plan does not list modes. The role sets `0700` on the parent directories of
managed files, such as `~/.config`; the full preview below shows each one.

Then preview the whole playbook with diff output:

```bash
go-task dotfiles:check
```

The Taskfile checks `uv` and `git`, then syncs locked local dependencies; it
never installs host packages or invokes `sudo`. The playbook uses
`become: false` and does not apply system-wide configuration.

Review `inventory/host_vars/this_host/dotfiles.yml` before applying the
user-level workflow on another account or fork.

The user-level apply command is:

```bash
go-task
```

That command applies only the user-level dotfiles workflow. It runs
`playbook_install.yml`, links managed files from `dotfiles/` into `$HOME`, and
does not apply system-wide configuration. It replaces or removes a path only
when that path is a symlink into the repository payload.

## Existing Files

The role never overwrites a file, directory, or symlink that is not its own. It
checks all destinations first, so one conflict leaves the whole home unchanged.
A path that belongs to another user, for example after a command under `sudo`,
and a parent directory that you cannot enter or change are conflicts too.
Earlier revisions replaced existing files without a copy.

A new account usually has its own Bash files. Move them away, or name the exact
paths to keep:

```bash
go-task -- -e '{"dotfiles_adopt_paths": ["/home/me/.bashrc", "/home/me/.bash_profile"]}'
```

The role renames each named path to `<path>.before-dotfiles` and links the
managed file in its place. It refuses when that name is already taken or is a
managed path itself. To undo one, delete the link and rename the copy back.
`go-task dotfiles:check` accepts the same argument and changes nothing.

Put host-local shell settings in `~/.bashrc.d/.env`; the managed `~/.bashrc`
sources it last. It skips the file without a message unless it is executable,
so run `chmod 700 ~/.bashrc.d/.env` once.

Links into another checkout are not its own either. After moving the clone,
review the old links and then replace `-print` with `-delete`:

```bash
find "$HOME" -xdev -type l -lname '/old/clone/dotfiles/*' -print
```

## Upgrading from 2.x

Review incoming changes on the tracking branch before moving the checkout.
Existing links expose new payloads as soon as the branch moves. Avoid
`go-task update` and `dotfiles-update` during this migration because both
apply immediately after the fast-forward.

```bash
git fetch
git diff --stat HEAD...'@{upstream}' -- dotfiles inventory
git merge --no-autostash --ff-only '@{upstream}'
go-task dotfiles:plan
```

Resolve conflicts and review the plan before running `go-task`.

- A foreign file at a managed link destination stops the whole run before
  writes unless explicitly adopted. [Existing Files](#existing-files)
  describes backup names and collisions. A copy-once destination keeps
  existing local file contents and enforces the declared owner and mode.
- The daily Neovim restore moved from cron to a user timer. Rename
  `dotfiles_nvim_restore_cron_enabled` to `dotfiles_nvim_restore_timer_enabled`
  in your inventory. The next apply retires the old cron entry.
- `~/.gemini/settings.json` becomes a local copy instead of a link, and later
  payload changes no longer reach it. `~/.pam_environment` is removed when it
  still links into this repository.
- For Brave upgrades from v2.0.0, check `go-task browser-policies:report`
  for `10-tenhishadow-managed.json`. The old file can override the new one.
  Follow the [policy rollback notes](../roles/browser_policies/README.md#rollback).
- Browser, Thunderbird, and VS Code policies gained privacy defaults, and the
  physical-host timesyncd drop-in loses its `FallbackNTP` line. Both layers stay
  opt-in; preview them with `go-task browser-policies:check` and
  `go-task system:check`. The
  [migration notes](migration-from-ans-workstation.md) describe the time change.

## Desktop and signing settings

`~/.config/kxkbrc` and `~/.config/mimeapps.list` are now copy-once files.
On the next apply, links to their canonical payloads become private local
files. Local changes survive later applies. To return to an older revision
that links them, back up those copies outside the managed paths and review
the old plan first.

On macOS, the role leaves `~/.gnupg/gpg-agent.conf` alone. If a previous
apply linked it, inspect the link and replace it with a local configuration
before testing interactive signing.

## Package manager settings

The user role seeds `~/.npmrc`, `~/.yarnrc` and `~/.config/pip/pip.conf` once.
Review `go-task dotfiles:plan` before applying. Links to the matching payload
become private local files. Existing local files keep their contents. An
entry marked `differs from payload` can reflect an intentional local edit.
Review later changes to the defaults manually.

Before migrating, check for uncommitted changes to these payloads. If a
tool wrote credentials into the checkout, keep those changes out of Git.
Back up local files outside the checkout before returning to a revision
that links them.

## Updating and Returning

`go-task update` lists the incoming changes to live files and inventory,
fast-forwards the clone, and applies the user-level layer. The shell command
`dotfiles-update` does the same from any directory. Local edits stay. Git stops
before moving when an incoming file has one, the branches have diverged, or the
upstream branch is gone.

Before returning to a revision that uses cron, stop the
[restore timer](../roles/dotfiles/README.md#neovim-restore):

```bash
go-task -- -e '{"dotfiles_nvim_restore_timer_enabled": false}'
```

Linked files change with the clone, before the playbook runs and even when it
fails. Git prints the revisions as `Updating <old>..<new>`. Run this in the
clone to return without losing local edits:

```bash
git reset --keep <old>
go-task
```

Review remaining state after rollback.

- A link that only the newer revision manages stays and dangles; delete it.
- Copy-once files are never updated after the first copy.
- Neovim plugins return with `:Lazy restore`, agent tools with
  `go-task codex:install`.
- System and policy layers need their own check and apply.

## Privileged Layers

Do not blindly run these privileged apply commands:

```bash
go-task all
go-task system
go-task browser-policies
```

Run check mode first:

```bash
go-task system:check
go-task browser-policies:check
```

When `sudo` needs a password, append `-- --ask-become-pass` to any of these
commands. `go-task all` then asks once for each of its playbook runs.

`go-task system:check` runs Ansible check mode for the opt-in system playbook
after local dependency checks and sync. It does not install host packages, so on
a new host it stops at the first service whose package is missing. Install the
packages first with `go-task system -- --tags pkg`, then review the rest.

Read-only reports are available before privileged review:

```bash
go-task doctor
go-task system:report
go-task browser-policies:report
```

Review these host values before privileged use:

- `inventory/host_vars/this_host/dotfiles.yml`
- `inventory/host_vars/this_host/system.yml`
- `inventory/host_vars/this_host/security.yml`
- `inventory/host_vars/this_host/browser_policies.yml`
- `roles/system/defaults/main.yml` AUR helper defaults

Also review time-daemon selection before applying the system layer. With the
default backend flags, virtual machines use Chrony and permit corrections
larger than one second to step at any update so suspended guests can recover
promptly; physical hosts use `systemd-timesyncd`. Disabling the backend for the
detected host class selects no fallback daemon. Confirm that VM clock stepping
is acceptable for the workloads on the target host.

Preview just this part of the role with `go-task system:check -- --tags time`.
Containers and CI skip both timezone changes and time-daemon management. The
[time synchronization contract](../roles/system/README.md#time-synchronization)
includes read-only verification for physical hosts and VMs.

The local host values are personal workstation choices. They are not a generic
security baseline and should not be copied to servers, shared systems, or other
workstations without review.

Before enabling `system_tuned_enabled`, review the hardware-specific profile
policy and existing power managers;
the [system role](../roles/system/README.md#plasma-power-profiles) documents
the scoped apply, service guards, and rollback.

This host also enables `system_fstrim_enabled`. Confirm discard support and
the desired encrypted-storage policy before adopting
[periodic TRIM](../roles/system/README.md#periodic-trim).

Review `docs/privacy-policy-surfaces.md` before adopting the managed privacy
dotfiles and browser, Thunderbird, or VS Code policies. The repository does not
manage secrets, AI account state, kubeconfigs, mail profiles, browser profiles,
or private registry credentials.

For a fork, start by adjusting inventory values and dotfile mappings, then run
the check targets before applying any privileged layer.
