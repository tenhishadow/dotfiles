# User dotfiles

Follow the root and `roles/AGENTS.md`. This role runs locally without sudo.

- Validate inputs in `tasks/validate.yml`. Classify paths in `tasks/plan.yml`
  before mutation. The report and apply tasks consume the same decisions.
- Derive parents from destinations. Reserve `dotfiles_directories` for extra
  directories. Check ancestors, aliases and backup collisions before adoption.
- Preserve foreign paths and local baseline contents. Only migrate declared
  legacy links. Never write into the payload through a destination directory.
- Keep scheduled restore in the user session. Include enablement in the plan.
  Never modify account services or cron when targeting a different home.
- Extend `.test/test_dotfiles_role.py` for path changes. Exercise real cron
  migration only through the disposable Arch harness.
