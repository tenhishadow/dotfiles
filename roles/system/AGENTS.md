# Arch workstation role

Follow [the role flow](README.md#role-flow) and the root validation matrix.
Keep OS and virtualization checks based on `ansible_facts`. Calculate execution
guards and validate inputs before changing the host. Preserve per-task
privilege escalation and existing `backup: true` settings.

## Packages and services

- Follow [the package rules](vars/AGENTS.md). Keep official packages under
  `pkg` and the non-root helper build under `aur`. Enable multilib only with
  its database present. Never refresh unrelated databases during bootstrap.
- Forced handlers can run after a task fails. Gate SSHD restarts on effective
  configuration validation and time restarts on successful daemon activation.
- Add reset-style systemd drop-ins through `system_dropins` and
  `tasks/sys-dropins.yml`. Keep SSHD's include check and validation separate.
- Skip Docker in containers and CI. Keep overlay configuration behind
  `system_docker_overlay_options_enabled`. Preserve the active TuneD profile
  on idle runs and verify power transitions on physical hardware.
- Keep role sysctls in `system_sysctl_default_settings` and host overrides in
  `system_sysctl_settings`. Use `/etc/security/limits.d/` and `/etc/modprobe.d/`
  for limits and module options.

## Time

- Select Chrony on VMs and timesyncd on physical hosts in
  `tasks/time-backend.yml`. A disabled backend has no fallback. Skip both
  timezone and daemon changes in containers and CI.
- Keep the timesyncd drop-in under `time`. Reject unmanaged unit overrides and
  validate Chrony configuration before switching services. Exclude the selected
  daemon and its waiter from conflict masks. Unmask before enabling.
- If a waiter was enabled, active, or starting, enable the new backend's waiter
  for the next boot. Otherwise leave it disabled. Never start a blocking waiter
  during apply. Verify reboot behavior on a VM.
