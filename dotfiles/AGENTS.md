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

## Privacy Opt-Outs

- Match environment defaults in `.bashrc` and `.config/environment.d/99-dotfiles.conf`.
  Use `${NAME-default}` for switches where an empty value must stay empty.
  Update the independent tables in `.test/test_privacy_environment.py`.
- Test file settings in `.test/test_privacy_payloads.py`. Name the controls in
  [privacy surfaces](../docs/privacy-policy-surfaces.md) and update the
  [package review](../docs/privacy-package-review.md) where applicable.

## Owner Decisions

- `dotfiles/.ssh/config` contains explicitly chosen owner policy. Preserve its
  settings unless the owner explicitly requests an SSH configuration change.
  Do not revise them during hardening, modernization, cleanup, or AI review,
  and do not weaken their contract tests to substitute an agent's preferences.
  The config is the canonical source for these values; the native SSH tests
  enforce the selected defaults and host-specific override precedence.
