# Adoption Guide

The lowest-risk first check is:

```bash
go-task dotfiles:check
```

That command runs the user-level dotfiles playbook in check mode with diff
output. The Taskfile checks `uv` and `git`, then syncs locked local dependencies;
it never installs host packages or invokes `sudo`. The playbook uses
`become: false` and does not apply system-wide configuration.

Review `inventory/host_vars/this_host/dotfiles.yml` before applying the
user-level workflow on another account or fork.

Use the read-only dotfiles report to check current destinations:

```bash
go-task dotfiles:plan
```

The user-level apply command is:

```bash
go-task
```

That command applies only the user-level dotfiles workflow. It runs
`playbook_install.yml`, links managed files from `dotfiles/` into `$HOME`, and
does not apply system-wide configuration. It can still replace managed
destinations with symlinks and remove listed legacy symlinks only when they
resolve into the repository payload.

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

`go-task system:check` runs Ansible check mode for the opt-in system playbook
after local dependency checks and sync. It does not install host packages.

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
