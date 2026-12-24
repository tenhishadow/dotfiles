# Migration From ans-workstation

The old standalone repository was `tenhishadow/ans-workstation`.

The workstation automation now lives in this repository as the opt-in system
layer:

| Old concern | New location |
| ----------- | ------------ |
| System role | `roles/system/` |
| System playbook | `playbook_system.yml` |
| System host values | `inventory/host_vars/this_host/system.yml` |
| Security-sensitive host values | `inventory/host_vars/this_host/security.yml` |
| Check system layer | `go-task system:check` |
| Apply system layer | `go-task system` |
| Test system packages and role behavior | `go-task test:system` |

The default `go-task` command in this repository does not apply system-wide
configuration. It runs `playbook_install.yml` and remains limited to the
user-level dotfiles workflow.

That workflow no longer replaces existing files. A destination that is not a
link into this repository stops the run before the first change; see
[Existing Files](adoption.md#existing-files) for keeping a copy and for links
left by a moved clone. A local `~/.pam_environment` stays in place.

The [daily Neovim restore](../roles/dotfiles/README.md#neovim-restore) now
uses a user timer. The next user apply retires the old managed cron entry
without changing the system cron service.

Subsequent system-layer additions include the optional TuneD bridge for
Plasma profiles, controlled by `system_tuned_enabled`. Its configuration and
service lifecycle live in the system role; see the
[current ownership and rollback](../roles/system/README.md#plasma-power-profiles).

The system role also owns opt-in periodic TRIM through `system_fstrim_enabled`;
its scoped `fstrim` tag enables the existing upstream timer without migrating
storage or boot configuration.

The consolidated system role now owns time-backend selection. With the
applicable backend enabled, virtual machines use a validated `/etc/chrony.conf`,
while physical systemd hosts use the timesyncd drop-in. The selected unit is
explicitly unmasked, and competing NTP units are stopped and masked. Disabling
the applicable backend selects no fallback daemon. This remains part of the
explicit opt-in system layer and is not applied by the default dotfiles
workflow.

On physical hosts, the next system apply removes the old explicit
`FallbackNTP` line from the managed drop-in unless inventory supplies a
nonempty `system_ntp_fallback_servers` list. The primary pools stay the same.
Preview the diff with `go-task system:check -- --tags time` and expect a
timesyncd restart if the file changes.
