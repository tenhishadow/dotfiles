# Privacy Package Review

This review lists every entry of `system_packages` in
`roles/system/vars/archlinux-packages.yml` with its default network behavior,
the control this repository applies, the evidence behind the row and the
remaining risk. `docs/privacy-policy-surfaces.md` describes the managed
surfaces in detail.

The manifest has 208 entries. Two of them are templates that
`roles/system/vars/archlinux.yml` resolves: `system_cron_package` to `cronie`
and `system_nodejs_package` to `nodejs-lts-krypton`. A plain name match against
the package database therefore finds only 206. The Reviewed column holds the
Arch Linux repository version at the baseline review on 2026-12-20.
The `markdownlint-cli2` entry was added on 2026-12-31. These versions record
observations and do not pin packages. `.test/test_privacy_package_review.py`
fails when this list and the manifest diverge, so each new package needs a
reviewed row.

## Legend

Default network is the package's behavior without the controls listed here:

- `none`: no network use in normal operation.
- `on request`: network use only after an explicit action, such as a URL
  argument, a subcommand, a button or a configured remote.
- `background`: the program contacts a service on its own, for example for an
  update check, usage data, a news feed or a schema download.
- `functional`: network communication is the program's purpose, such as
  browsing, mail, chat, sync or a mirror refresh. The residual risk lists the
  requests beyond that purpose.

Control names what turns a request off: `managed:` for a user-level dotfile or
variable, `system layer:` for the privileged opt-in playbooks, `manual:` for an
owner action outside the repository, `none` when no supported switch exists and
`not needed` when nothing needs to be turned off.

Check lists the evidence:

- `pkg`: package metadata, file list and shipped units.
- `bin`: the installed binary, its linked libraries and strings.
- `src`: the source of the reviewed version, installed or at the upstream tag.
- `doc`: official documentation or built-in help.
- `run`: a short run in an isolated sandbox with synthetic data and a refusing
  proxy that logs host names only.
- `test`: a repository test guards the managed control.

A run shows what one short session requested. It does not prove that other
code paths stay quiet.

## Names and Providers

- `ca-certificates` is a meta package that pulls in `ca-certificates-mozilla`;
  `ca-certificates-utils` also provides `ca-certificates`.
- `nodejs-lts-krypton` provides `nodejs`.
- `vlc` is the meta package for the Qt interface; `vlc-cli` owns the `vlc` and
  `cvlc` commands.
- `obs-studio` provides and replaces `obs-studio-plugin-browser`.
- Commands with other names: `github-cli` installs `gh`, `gitea-cli` installs
  `gt`, `git-delta` installs `delta`, `code` installs Code OSS, `krew` installs
  `kubectl-krew`, `python-cfn-lint` installs `cfn-lint`, `ripgrep-all`
  installs `rga` and `tree-sitter-cli` installs `tree-sitter`.
- `yq` is the jq wrapper by Andrey Kislyuk, and `pint` is the Prometheus rule
  linter by Cloudflare.
- `mattermost` is the server, not the desktop client (`mattermost-desktop`).
  Its unit stays disabled, and its settings stay outside this repository.
- The manifest has no duplicate names.

## Packages

### Media

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `feh` | 3.13.1-1 | extra | on request | not needed | bin, doc | Fetches only URLs given as arguments (libcurl). |
| `obs-studio` | 33.0.3-1 | extra | background | none on Linux; manual: rebuild with `-DENABLE_WHATSNEW=OFF` | src, bin, run | Each start fetches What's New with a persistent `X-OBS2-GUID`; service and ingest lists also update. `--disable-updater` does not apply on Linux. |
| `vlc` | 3.0.24-7 | extra | on request | managed: copy-once `~/.config/vlc/vlcrc` (`qt-privacy-ask=0`, `metadata-network-access=0`) | src, bin, run, test | A new profile's first-run dialog preselects network metadata access; an existing profile keeps its value. Art finders (MusicBrainz, Google Images, Last.fm) run when it is on. |
| `vlc-cli` | 3.0.24-7 | extra | on request | not needed; `metadata-network-access` defaults to off | src, bin, run | Network streams and URLs only when opened. |
| `ffmpeg` | 2:9.1-4 | extra | on request | not needed | bin, doc | Network protocols only for URLs the caller supplies. |
| `xdg-desktop-portal` | 1.22.2-1 | extra | none | not needed | pkg | D-Bus activated; originates no requests. |
| `xdg-desktop-portal-kde` | 6.8.4-1 | extra | none | not needed | pkg | none found |
| `ffmpegthumbnailer` | 2.4.2-1 | extra | none | not needed | bin | none found |
| `v4l2loopback-dkms` | 0.15.4-2 | extra | none | not needed | pkg | none (kernel module) |
| `playerctl` | 2.4.1-5 | extra | none | not needed | bin | none found |

