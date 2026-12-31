# Security Notes

This repository is a personal Arch Linux workstation baseline, not a generic
hardening benchmark.

Some settings optimize for local workstation usability and may not be
appropriate for servers, shared systems, or regulated environments. Review the
intent and impact before applying privileged layers.

Review especially:

- SSHD authentication and session settings
- Docker group membership
- IPv6 disablement
- Browser policy destinations. Existing targets must be regular files. The
  role archives matching Chromium backups outside the managed directory and
  fails on a name collision.
- The [user restore timer](../roles/dotfiles/README.md#neovim-restore), which
  runs plugin build commands as the user without weakening cron protections
- Thunderbird policy settings and profile separation
- AI client telemetry and prompt logging settings
- Sysctl tuning
- Package installation in the opt-in system layer
- TuneD's privileged desktop profile bridge and host-specific CPU policy
- AUR helper source, PKGBUILD, and build behavior in the opt-in system layer
- The configured NTP sources and Chrony's permission to step a VM clock that
  differs by more than one second, including after startup. Review the
  [time synchronization policy](../roles/system/README.md#time-synchronization)
  before using these defaults for workloads sensitive to backward clock steps.
- npm, Yarn, pip, Terraform, K9s, and other user-level tool defaults

Do not treat these values as universally secure. Adapt them to the host, threat
model, users, and operational requirements.

The optional TuneD bridge uses the distribution's D-Bus and authorization
policy without adding local permission overrides. It must be the sole owner
of the desktop power-profile API; review competing power managers before
enabling it. See [the system role](../roles/system/README.md#plasma-power-profiles).

Periodic TRIM is opt-in through `system_fstrim_enabled`. On encrypted storage,
discard propagation can reveal allocation patterns; enabling the timer does
not change the existing encryption policy or boot arguments.

Privacy-focused dotfiles can reduce background checks, notifications, telemetry,
or audit submissions. The npm baseline disables audit submission. Run
`npm audit` explicitly for a project when needed. The role keeps package
manager credentials out of linked files by [seeding local copies](adoption.md#package-manager-settings).
Terraform checkpoint calls are also disabled. Review Terraform and provider
updates explicitly for upgrades and security bulletins.
