# browser_policies

Opt-in role for managing Linux browser, Thunderbird, and VS Code enterprise
policies as root-owned system configuration.

This role writes policy files under `/etc`. It does not manage runtime browser
or mail profiles, cookies, history, cache, session state, local storage, mail
accounts, address books, calendars, VS Code user settings, or VS Code workspace
settings.

## Usage

Dry-run policy changes:

```bash
go-task browser-policies:check
```

Apply policy changes:

```bash
go-task browser-policies
```

The role rejects every system except Arch Linux and then uses sudo, because
policy files are system configuration.

Limit a run to one family with `-- --tags browser_policies_firefox`, or the same
tag for `chromium`, `thunderbird`, or `vscode`. Input validation always runs;
`browser_policies_validate` runs nothing else.

## Managed Policy Targets

| Target family | Managed path behavior |
| ------------- | --------------------- |
| Chromium-based browsers | Writes one generated JSON file under each target managed policy directory. |
| Firefox-based browsers | Owns the complete `policies.json` file for each enabled target. |
| Thunderbird | Owns the complete `policies.json` file for each enabled target. |
| VS Code | Owns the complete `/etc/vscode/policy.json` file for each enabled target. |

Policy destinations must be missing or regular files. The role rejects
directories, symlinks, and special files even during removal.
Policy file writes create Ansible backups before replacing
role-owned files. Chromium loads every file in a managed directory, and a backup
there would override the policy it precedes. The role therefore moves these
backups, including those that its earlier versions left, to the parent
directory, such as `/etc/chromium/policies/`. If a backup of the same name
already exists there, the move fails and preserves both copies. Move the
conflicting backup out of the parent directory and rerun the role.

## Variables

Set host-specific overrides in
`inventory/host_vars/this_host/browser_policies.yml`.

Key defaults:

```yaml
browser_policies_enabled: true
browser_policies_state: present

browser_policies_chromium_enabled: true
browser_policies_firefox_enabled: true
browser_policies_thunderbird_enabled: true
browser_policies_vscode_enabled: true

browser_policies_extension_lockdown_enabled: true
browser_policies_extension_block_message: "Extensions are managed by dotfiles."
browser_policies_chromium_policy_filename: "10-dotfiles-managed.json"
browser_policies_chromium_extension_settings: {}
browser_policies_firefox_extension_settings: {}
browser_policies_thunderbird_extension_settings: {}
browser_policies_vscode_allowed_extensions: {}
```

Public role variables use the `browser_policies_` prefix. Target entries use
short, stable keys:

| Target family | Path key |
| ------------- | -------- |
| Chromium-based browsers | `policy_dir` |
| Firefox-based browsers | `policy_path` |
| Thunderbird | `policy_path` |
| VS Code | `policy_path` |

The task files normalize enabled targets into generated policy file specs
internally before shared file tasks write or remove policy files.

## Chromium-Based Browsers

Add targets to `browser_policies_chromium_targets`. Each item writes one JSON
file into that browser's managed policy directory.

```yaml
browser_policies_chromium_targets:
  - name: brave
    enabled: true
    policy_dir: /etc/brave/policies/managed
    policy_filename: "10-dotfiles-managed.json"
    policies:
      BraveRewardsDisabled: true
  - name: chromium
    enabled: true
    policy_dir: /etc/chromium/policies/managed
    policy_filename: "10-dotfiles-managed.json"
    policies: {}
```

The same target pattern works for `google-chrome`, `microsoft-edge`,
`vivaldi`, and other Chromium-based browsers with a Linux managed policy
directory.

The shared defaults disable password storage and guest browsing, block
notifications and prompt for download locations. Only Brave receives the
Brave-specific keys.