### Monitoring

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `monit` | 6.0.0-2 | extra | on request | not needed; keep `set mmonit` unset | bin, pkg | M/Monit reporting is compiled in; the root-only packaged `/etc/monitrc` was not read. The unit is not enabled. |
| `speedtest-cli` | 2.1.3-11 | extra | on request | not needed; prefer `--secure`, avoid `--share` | src, doc | Plain HTTP by default; `--share` uploads the result. |
| `tcpdump` | 4.99.7-2 | extra | on request | none; `-n` per run | doc | Reverse DNS lookups of captured addresses unless `-n`. |
| `iptraf-ng` | 1.2.2-1 | extra | none | not needed | bin, pkg | none found |
| `iftop` | 1.0pre4-6 | extra | on request | none managed; `-n` or `dns-resolution: no` in `~/.iftoprc` | doc | Reverse DNS lookups of observed peers by default. |
| `iperf3` | 3.22.1-1 | extra | on request | not needed | pkg | The server unit is not enabled. |
| `lm_sensors` | 1:3.6.2-1 | extra | none | not needed | bin | none |
| `smartmontools` | 7.5-2 | extra | on request | not needed | pkg, src | `update-smart-drivedb` downloads only when run. |
| `sysstat` | 12.8.0-1 | extra | none | not needed | pkg | none (local collection timers) |
| `dmidecode` | 3.7-1 | extra | none | not needed | bin | none |
| `htop` | 3.5.3-1 | extra | none | not needed | bin | none |
| `iotop` | 0.6-13 | extra | none | not needed | bin | none |
| `nmon` | 16s-1 | extra | none | not needed | bin | none |
| `lsof` | 4.99.7-1 | extra | on request | none; `-n` per run | bin, doc | Reverse DNS lookups for socket addresses unless `-n`. |
| `btop` | 1.4.8-1 | extra | none | not needed | bin | none |
| `duf` | 0.9.1-1 | extra | none | not needed | bin | none |
| `dust` | 1.2.8-1 | extra | none | not needed | bin | none |

### Network

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `ca-certificates` | 20240618-1 | core | none | not needed | pkg | Trust updates arrive with pacman. |
| `ca-certificates-mozilla` | 3.135-1 | core | none | not needed | pkg | none |
| `ca-certificates-utils` | 20240618-1 | core | none | not needed | pkg | none |
| `curl` | 8.24.0-1 | core | on request | not needed | pkg, doc | none beyond requested URLs |
| `doggo` | 1.5.0-1 | extra | on request | not needed | doc | Queries only the chosen resolver. |
| `httpie` | 3.2.4-2 | extra | background | managed: `disable_update_warnings` in `~/.config/httpie/config.json` | src, test | `http cli check-updates` still fetches, with TLS verification off; another `HTTPIE_CONFIG_DIR` bypasses the managed file. |
| `iodine` | 0.9.1-1 | extra | on request | not needed | pkg | Units are not enabled. |
| `ptunnel` | 0.72-7 | extra | on request | not needed | pkg | The unit is not enabled. |
| `sstp-client` | 1:1.0.22-1 | extra | on request | not needed | pkg | none |
| `strongswan` | 6.2.0-1 | extra | on request | not needed | pkg | CRL and OCSP checks during connections stay (security). |
| `thunderbird` | 162.0-1 | extra | functional | system layer: `/etc/thunderbird/policies/policies.json` | src, run, test | Update, add-on, autoconfig (`live.thunderbird.net`) and region requests remain. |
| `wget` | 1.25.0-6 | extra | on request | not needed | pkg, doc | none beyond requested URLs |
| `xh` | 0.26.3-2 | extra | on request | not needed | bin | No update check found. |
| `openssh` | 10.6p2-1 | core | on request | not needed | pkg, doc | The system layer enables `sshd`, an inbound listener. |
| `openbsd-netcat` | 1.239_1-1 | extra | on request | not needed | pkg | none |

