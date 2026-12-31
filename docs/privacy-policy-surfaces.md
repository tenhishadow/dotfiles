# Privacy Policy Surfaces

This repository manages a personal Arch Linux workstation baseline. Privacy
settings here are personal defaults, not a generic security benchmark.

## Managed Surfaces

| Tool or area | Surface | Managed path |
| ------------ | ------- | ------------ |
| Gemini CLI | Copy-once user settings and environment variables | `~/.gemini/settings.json`, `.bashrc`, `environment.d` |
| Claude Code | Environment variables | `.bashrc`, `environment.d` |
| Developer CLIs: GitHub CLI, Gitea CLI, Trivy, Syft, sops, Packer, krew, ansible-lint, TFLint, tombi, Arduino CLI | Environment variables | `.bashrc`, `environment.d` |
| AI agents | Shared instructions and validation workflow | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.agents/skills/`, `.claude/skills/` discovery links |
| Codex | Portable profiles, hook, launchers, lockfiles, and a bootstrap example | `~/.codex/*.config.toml`, `~/.codex/hooks.json`, `~/.codex/hooks/`, `~/.agents/skills/ponytail/`, `dotfiles/.codex/config.example.toml` |
| Chromium/Brave | Enterprise policy | `/etc/chromium/policies/managed/10-dotfiles-managed.json`, `/etc/brave/policies/managed/10-dotfiles-managed.json` |
| Firefox | Enterprise policy | `/etc/firefox/policies/policies.json` |
| Thunderbird | Enterprise policy | `/etc/thunderbird/policies/policies.json` |
| VS Code | Enterprise policy | `/etc/vscode/policy.json` |
| K9s | User dotfile | `~/.config/k9s/config.yaml` |
| Git Delta | Git config | `~/.gitconfig` |
| Terraform CLI | User CLI config | `~/.terraformrc` |
| npm | Copy-once user settings | `~/.npmrc` |
| Yarn | Copy-once Classic settings and a modern Yarn environment variable | `~/.yarnrc`, `.bashrc`, `environment.d` |
| pip | Copy-once user settings | `~/.config/pip/pip.conf` |
| HTTPie | User dotfile | `~/.config/httpie/config.json` |
| kitty | User dotfile | `~/.config/kitty/kitty.conf` |
| VLC | Copy-once first-run baseline | `~/.config/vlc/vlcrc` |
| Neovim language servers | User dotfile | `~/.config/nvim/lua/config/lsp.lua` |
| Go toolchain | One-time command, not managed | `go telemetry off` |

The managed values prefer opt-outs for telemetry, usage statistics, prompts,
surveys, feedback, in-app messages, update notifiers, and prompt logging where
the tool exposes a documented setting. `docs/privacy-package-review.md` lists
every package of the system manifest with its default network behavior,
control, evidence and residual risk.

A present key does not prove that requests stop. The Check column of the
package review shows whether a row rests on source, documentation, an isolated
run or a repository test.

## AI Client Notes

Gemini CLI has an official user settings file at `~/.gemini/settings.json`.
The managed baseline disables automatic updates, update notifications, usage
statistics, telemetry, detailed telemetry traces, prompt logging, and external
collector use. Gemini CLI saves settings by renaming a new file over this path,
which would replace a symlink, so `go-task` seeds the file only when it is
missing and turns a link to the repository payload into a regular `0600` copy;
later edits belong to Gemini CLI. The shell environment also sets documented Gemini telemetry
variables to disabled values.

In Gemini CLI `0.73.0`, `privacy.usageStatisticsEnabled=false` is the only
setting that stops usage logging to Google and the creation of
`~/.gemini/installation_id`; when enabled after a Google login, those events
carry the account email. The `telemetry.*` keys and
`GEMINI_TELEMETRY_ENABLED`, `GEMINI_TELEMETRY_TRACES_ENABLED`,
`GEMINI_TELEMETRY_LOG_PROMPTS` and `GEMINI_TELEMETRY_USE_COLLECTOR` control
OpenTelemetry export. These variables cannot replace the usage statistics
setting in the file. A trusted project's `.gemini/settings.json` can override the
user file, for example to turn usage statistics back on. With Login with
Google, the Code Assist calls for experiments, quota, onboarding and edit
metrics have no supported opt-out, and extension update checks have no setting.
Re-check these settings when upgrading Gemini CLI.

Claude Code reads its documented opt-out variables from the environment.
`.bashrc` and `environment.d` set `DISABLE_TELEMETRY`, `DO_NOT_TRACK`,
`DISABLE_ERROR_REPORTING`, `DISABLE_FEEDBACK_COMMAND`,
`CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`,
`CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL` and
`DISABLE_AUTOUPDATER`. The packaged `/usr/bin/claude` wrapper also exports
`DISABLE_UPDATES=1` and `DISABLE_INSTALLATION_CHECKS=1`, so `claude update` is
blocked and updates arrive only with the package. `DISABLE_AUTOUPDATER` matters
for launches that bypass the wrapper, such as the binary bundled with the
editor extension. Claude Code treats any non-empty value of
`DISABLE_TELEMETRY` and `DISABLE_ERROR_REPORTING` as an opt-out, including `0`,
so `.bashrc` supplies defaults only for unset variables. Clearing
`DISABLE_TELEMETRY` alone leaves `DO_NOT_TRACK` in effect. The one-session
command below unsets both.

Turning telemetry off also turns off feature-flag fetching. The environment
variable reference lists the features that need it, among them cross-machine
session messaging, channels, MCP events and skills from MCP servers. Two
exceptions apply when only `DISABLE_TELEMETRY` or `DO_NOT_TRACK` turned the
fetch off: claude.ai skill and plugin sync still works from v2.1.341, and
Remote Control stays available from v2.1.283 unless the organization requires
trusted devices. Remote Control never connects by itself; start it with
`/remote-control`. A session that needs the feature flags can start as
`env -u DO_NOT_TRACK -u DISABLE_TELEMETRY claude`.
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` is deliberately not set: it also
turns off Remote Control and artifacts, while the variables above already
cover telemetry, error reporting, feedback, surveys and updates. Release notes,
pull request status and fast-mode availability checks therefore remain. The
Claude Code extension sets `DISABLE_TELEMETRY=1` for its sessions because
editor telemetry is off in Code OSS; the other variables reach those sessions
only through the editor's environment, which Code OSS reads from a login shell
when started from the desktop. Claude Code writes to `~/.claude/settings.json`,
which stays an unmanaged regular file. Re-check the variables on upgrades.

A plain `bash -c` inherits its parent's environment. On Linux, after
`systemctl --user daemon-reload` or a new login, the systemd user manager
passes `environment.d` values to programs it starts. Do not assume that
cron, sudo, system services or remote SSH commands receive them. macOS
does not load `environment.d`. There the defaults reach shells that read
`.bashrc` and processes that inherit those shell exports.

The Antigravity app keeps Enable Telemetry in the Settings panel under
Account. The Antigravity CLI shows the same choice as Enable Telemetry in
`/config` and saves it with the account, not in `settings.json`, so this
repository cannot manage it; switch it off in the app or the CLI. The CLI's
Show Feedback Survey setting (`showFeedbackSurvey`, on by default) lives in
`~/.gemini/antigravity-cli/settings.json`. It is not managed because the CLI is
not installed by this repository; set it to `false` there if you install the
CLI. The Antigravity app is a standalone Electron application, not a VS Code
fork, and reads no policy file. Its automatic update check
(`autoCheckForUpdates`, on by default) is an owner choice in the app, and its
language server bundles a usage uploader whose account switch cannot be
verified locally.

This repository does not manage Gemini API keys, OAuth state, Google Cloud
credentials, local conversation history, MCP server credentials, extension
state, or project `.gemini` directories. Those files are account, project, or
runtime state and must stay out of git.

The portable Codex example defaults to workspace-only writes without sandbox
network access and keeps apps disabled. Context7 and the official OpenAI
documentation MCP server are the only MCP servers enabled in that example.
Both use `default_tools_approval_mode = "approve"`. Queries can go to these
external services without a separate prompt.
Keep `~/.codex/config.toml` an owner-only, host-local regular file because Codex
stores project and hook trust state there. Optional service endpoints and
credentials belong in local configuration. Dedicated managed profiles narrow the model,
tool-output budget, filesystem access, and MCP surface for exploration,
validation, deep review, live Grafana reads, browser UI work, and GitHub writes.
The `github-write` profile enables sandbox network access and the GitHub app.
It requires approval for writes and disables destructive and open-world app
capabilities.
Profiles overlay the local base config; settings and additional MCP servers not
named in a profile remain inherited. A user-config `[plugins]` table contains
per-plugin overrides, so an empty table does not disable plugin-provided MCP
servers. Enforced plugin server allowlists belong to managed requirements,
which this user-level payload does not install.
The Grafana server configuration is read-only, excludes proxied tools, and caps
Loki output; its URL and token-file path come from local environment variables.
Context7 and Playwright launch through local wrappers backed by checked-in npm
lockfiles. `go-task codex:mcp:install` installs those exact graphs with lifecycle
scripts disabled; no `npx -y` download occurs during a Codex session.
The stable Codex CLI version and registry integrity are recorded by an npm lock;
`go-task codex:install` installs that graph with `npm ci` into a dedicated local
runtime. The launcher prefers it, falls back to an existing system Codex, and
sets an owner-only umask before Codex creates local history or SQLite state.

The managed Codex launcher passes privacy defaults to every run on the
command line: `check_for_update_on_startup=false`, `analytics.enabled=false`,
`feedback.enabled=false`, `none` for the OpenTelemetry log, trace and metrics
exporters, `otel.log_user_prompt=false` and `otel.tool_result.max_bytes=0`.
They also apply to an existing local `~/.codex/config.toml`, take effect on
the next launch through the launcher, and come before the caller's arguments,
so an explicit `-c` from the caller placed before the subcommand still wins.
Codex `0.177.4` keeps the defaults when the caller's `-c` follows a
subcommand such as `exec`, `resume` or `app-server`; Codex `0.150.1` drops
all of them in that case, so install the locked runtime with
`go-task codex:install`. The fallback system binaries are not pinned. In
`0.177.4`, `-c` is deprecated, accepts a fixed key vocabulary that contains
all eight launcher keys, and rejects unknown top-level keys.
`otel.tool_result.max_bytes=0` leaves an empty preview of tool output in log
records, but tool arguments are not masked if a caller enables a log exporter.

Running the binary directly, through `npx`, from cron or a systemd unit, or as
the copy bundled with the OpenAI editor extension bypasses the launcher; the
extension starts its copy with analytics enabled by default. Only
`~/.codex/config.toml` covers those runs, so keep `[analytics] enabled = false`
and the other bootstrap values there. Every authenticated request carries the
`x-codex-installation-id` header, and no setting removes it. The startup sync
of the curated plugin marketplace stops only with `features.plugins=false`,
which also turns plugins off, so it stays an owner choice. None of this changes
account-side settings.

The managed Codex hook blocks unmistakably broad recursive removals and
destructive Git worktree operations at the top command level. It deliberately
does not inspect quoted text for credential-shaped values or pretend to be a
complete shell security boundary. The hook does not read or inject a workspace
brief. Codex requires explicit trust for new or changed user hooks. This shell
hook applies to local orchestration; cloud orchestration does not run local
command hooks, even when tools execute locally. Hook errors or timeouts do not
guarantee that a command is blocked. Ponytail is locally adapted under its MIT
license; its upstream version and commit are
recorded in `dotfiles/.agents/skills/ponytail/SKILL.md`. The managed cross-agent
copy defaults to lite, and Codex may invoke it only explicitly.

Every key in the portable example and profiles exists in the configuration
schema of Codex `0.177.4` and of `0.150.1`. The bundled model catalog, reasoning
levels and the hook `PreToolUse` input and denial output were last checked
against Codex `0.159.2`. The lock may pin a newer release than either check;
the weekly dependency PR asks for a new check when it moves Codex.
Account-specific model and connector access still depends on the signed-in
account. MCP allowlists must match the configured servers' advertised tools.
DeepWiki uses `ask_wiki_question` and remains disabled by default. Tool
discovery does not verify authenticated backend access.

K9s is intentionally read-only by default through `readOnly: true`. This is an
operational guard, not just a privacy setting, and it does not manage
kubeconfig, cluster context history, namespace history, cluster names, or
tokens. `skipLatestRevCheck: true` turns off its release check.

Git Delta is configured as the Git pager and interactive diff filter. Without
`delta`, Git falls back to `$PAGER` and unfiltered interactive diffs;
`go-task doctor` reports its availability.

The role [seeds npm, Yarn Classic and pip settings once](adoption.md#package-manager-settings).
Their tools can save registry credentials and index URLs locally. Existing
files keep their contents. Check `go-task dotfiles:plan` for differences.
The npm baseline disables update notices, funding messages and automatic
audit submissions. Run `npm audit` explicitly when needed. The pip baseline
sets `disable-pip-version-check = true`.

Git is an exception. The shared `~/.gitconfig` stays linked, so
`git config --global` can write into the checkout. For personal values use
`git config --file "$HOME/projects/.gitconfig"` with the key and value.
The shared file includes this local file.

Yarn Classic is managed through `~/.yarnrc`. `YARN_ENABLE_TELEMETRY=false`
applies only to Yarn versions that honor the modern telemetry environment
variable, not to the packaged Yarn Classic `1.22.22`; this repository does not
manage Yarn Berry `.yarnrc.yml` files.

The Terraform CLI config sets `disable_checkpoint` and
`disable_checkpoint_signature` to `true`. This disables upgrade and security
bulletin checks and the anonymous identifier used to deduplicate notices.
Review provider and Terraform updates explicitly.

See the [Chromium and Brave policy notes](../roles/browser_policies/README.md#chromium-based-browsers)
for the browser versions checked and the settings marked deprecated.

Thunderbird and Firefox policy keys are checked against the policy schema
shipped in each application's `omni.ja` (`modules/policies/policies-schema.json`)
for Thunderbird 162.0 and Firefox 162.0.1. Thunderbird reads in-app donation,
survey and message notifications only as the nested `InAppNotification` object;
flat `InAppNotification_*` keys are absent from its schema and are ignored.
Firefox additionally turns off search suggestions, network prediction, online
and sponsored Firefox Suggest results, Home stories and weather, and feature and
Firefox Labs recommendations, locking each group. `AIControls` blocks the AI
features by default and locks the choice: the sidebar chatbot, link preview key
points, smart tab groups, smart windows, speech recognition and custom widgets.
Translations and PDF alt text stay available and unlocked, because both run on
the device; blocking them would remove offline features without reducing
telemetry. Their models download from Remote Settings and
`model-hub.mozilla.org` on first use. Firefox ignores the older `GenerativeAI`
policy when `AIControls` is set, so only `AIControls` is managed. The schema
still accepts `DisablePocket` and `FirefoxHome.Snippets`, but Firefox 162 has no
handler for them, so they are not managed. A local test reads the policy code
in each installed `omni.ja` and fails when a managed key has no handler.
Re-check both schemas when changing policy keys or after a major application
upgrade.

With these policies Firefox still contacts Remote Settings (blocklists and
certificate revocation), Safe Browsing, add-on and plugin (GMP) update
services, the push service, the one-time region lookup and the connectivity
check. Thunderbird still contacts its add-on and plugin update, autoconfig,
start page and region services. Turning off the connectivity service or `CaptivePortal` breaks
captive-portal sign-in, so both stay owner choices, as do Firefox
`IPProtectionAvailable` and Thunderbird `DisableCommunity`.

The VS Code policy also turns off the Copilot OpenTelemetry export, its prompt
and response content capture, and cloud storage of chat sessions
(`CopilotOtelEnabled`, `CopilotOtelCaptureContent`, `CopilotSessionSync`), as
read from the installed Code OSS 1.138.0 workbench. Code OSS reads
`/etc/vscode/policy.json` on Linux without a flag. Its build has no telemetry
endpoint, so the telemetry and feedback policies are defense in depth. No
registered policy stops the Open VSX extension query at start, the Electron
request to `redirector.gvt1.com` or webview assets from `vscode-cdn.net`.
`ExtensionsAutoUpdate` would also stop extension security fixes, so it stays an
owner choice. Extensions keep their own channels: the OpenAI extension follows
`[analytics] enabled` in `~/.codex/config.toml`, and no switch was found for
its error reports.

## Developer CLI Notes

These controls were checked against the installed versions on 2026-12-20.

- GitHub CLI 2.108.0 sends telemetry by default. `GH_TELEMETRY=false` turns it
  off and takes precedence over `DO_NOT_TRACK`; `GH_NO_UPDATE_NOTIFIER` and
  `GH_NO_EXTENSION_UPDATE_NOTIFIER` stop the daily release checks
  (`gh help environment`).
- Gitea CLI (`gt`) 2.3.0 checks for a new release unless
  `GITEA_CLI_NO_UPDATE_NOTIFIER` is set (`gt help environment`); `gt upgrade`
  downloads only when run. The check could not be reproduced in a sandbox, so
  this rests on the shipped documentation.
- TFLint 0.65.0 asks GitHub for the latest release during `tflint --version`;
  `TFLINT_DISABLE_VERSION_CHECK=1` turns that off. The value is parsed as a Go
  boolean, so forms such as `yes` leave the check on.
- Arduino CLI 1.5.1, a dependency of `arduino-language-server`, checks
  `downloads.arduino.cc` for a new release at most once a day in interactive
  terminals. `ARDUINO_UPDATER_ENABLE_NOTIFICATION=false` keeps the check off;
  the value is parsed as a Go boolean. Its installation identifier stays in
  `~/.arduino15/inventory.yaml`; this version's source never sends it.
- Trivy 0.77.0 sends anonymous usage data to Aqua unless
  `--disable-telemetry` is set and checks for new releases unless
  `--skip-version-check` is set. The corresponding environment variables are
  `TRIVY_DISABLE_TELEMETRY` and `TRIVY_SKIP_VERSION_CHECK`.
- Syft 1.57.2 checks for application updates by default;
  `SYFT_CHECK_FOR_APP_UPDATE=false` turns that off.
- sops 3.13.3 checks for the latest release during `--version`;
  `SOPS_DISABLE_VERSION_CHECK` turns that off.
- Packer reads `CHECKPOINT_DISABLE` and then skips HashiCorp upgrade and
  security bulletin checks. Terraform has the same check off in
  `~/.terraformrc`; the variable covers it as well.
- krew reads `KREW_NO_UPGRADE_CHECK` and then skips its upgrade check.
- ansible-lint 26.11.1 refreshes its JSON schemas from SchemaStore once a day;
  `ANSIBLE_LINT_SKIP_SCHEMA_UPDATE=1` keeps the bundled schemas. Its release
  check runs after lint runs and for `--version`, but only in copies installed
  by pip; the pacman package and the uv environment skip it.
- tombi 1.12.1 fetches the SchemaStore catalog; `TOMBI_OFFLINE=true` limits it
  to the local schema cache. To refresh the cache, run that one command with
  `TOMBI_OFFLINE=false`; an empty value is an error in tombi 1.12.
- HTTPie 3.2.4 fetches `packages.httpie.io/latest.json` in the background unless
  `disable_update_warnings` is set in its config file. An explicit
  `http cli check-updates` still fetches it, with TLS verification off.
- kitty 0.51.1 runs its update check only in its own binary builds;
  `update_check_interval 0` keeps it off in any build.
- Neovim disables the lazy.nvim update checker and automatic TypeScript
  `@types` installs. Both the direct [YAML server](https://github.com/redhat-developer/yaml-language-server)
  and the one [Helm LS](https://github.com/mrjosh/helm-ls) starts receive
  `schemaStore.enable = false`. Kubernetes CRD discovery stays enabled.
  Validation can still fetch remote schemas for matching files. The
  [JSON server](https://github.com/microsoft/vscode/blob/main/extensions/json-language-features/server/README.md)
  uses `handledSchemaProtocols` to choose which URLs it handles itself. Other
  requests go to the client. We keep the protocol defaults for validation.
  lazy.nvim installs missing plugins at startup. The daily restore job
  fetches plugins that differ from their pins.
- Go 1.27.5 records telemetry locally by default (mode `local`). Run
  `go telemetry off` once per machine; Go stores the mode in its user config
  directory, which is runtime state and is not managed here. A new config
  directory starts in `local` again, `GOTELEMETRY` only reports the mode, and
  the `off` mode also stops the gopls opt-in prompt. `GOPROXY`, `GOSUMDB` and
  `GOTOOLCHAIN=auto` contact Google-run services during builds.
- `DO_NOT_TRACK=1` is set as the cross-tool convention for tools that honor it,
  such as the Hugging Face Hub client.
- No default vendor callback was found for Vault, Terragrunt (its telemetry
  exporters are opt-in `TG_TELEMETRY_*` settings) or lua-language-server
  3.19.4, which removed telemetry in 3.6.5.
- Requests that belong to the requested work stay: kubeconform schema
  downloads, osv-scanner queries to OSV and deps.dev, Trivy database downloads,
  WKD lookups when gpg encrypts to a new address (`auto-key-locate local` would
  stop them and that use), reverse DNS in iftop, tcpdump and lsof unless `-n`
  is given, and an explicit `rclone selfupdate`.

No managed Cursor, Windsurf, Antigravity, or other AI-client config was added because those
clients are not currently represented in the package manifest or existing
dotfile mappings. Add only documented, non-secret config surfaces if those
tools are introduced later.

## Desktop Application Notes

These applications were checked from their installed Arch packages on
2026-12-20. Where the package already builds the callback out, or the choice is
an account setting, this repository manages nothing and the owner acts in the
application when needed.

- Element Desktop 1.12.25: the packaged configuration enables PostHog
  analytics only after consent, and it also configures bug reports, the
  integration manager and the identity server; it has no Sentry and no update
  check. Keep Settings > Security & Privacy > Analytics > Send analytics off;
  the choice is stored with the account. The analytics capture gate was not
  traced to the end.
- Telegram Desktop 7.5.3: the Arch build keeps the update check and crash
  reports and ships no `externalupdater.d` marker. Turn off Settings >
  Advanced > Update automatically when updates should come only from pacman.
  Frequently used contact suggestions are an account setting under Privacy and
  Security. Turning them off also deletes the rankings Telegram has already
  collected, so only the owner decides.
- Gemini CLI 0.73.0: the managed settings cover local telemetry and usage
  statistics. For an individual Google account, the data-use choice in
  `/privacy` is a separate account-side setting; the free tier starts opted in.
- OBS Studio 33.0.3: each start fetches the What's New feed from
  `obsproject.com` with the `X-OBS2-GUID` install identifier when the browser
  plugin loads. The identifier is `InstallGUID` in `global.ini` and comes back
  when removed or emptied. Service and ingest lists also update, with no runtime
  switch, and `--disable-updater` affects only Windows and macOS. Only a
  rebuild with `-DENABLE_WHATSNEW=OFF` removes the feed; this repository builds
  no packages.
- VLC 3.0.24: a new profile's first-run dialog preselects metadata network
  access, and its only button saves that choice. The copy-once `vlcrc`
  baseline answers the dialog with network access off (`qt-privacy-ask=0`,
  `metadata-network-access=0`). It does not change an existing profile, and
  VLC may rewrite the file. Linux builds have no update check.
- Wireshark 5.0.1: `tshark` resolves no external names by default. The update
  check exists only in `wireshark-qt`, which the package manifest does not
  install, and asks a local PackageKit daemon.
- Remmina 1.4.44: news is built out; statistics and tips are built in and stay
  off unless enabled in its preferences. Plugin downloads and bug reports are
  user actions.
- Nextcloud client 35.0.5: no updater or crash reporter; it talks to the
  configured server.
- KeePassXC 2.8.0: the update check is built out. Have I Been Pwned checks and
  favicon downloads, with `icons.duckduckgo.com` as fallback, are user actions
  without a switch.
- The Remmina, Nextcloud and KeePassXC build options are inferred from the
  installed binaries and upstream source, because the Arch build recipes could
  not be fetched.
- Mattermost 12.2.1 is the server package; its diagnostics and notices are
  server settings outside this repository.

## Deliberately Not Managed

- Kubeconfigs, cluster tokens, K9s cluster context history, and namespace
  history.
- Codex authentication, conversation history, memories, local databases, logs,
  hook trust state, MCP credentials, and Grafana endpoints and token files.
- Browser, Thunderbird, and VS Code runtime profiles.
- Mail accounts, local mail cache, address books, calendars, cookies, and
  sessions.
- Terraform Cloud tokens, provider credentials, private registry mirrors, and
  internal hostnames.
- npm, Yarn, and pip registry credentials or private indexes.
- Yarn Berry `.yarnrc.yml` files. The managed package is Yarn Classic, so this
  repository manages Classic `.yarnrc` and the documented modern telemetry
  environment variable only.
- Generated XDG desktop state such as `~/.config/user-dirs.dirs`, which is
  owned by `xdg-user-dirs-update` as a local regular file.
- TFLint, SQLFluff, and ShellCheck global rule configs. Project-level config is
  less surprising for linters that can change build or review outcomes.
- Account-side privacy choices: Gemini `/privacy`, Element analytics consent,
  Telegram contact suggestions and Antigravity telemetry.
- Application profiles that already exist, such as a VLC `vlcrc` created
  before the baseline.

## Verification

- Dotfiles dry run: `go-task dotfiles:check`
- Policy dry run: `go-task browser-policies:check`
- Contract tests: `go-task test:python` covers the package review, the
  environment opt-outs, file defaults and Chromium policy types. Firefox and
  Thunderbird schema and handler probes run only where the expected application
  archives are present. A skip leaves that application unverified.
- Local reports: `go-task doctor`, `go-task dotfiles:plan`,
  `go-task system:report`, `go-task browser-policies:report`
- Browser policies: `brave://policy`, `chrome://policy`, `about:policies`, Thunderbird
  Troubleshooting Information, and VS Code managed-setting indicators

Official references used for these surfaces include:

- Claude Code environment variables:
  <https://code.claude.com/docs/en/env-vars>
- Antigravity settings:
  <https://antigravity.google/docs/settings/>
- Firefox policy templates:
  <https://mozilla.github.io/policy-templates/>
- GitHub CLI environment:
  <https://cli.github.com/manual/gh_help_environment>
- Go telemetry:
  <https://go.dev/doc/telemetry>
- Arduino CLI configuration:
  <https://arduino.github.io/arduino-cli/latest/configuration/>
- HTTPie configuration:
  <https://httpie.io/docs/cli/config-file>
- kitty configuration:
  <https://sw.kovidgoyal.net/kitty/conf/>
- Gemini CLI configuration and telemetry:
  <https://geminicli.com/docs/reference/configuration/>
  and <https://geminicli.com/docs/cli/telemetry/>
- Thunderbird policy templates:
  <https://thunderbird.github.io/policy-templates/policies/esr140/>
- Terraform CLI configuration:
  <https://developer.hashicorp.com/terraform/cli/config/config-file>
- Git Delta configuration:
  <https://dandavison.github.io/delta/configuration.html>
- K9s configuration:
  <https://github.com/derailed/k9s/blob/master/README.md>
- bat configuration:
  <https://github.com/sharkdp/bat>
- btop configuration:
  <https://github.com/aristocratos/btop>
- ripgrep configuration:
  <https://github.com/BurntSushi/ripgrep/blob/master/GUIDE.md>
- direnv shell hook:
  <https://direnv.net/docs/hook.html>
- npm configuration:
  <https://docs.npmjs.com/cli/v12/using-npm/config/>
- Yarn Classic configuration:
  <https://classic.yarnpkg.com/lang/en/docs/yarnrc/>
- Yarn Berry telemetry:
  <https://yarnpkg.com/advanced/telemetry>
- pip configuration:
  <https://pip.pypa.io/en/stable/topics/configuration/>
- Codex configuration, profiles, hooks, and skills:
  <https://learn.chatgpt.com/docs/config-file/config-basic>,
  <https://learn.chatgpt.com/docs/config-file/config-advanced>,
  <https://learn.chatgpt.com/docs/hooks>, and
  <https://learn.chatgpt.com/docs/build-skills>
- Ponytail source and license:
  <https://github.com/DietrichGebert/ponytail>
