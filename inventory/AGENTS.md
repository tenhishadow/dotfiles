# Scope

Applies to `inventory/` and `inventory/host_vars/`.

This area defines local host data for the dotfiles, system, and browser policy
playbooks.

The root `AGENTS.md` owns role naming, security, and execution-scope rules.

## Source Of Truth

- `hosts.yml` defines the local `this_host` inventory target.
- `host_vars/this_host/dotfiles.yml` owns dotfile mappings and cleanup.
- `host_vars/this_host/browser_policies.yml` owns browser, Thunderbird, and VS
  Code policy overrides.
- `host_vars/this_host/system.yml` owns non-security system role values.
- `host_vars/this_host/security.yml` owns SSHD, sysctl, and limits
  security-sensitive workstation values.
- New destinations require a `dotfiles_mapping` or `dotfiles_baseline_files`
  entry; files inside an already mapped directory inherit its symlink.
- System role values are used only by `playbook_system.yml`.
- Browser, Thunderbird, and VS Code policy values are used only by
  `playbook_browser_policies.yml`.
- Do not recreate monolithic `host_vars/this_host.yml`; keep ownership split
  across the directory files above.

## Editing Rules

- Keep paths, modes, owners, and groups explicit.
- Keep cleanup entries narrow, intentional, and reviewable.
- Keep variables declarative; avoid embedding procedural logic in inventory.
- Keep `dotfiles_mapping` entries in `name`, `payload`, `dest` form, with
  `payload` relative to `dotfiles_location` and an absolute `dest`. The role
  creates parent directories. Use `dotfiles_directories` only for extra ones.
  Set the optional link flag `enabled` to a boolean for platform exceptions.
- Use copy-once baselines for application-rewritten configurations so the
  application cannot write runtime state through a repository symlink.
  Keep the shared Git configuration linked. Write personal settings to the
  local include described in [privacy surfaces](../docs/privacy-policy-surfaces.md).
- Do not add generated XDG desktop state such as `user-dirs.dirs` to
  `dotfiles_mapping`; `xdg-user-dirs-update` owns that local file.