### Communication

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `element-desktop` | 1.12.25-1 | extra | functional | manual: keep Analytics off (stored with the account) | src, bin | PostHog after consent, bug reports on request, integration manager and identity server are configured; capture gate not fully traced. |
| `telegram-desktop` | 7.5.3-1 | extra | functional | manual: Update automatically (owner choice) | src, bin | Update check and crash reports are built in (not observed at runtime). Turning off frequent contacts deletes the collected ratings; owner only. |
| `mattermost` | 12.2.1-1 | extra | none | not needed for the inactive service. Server settings stay outside this repository | pkg, src | Server package; the unit is not enabled. A started server defaults to diagnostics, Sentry, notices and marketplace on. |
| `firefox` | 162.0.1-2 | extra | functional | system layer: `/etc/firefox/policies/policies.json` | src, run, test | Remote Settings, Safe Browsing, add-on and GMP updates, push, region and connectivity checks remain; Translations and PDF alt text download models on first use. |

### System

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `bash-completion` | 2.19.0-1 | extra | none | not needed | pkg | Completions run other tools' helpers. |
| `bind` | 9.20.32-1 | extra | on request | not needed | pkg | `named` is not enabled; `dig` and `host` query the chosen resolver. |
| `coreutils` | 9.12-3 | core | none | not needed | bin | none |
| `cracklib` | 2.10.4-1 | core | none | not needed | pkg | none |
| `cryptsetup` | 2.8.9-1 | core | none | not needed | bin | none |
| `dosfstools` | 4.2-5 | core | none | not needed | pkg | none |
| `e2fsprogs` | 1.47.4-1 | core | none | not needed | pkg | none |
| `freerdp` | 2:3.33.1-2 | extra | on request | not needed | pkg | Connects only to the chosen target; package contents only. |
| `geoipupdate` | 8.0.0-1 | extra | on request | not needed; the timer stays disabled | pkg | An enabled timer sends weekly authenticated MaxMind requests. |
| `gnupg` | 2.4.9-4 | core | on request | none managed; `auto-key-locate local` is an owner choice | doc, src | Encrypting to an unknown address queries WKD; keyserver traffic only on key commands. |
| `gnutls` | 3.8.14-1 | core | none | not needed | pkg | none |
| `gzip` | 1.15-1 | core | none | not needed | bin | none |
| `unzip` | 6.0-23 | extra | none | not needed | pkg | none |
| `zip` | 3.0-14 | extra | none | not needed | pkg | none |
| `man-pages` | 6.20-1 | core | none | not needed | pkg | none |
| `mc` | 4.8.33-1 | extra | on request | not needed | bin | FTP and SFTP (libssh2) file systems only when a remote path opens. |
| `nmap` | 7.993-2 | extra | on request | not needed | bin, doc | Requested scans only; reverse DNS of responding hosts unless `-n`. |
| `mtr` | 0.96-1 | extra | on request | not needed | bin | Reverse DNS of hops unless `-n`. |
| `pigz` | 2.8-2 | extra | none | not needed | pkg | none |
| `pacman-contrib` | 1.13.1-1 | extra | on request | not needed; the timers stay disabled | pkg | An enabled `pacman-filesdb-refresh.timer` contacts mirrors weekly. |
| `reflector` | 2023-5 | extra | functional | system layer: `reflector.timer`, HTTPS mirrors sorted by age | pkg, doc | The timer fetches the mirror status from archlinux.org. |
| `remmina` | 1:1.4.44-2 | extra | on request | not needed; statistics and tips stay off unless enabled | src, bin, run | News is built out; statistics and tip code are built in. Plugin list, plugin download and bug reports are user-initiated. |
| `screen` | 5.0.3-2 | extra | none | not needed | bin | none |
| `scrot` | 2.0.0-1 | extra | none | not needed | bin | none |
| `tcl` | 8.6.16-1 | extra | on request | not needed | pkg | Scripts decide. |
| `tigervnc` | 1.16.2-6 | extra | on request | not needed | bin | Connects only to the chosen server. |
| `whois` | 5.6.6-1 | extra | on request | not needed | bin | none |
| `gawk` | 5.4.2-1 | core | on request | not needed | bin | Network only through `/inet` special files in scripts. |
| `cronie` | 1.7.2-2 | extra | none | not needed | pkg | The system layer enables it; it runs installed jobs. |
| `imagemagick` | 7.1.2.38-1 | extra | on request | not needed | pkg, bin | URL inputs are fetched only when given. |
| `hwinfo` | 26.0-1 | extra | none | not needed | bin | none |
| `nvme-cli` | 3.3-1 | extra | none | not needed | pkg | NVMe-oF autoconnect units act only when fabrics are configured. |
| `fping` | 5.6-1 | extra | on request | not needed | pkg | none |
| `mono` | 6.12.0.206-3 | extra | on request | not needed | bin | Programs run under Mono set their own behavior. |
| `irqbalance` | 1.9.5-3 | extra | none | not needed | pkg | none |
| `tuned` | 2.29.0-1 | extra | none | not needed | src | none found |
| `eza` | 0.23.5-2 | extra | none | not needed | bin | none |
| `linux-headers` | 7.3.9.arch1-1 | core | none | not needed | pkg | none |

