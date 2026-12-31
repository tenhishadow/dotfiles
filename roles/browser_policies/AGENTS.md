# Application policies

Follow the [role contract](README.md) and the parent role instructions.

- Check the upstream policy name, type and scope. Preserve JSON types in YAML
  and keep browser-specific keys on their own target.
- Add a literal rendering check in `.test/system/verify.yml` for a new policy
  contract. Update the [privacy surfaces](../../docs/privacy-policy-surfaces.md).
- Before dropping or renaming a target, document removal with
  `browser_policies_state=absent` while the old target is still enabled.
  Never remove other policy files found in the same directory.