The policy pages in Chromium 159 and Brave 1.100 (Chromium 158) marked
`AutofillAddressEnabled`, `AutofillCreditCardEnabled` and
`PrivacySandboxPromptEnabled` as deprecated. The remaining defaults showed
`OK`. Review the [AutofillSettings migration](https://chromeenterprise.google/intl/en_us/resources/release-notes/?ver=155)
before retiring either autofill control. Recheck the effective policies on
upgrades. A recognized key alone does not establish its runtime effect.

Keep each value in the type that the Chromium policy schema declares. For
example, `SafeBrowsingProtectionLevel` is an integer: Chromium reports a quoted
`"1"` as a type error and leaves the protection level unenforced. Deprecated
policies that the installed browser no longer reads, such as
`SafeBrowsingExtendedReportingEnabled` (no effect since Chromium 145), are not
part of the baseline.

## Firefox-Based Browsers

Add targets to `browser_policies_firefox_targets`. Each item owns the complete
policy file at `policy_path`.

```yaml
browser_policies_firefox_targets:
  - name: firefox
    enabled: true
    policy_path: /etc/firefox/policies/policies.json
  - name: librewolf
    enabled: true
    policy_path: /etc/librewolf/policies/policies.json
    policies: {}
```

The same target pattern works for other Firefox-based browsers when they
support the Firefox enterprise policy file format.

The Firefox baseline disables telemetry, studies, feedback commands, and
remote experimental improvements. Browser updates remain owned by the system
package manager. Firefox 162 still accepts `DisablePocket` and
`FirefoxHome.Snippets` in its schema but has no handler for either, so the
baseline omits them.

## Thunderbird

Thunderbird policy support uses the official `policies.json` surface and owns
the complete file at `policy_path`. The default target is
`/etc/thunderbird/policies/policies.json`.

```yaml
browser_policies_thunderbird_targets:
  - name: thunderbird
    enabled: true
    policy_path: /etc/thunderbird/policies/policies.json
```

The default Thunderbird policy keys are verified against the official
Thunderbird policy templates. They disable telemetry, DNS prefetching,
login-save prompts, password-manager access, and in-app donation, survey, and
message notifications where supported by the installed Thunderbird version.
Thunderbird 162 reads the in-app notification settings only as the nested
`InAppNotification` object; flat `InAppNotification_*` keys are not in its
policy schema and are ignored.

This role does not manage mail accounts, profile data, saved passwords, local
mail cache, extensions installed inside a runtime profile, address books,
calendars, cookies, or sessions.

## VS Code

VS Code policy is stored as `/etc/vscode/policy.json`. Policy keys use the
enterprise policy names, for example `UpdateMode`, `TelemetryLevel`, and
`EnableFeedback`.

```yaml
browser_policies_vscode_targets:
  - name: vscode
    enabled: true
    policy_path: /etc/vscode/policy.json
    policies:
      UpdateMode: manual
```

`AllowedExtensions` is rendered from a normal mapping because VS Code expects
that policy value as a JSON string inside the outer `policy.json` document.

```yaml
browser_policies_vscode_allowed_extensions:
  "*": false
  vscodevim.vim: stable
  golang.go: true
  rust-lang.rust-analyzer:
    - "5.0.0@linux-x64"
```

Use an empty mapping to avoid restricting extensions:

```yaml
browser_policies_vscode_allowed_extensions: {}
```

## Extension Policy

The role defaults to `browser_policies_extension_lockdown_enabled: true`.
The supplied inventory sets it to `false`, which the container tests verify.
The family allowlists start empty. Before removing the override, allow the
extensions you need in Chromium, Brave, Firefox and Thunderbird. Otherwise
the next policy apply blocks every extension in those applications.
VS Code has its own `browser_policies_vscode_allowed_extensions` setting.

With lockdown enabled, the role merges this wildcard block into each family:

```yaml
"*":
  installation_mode: blocked
  blocked_install_message: "Extensions are managed by dotfiles."
```

Chromium example with uBlock Origin allowed but not force-installed:

```yaml
browser_policies_chromium_extension_settings:
  "*":
    installation_mode: blocked
    blocked_install_message: "Extensions are managed by dotfiles."
  cjpalhdlnbpafiamejdnhcphjbkeiagm:
    installation_mode: normal_installed
    update_url: "https://clients2.google.com/service/update2/crx"
```

Firefox example with uBlock Origin force-installed:

```yaml
browser_policies_firefox_extension_settings:
  "*":
    installation_mode: blocked
    blocked_install_message: "Extensions are managed by dotfiles."
  uBlock0@raymondhill.net:
    installation_mode: force_installed
    install_url: "https://addons.mozilla.org/firefox/downloads/latest/ublock-origin/latest.xpi"
```

Thunderbird uses the same extension policy merge model:

```yaml
browser_policies_thunderbird_extension_settings:
  "*":
    installation_mode: blocked
    blocked_install_message: "Extensions are managed by dotfiles."
```

## Validation

After applying, verify policies in the relevant applications:

- Brave shows policies at `brave://policy` and management status at `brave://management`.
- Chromium shows policies at `chrome://policy`.
- Firefox-compatible browsers: `about:policies`
- Thunderbird: Troubleshooting Information, then Enterprise Policies
- VS Code: Settings UI managed-value lock icons
- VS Code logs: Command Palette, `Show Window Log`

For repository validation, run:

```bash
go-task lint
go-task browser-policies:check
go-task verify
go-task diff-check
```

The role validates common variables, target shapes, target names, absolute
policy paths, and generated policy file specs before writing system files.

## Rollback

Brave installations from v2.0.0 may still have
`/etc/brave/policies/managed/10-tenhishadow-managed.json`. Run
`go-task browser-policies:report` to see additional files in the default
managed directories. Check their ownership and effective settings in the
browser. If the old file belongs to this deployment, move it to a private
backup outside the managed directory before restarting Brave. The role leaves
unlisted files alone, including during removal.

Set `browser_policies_state: absent` for managed policy removal, inspect the
Ansible backups of replaced files, or revert the role and inventory changes in
git and reapply. `absent` removes the file at a managed path without a backup,
even if this role did not write it:

```bash
go-task browser-policies
```

Apply `state: absent` while a target is still declared and enabled; only then
disable or remove the target from inventory. Disabling a target skips it and
does not discover or delete a previously managed file. The same holds for the
family switches, `browser_policies_enabled`, and a target whose directory or
file name changes. Chromium-based browsers load every file in the policy
directory, so one left under the old name stays active. Remove one family before
such a change:

```bash
go-task browser-policies -- --tags browser_policies_chromium -e browser_policies_state=absent
```

Removing policy files does not remove data already stored in browser,
Thunderbird, or VS Code profiles.

## Risks

- Extension lockdown can block or remove extensions that are not declared in
  code.
- Password-manager policy changes do not necessarily delete passwords already
  saved in existing browser or Thunderbird profiles.
- Existing policy files at role-owned paths are backed up and then replaced by
  rendered output.