### Utilities

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `keepassxc` | 2.8.0-6 | extra | on request | none (no switch) | src, bin | Update check built out (inferred from the binary). HIBP checks and favicon downloads (`icons.duckduckgo.com` fallback) are user-initiated. |
| `nextcloud-client` | 2:35.0.5-1 | extra | functional | not needed | src, bin | Talks to the configured server; no updater or crash reporter (inferred from the binary). |
| `rclone` | 1.76.1-1 | extra | on request | not needed | bin, doc | `selfupdate` and `version --check` are explicit; `selfupdate` would replace the pacman-owned binary. |
| `rsync` | 3.5.2-3 | extra | on request | not needed | pkg | The daemon unit is not enabled. |
| `less` | 1:710-1 | core | none | not needed | bin | none |

### Development

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `vim` | 9.2.1453-1 | extra | on request | not needed | src | Spell file download after confirmation; the managed `.vimrc` downloads vim-plug from GitHub when it is missing. |
| `neovim` | 0.13.0-1 | extra | on request | managed: lazy.nvim update checker off | src, test | lazy.nvim installs missing plugins; the inventory's daily restore job fetches the plugins that are not at their pins. |
| `python-pynvim` | 0.6.0-2 | extra | none | not needed | pkg, src | none found |
| `tree-sitter-cli` | 0.26.9-1 | extra | on request | not needed | bin | `playground` loads CDN assets on explicit use. |
| `code` | 1.138.0-2 | extra | background | system layer: `/etc/vscode/policy.json` | src, run, test | Open VSX query and an Electron request to `redirector.gvt1.com` at start; extensions keep their own telemetry. |
| `go-task` | 3.55.0-1 | extra | on request | not needed | bin, run | Remote Taskfiles only when a Taskfile includes them. |
| `gitea-cli` | 2.3.0-1 | extra | background | managed: `GITEA_CLI_NO_UPDATE_NOTIFIER=1` | doc, test | Update check not reproduced in the sandbox; `gt upgrade` downloads only when run. |
| `ast-grep` | 0.51.1-1 | extra | none | not needed | bin | none found |
| `bat` | 0.27.0-1 | extra | none | not needed | bin, run | none found |
| `cosign` | 3.1.3-1 | extra | on request | not needed | bin, run | Sigstore TUF metadata refresh during sign and verify. |
| `direnv` | 2.38.2-1 | extra | on request | not needed | bin | `fetchurl` downloads only from an allowed `.envrc`. |
| `docker` | 1:29.10.2-1 | extra | on request | not needed | pkg, bin | The system layer enables the daemon; registry access on pull; CLI OpenTelemetry export only with an explicit endpoint. |
| `docker-compose` | 5.8.1-1 | extra | on request | not needed | bin, run | No Docker Desktop metrics socket on Arch. |
| `docker-buildx` | 0.39.1-1 | extra | on request | not needed | bin | none beyond requested builds |
| `python-docker` | 7.1.0-4 | extra | on request | not needed | pkg, src | none found |
| `buildah` | 1:1.46.1-1 | extra | on request | not needed | run | none beyond registry access |
| `skopeo` | 1.25.2-1 | extra | on request | not needed | run | none beyond registry access |
| `sops` | 3.13.3-1 | extra | background | managed: `SOPS_DISABLE_VERSION_CHECK=true` | doc, run, test | none beyond requested key services |
| `age` | 1.4.0-1 | extra | none | not needed | bin, run | none known; Go `net/http` is linked |
| `make` | 4.4.1-3 | core | none | not needed | pkg | none |
| `cmake` | 4.5.2-1 | extra | on request | not needed | bin, run | Project-defined downloads (FetchContent, CDash). |
| `jq` | 1.8.2-1 | extra | none | not needed | bin | none |
| `yq` | 4.4.5-1 | extra | none | not needed | pkg | none |
| `shellcheck` | 0.12.0-6 | extra | none | not needed | bin | none |
| `kitty` | 0.51.1-1 | extra | none | managed: `update_check_interval 0` | src, test | Update checks exist only in kitty's own frozen builds. |
| `xclip` | 0.13-6 | extra | none | not needed | bin | none |
| `wl-clipboard` | 1:2.3.0-1 | extra | none | not needed | bin | none |
| `github-cli` | 2.108.0-1 | extra | background | managed: `GH_TELEMETRY=false`, `GH_NO_UPDATE_NOTIFIER`, `GH_NO_EXTENSION_UPDATE_NOTIFIER` | doc, run, test | Processes without the shell or session environment use the defaults. |
| `git` | 2.56.1-1 | extra | on request | not needed | pkg | Background fetch only after `git maintenance start`. |
| `git-delta` | 0.25.0-1 | extra | none | not needed | bin, run | none |
| `git-lfs` | 3.8.1-1 | extra | on request | not needed | pkg, bin | Contacts the LFS server of a repository that uses LFS and the storage hosts that server names. |
| `aws-cli` | 1.46.1-1 | extra | on request | none managed; `AWS_EC2_METADATA_DISABLED` breaks instance roles | src, run | Without credentials, lookup probes the link-local metadata address. |
| `just` | 1.59.0-1 | extra | none | not needed | bin, run | none |
| `pre-commit` | 4.7.0-1 | extra | on request | not needed | src | Hook environments download on first use. |
| `terraform` | 1.15.9-1 | extra | background | managed: `~/.terraformrc` checkpoint off, `CHECKPOINT_DISABLE` | doc, run, test | No upgrade or security bulletin notices (trade-off). |
| `packer` | 1.16.3-1 | extra | background | managed: `CHECKPOINT_DISABLE` | bin, run, test | No upgrade or security bulletin notices (trade-off). |
| `terragrunt` | 1.2.1-1 | extra | background | managed: `CHECKPOINT_DISABLE`, `~/.terraformrc` | bin, run, test | Another binary in `TG_TF_PATH` keeps its own checks; telemetry exporters are opt-in. |
| `ugrep` | 7.8.5-1 | extra | none | not needed | bin, run | none |
| `fzf` | 0.75.0-1 | extra | none | not needed | bin, run | none |
| `ttf-ibm-plex` | 6.4.0-2 | extra | none | not needed | pkg | none |
| `ttf-opensans` | 3.003-1 | extra | none | not needed | pkg | none |
| `terminus-font` | 4.49.1-8 | extra | none | not needed | pkg | none |
| `qrencode` | 4.1.1-4 | extra | none | not needed | bin | none |
| `vault` | 2.2.2-1 | extra | on request | not needed | bin, run | No default checkpoint found; the server unit is not enabled. |
| `dos2unix` | 7.5.7-1 | extra | none | not needed | bin | none |
| `prettier` | 3.8.1-1 | extra | none | not needed | src | Project plugins can add behavior. |
| `bash-language-server` | 5.6.0-1 | extra | none | not needed; `EXPLAINSHELL_ENDPOINT` stays unset | src | Setting the endpoint would send shell snippets to it. |
| `pyright` | 1.1.412-1 | extra | none | not needed | src | none found (registry URL search only) |
| `gopls` | 0.25.0-1 | extra | on request | manual: `go telemetry off` (shared with `go`) | src, run | Mode `local` keeps counters on disk and allows the opt-in prompt. |
| `go` | 2:1.27.5-1 | extra | on request | manual: `go telemetry off` once per user config directory | src, doc | Telemetry defaults to `local` (no upload); `GOPROXY`, `GOSUMDB` and `GOTOOLCHAIN=auto` contact Google-run services during builds. |
| `rust-analyzer` | 20261214-1 | extra | on request | not needed | bin, run | Uncached project dependencies trigger cargo fetches. |
| `typescript-language-server` | 6.0.0-1 | extra | none | managed: `disableAutomaticTypingAcquisition` in `lsp.lua` | src, test | none for the server |
| `vscode-css-languageserver` | 1.136.0-1 | extra | none | not needed | src | none found |
| `vscode-html-languageserver` | 1.136.0-1 | extra | none | not needed | src | none found |
| `vscode-json-languageserver` | 1.136.0-1 | extra | background | manual: leave `handledSchemaProtocols` at its default for validation | src, doc | Remote schema URLs may be fetched by the server or its client. |
| `yaml-language-server` | 1.24.0-1 | extra | background | managed: `yaml.schemaStore.enable=false` directly and via Helm LS, CRD store enabled | src, test | The CRD catalog and schema URLs are fetched when matching files open; no network telemetry. |
| `lua-language-server` | 3.19.4-1 | extra | none | not needed; telemetry was removed in 3.6.5 | src | none found |
| `arduino-language-server` | 0.7.7-1 | extra | on request | managed: `ARDUINO_UPDATER_ENABLE_NOTIFICATION=false` for `arduino-cli` | src, run, test | The `arduino-cli` dependency downloads indexes and cores on request; its interactive update check stays off. |
| `eslint-language-server` | 3.0.24-1 | extra | none | not needed | src | none found |
| `python-lsp-server` | 1.15.0-1 | extra | none | not needed | src | none found |
| `python-pip` | 26.3.1-1 | extra | background | managed: copy-once `disable-pip-version-check` in `pip.conf` | src, test | Installs contact indexes by design. |
| `python-pipx` | 1.21.8-1 | extra | on request | not needed | src, run | Installs contact indexes by design. |
| `cython` | 3.3.2-1 | extra | none | not needed | src | none found |
| `jdk-openjdk` | 27.0.1.1.u4-1 | extra | none | not needed | pkg, run | Applications set their own behavior. |
| `openjdk-doc` | 27.0.1.1.u4-1 | extra | none | not needed | pkg | none |
| `openjdk-src` | 27.0.1.1.u4-1 | extra | none | not needed | pkg | none |
| `yarn` | 1.22.22-2 | extra | background | managed: copy-once `disable-self-update-check` in `~/.yarnrc` | src, test | `YARN_ENABLE_TELEMETRY` has no effect on Yarn Classic. |
| `nodejs-lts-krypton` | 24.22.3-3 | extra | none | not needed | pkg, run | none found |
| `npm` | 12.2.3-1 | extra | background | managed: copy-once `~/.npmrc` `update-notifier`, `fund`, `audit` off | src, test | Install-time audit advisories are skipped (trade-off). |
| `starship` | 1.28.1-1 | extra | none | not needed | bin, run | none found |
| `ttf-nerd-fonts-symbols` | 3.5.1-1 | extra | none | not needed | pkg | none |
| `ttf-nerd-fonts-symbols-mono` | 3.5.1-1 | extra | none | not needed | pkg | none |
| `ruff` | 0.17.8-1 | extra | none | not needed | run | none found |
| `yamllint` | 1.38.0-1 | extra | none | not needed | src | none found |
| `tflint` | 0.65.0-1 | extra | background | managed: `TFLINT_DISABLE_VERSION_CHECK=1` | src, run, test | `tflint --init` plugin downloads stay on request. |
| `luacheck` | 1.2.0-4 | extra | none | not needed | src | none found |
| `autopep8` | 1:2.3.2-2 | extra | none | not needed | src | none found |
| `pint` | 0.90.0-1 | extra | on request | not needed | pkg, run | Queries Prometheus servers named in its config. |
| `biome` | 2.6.11-1 | extra | none | not needed | bin, run | none found |
| `sqlfluff` | 4.6.0-1 | extra | none | not needed | src, run | A user-installed dbt adds its own telemetry. |
| `python-black` | 26.12.0-1 | extra | none | not needed | src | none found |
| `ansible-lint` | 26.11.1-1 | extra | background | managed: `ANSIBLE_LINT_SKIP_SCHEMA_UPDATE=1` | src, test | The release check runs only for pip installs; Galaxy installs for project requirements stay. |
| `ansible` | 15.1.0-1 | extra | on request | not needed | run | Playbooks and Galaxy installs are user actions. |
| `bats` | 1.14.0-1 | extra | none | not needed | pkg, run | none |
| `bats-assert` | 2.2.4-1 | extra | none | not needed | pkg | none |
| `bats-support` | 0.3.0-6 | extra | none | not needed | pkg | none |
| `clang` | 23.1.7-3 | extra | none | not needed | bin | none found |
| `rust` | 1:1.100.1-2 | extra | on request | none; `--offline` per run | bin, run | Cargo registry fetches during builds. |
| `ripgrep` | 16.0.0-1 | extra | none | not needed | bin, run | none |
| `ripgrep-all` | 0.10.10-3 | extra | none | not needed | bin | none found |
| `fd` | 10.5.2-1 | extra | none | not needed | bin, run | none |
| `wireshark-cli` | 5.0.1-1 | extra | on request | not needed | src, run | External name resolution is off by default; the update check exists only in `wireshark-qt`, which is not in this manifest. |
| `gitleaks` | 8.30.1-1 | extra | none | not needed | run | none found |
| `trivy` | 0.77.0-1 | extra | background | managed: `TRIVY_DISABLE_TELEMETRY`, `TRIVY_SKIP_VERSION_CHECK` | run, test | Database and check bundle downloads per scan stay. |
| `osv-scanner` | 2.7.1-1 | extra | on request | none; `--offline` per run | run | Online scans send the dependency inventory to OSV and deps.dev. |
| `syft` | 1.57.2-1 | extra | background | managed: `SYFT_CHECK_FOR_APP_UPDATE=false` | run, test | Registry access for image scans is by design. |
| `zoxide` | 0.11.0-1 | extra | none | not needed | bin, run | none |

