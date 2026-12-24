# Ansible roles

Follow the root Ansible rules and validation matrix. Check the role's own
instructions before editing.

- Prefer a native module. When a tool has no equivalent, use
  `ansible.builtin.command` with `argv` for variable arguments. Reserve
  `shell` for required shell features. Declare change and check-mode behavior.
- Put defaults in `defaults/main.yml` and OS constants in `vars/`. Keep
  templates deterministic and quote explicit modes such as `"0644"`.
- Share guards at the block or import boundary. Keep validation and required
  facts reachable by each supported tag. Dynamic includes need `apply.tags`
  or tags on their children.
- Document whether disabling a feature skips it or removes managed state.
  A forced handler must respect the same safety checks as its triggering tasks.
