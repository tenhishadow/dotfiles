# Scope

Applies to `dotfiles/`.

This directory is the canonical user-level payload linked or seeded into
`$HOME` by `playbook_install.yml`. The root `AGENTS.md` owns repository-wide
security, language, and execution-scope rules.

## Edit Here When

- Changing a managed dotfile or directory payload.
- Updating canonical user configuration that should be symlinked into
  `$HOME`.
- Adding fixtures that are part of the user's desired home configuration.

## Do Not Put Here

- Generated test copies, caches, and application runtime state.
- System-wide `/etc` configuration; use an opt-in playbook or role instead.

## Mapping Rules

- A new destination needs an inventory entry. `inventory/AGENTS.md` owns the
  choice between a link and a copy-once baseline, and the entry form.
- Skills under `dotfiles/.agents/skills/` are managed user-level payloads for
  other repositories. Repository workflows belong in root `.agents/skills/`.

## Owner Decisions

- `dotfiles/.ssh/config` contains explicitly chosen owner policy. Preserve its
  settings unless the owner explicitly requests an SSH configuration change.
  Do not revise them during hardening, modernization, cleanup, or AI review,
  and do not weaken their contract tests to substitute an agent's preferences.
  The config is the canonical source for these values; the native SSH tests
  enforce the selected defaults and host-specific override precedence.