### Kubernetes

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `argocd` | 3.6.2-1 | extra | on request | not needed | pkg, bin | Server components ship no unit. |
| `cilium-cli` | 0.20.3-1 | extra | on request | not needed | bin | Version lookup on install or upgrade without `--version`. |
| `helm` | 4.3.0-1 | extra | on request | not needed | bin, doc | none beyond repository and registry operations |
| `helmfile` | 1.8.1-1 | extra | on request | not needed | bin | Remote sources in user helmfiles. |
| `k9s` | 0.60.0-1 | extra | background | managed: `k9s.skipLatestRevCheck: true` | bin, test | Cluster-specific K9s configs are not managed. |
| `krew` | 0.5.0-1 | extra | background | managed: `KREW_NO_UPGRADE_CHECK=1` | bin, test | Index updates stay on request. |
| `kubeconform` | 0.7.0-2 | extra | on request | none; `-schema-location` or `-cache` per run | bin, doc | Schema fetches reveal the Kubernetes version and resource kinds. |
| `kubectl` | 1.37.4-1 | extra | on request | not needed | bin | OpenTelemetry exporters are built in but not enabled. |
| `kubectx` | 0.11.0-1 | extra | on request | not needed | bin | Reads kubeconfig; `kubens` lists namespaces from the cluster. |
| `kustomize` | 5.8.3-1 | extra | on request | not needed | bin | Remote references in user kustomizations. |
| `popeye` | 0.22.1-1 | extra | on request | not needed | bin | none |
| `stern` | 1.35.0-1 | extra | on request | not needed | bin | none |
| `talosctl` | 1.14.8-1 | extra | on request | not needed | bin | none |

### Linters

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `actionlint` | 1.7.12-1 | extra | none | not needed | bin | none |
| `python-cfn-lint` | 1.57.1-1 | extra | on request | not needed; avoid `-u` | doc, src | Spec updates only with `-u`. |
| `shellharden` | 4.3.2-1 | extra | none | not needed | bin | none |
| `stylua` | 2.7.0-1 | extra | none | not needed | bin | none |
| `tombi` | 1.12.1-1 | extra | background | managed: `TOMBI_OFFLINE=true` | bin, run, test | Only cached schemas are used; refresh with `TOMBI_OFFLINE=false` for one command. |
| `vale` | 3.32.0-1 | extra | on request | not needed | bin | `vale sync` downloads styles. |
| `yamlfmt` | 0.21.0-1 | extra | none | not needed | bin | none |
| `markdownlint-cli2` | 0.24.2-1 | extra | none | not needed | src | Transitive Node.js dependencies not fully audited. |

### AI

| Package | Reviewed | Repo | Default network | Control | Check | Residual risk |
| ------- | -------- | ---- | --------------- | ------- | ----- | ------------- |
| `gemini-cli` | 1:0.73.0-1 | extra | background | managed: copy-once `~/.gemini/settings.json`, `GEMINI_TELEMETRY_*`; manual: `/privacy` | src, run, test | With Google login, Code Assist metrics, experiments and quota calls have no switch; extension update checks have no key. |

## Gaps and Unknowns

- The Arch build recipes for OBS Studio, Remmina, Nextcloud and KeePassXC could
  not be fetched. Their build options are inferred from the installed binaries
  and from the upstream source at the same tag.
- OBS Studio: a rebuild with `-DENABLE_WHATSNEW=OFF` was neither built nor
  tested.
- Remmina: the 1.4.44 source sends a daily handshake to `info.remmina.org`, but
  the installed binary lacks that address and a 25-second run made no
  connection. The reason is unverified.
- VLC: the art and metadata finders were not reached in the sandbox, so their
  hosts and payloads when enabled are unverified.
- Element Desktop, Telegram Desktop and the Mattermost server were reviewed from
  source and packaged configuration only, without a runtime capture. Element's
  analytics capture gate was not traced to the end.
- Gemini CLI: authenticated sessions were not tested; the Code Assist behavior
  comes from the bundled code.
- gitea-cli: the update check could not be reproduced in the sandbox; the
  opt-out rests on `gt help environment` of the reviewed version.
- Arduino CLI 1.5.1, a dependency of `arduino-language-server`, sent its update
  check in the sandbox only when the setting was explicitly `true`, although
  its documentation gives `true` as the default. The managed `false` keeps the
  check off either way.
- tombi: the behavior on a cache miss in offline mode was not tested.
- monit: the packaged `/etc/monitrc` is readable only by root and was not read.
- freerdp was reviewed from its package contents only.
- Rows marked `none` mostly rest on the main executable and the package file
  list. Plugins, helpers and transitive dependencies, such as ImageMagick
  delegates and Node.js modules, were not reviewed one by one.
- Packages outside this manifest, such as AUR or manually installed software,
  are not covered.
