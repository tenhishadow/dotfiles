#!/bin/bash
set -euo pipefail

if [[ ! -e /.dockerenv ]] || ! /usr/bin/systemd-detect-virt --quiet --container; then
  printf '%s\n' 'This destructive integration harness must run inside a container.' >&2
  exit 1
fi

export ANSIBLE_FORCE_COLOR="false"
export ANSIBLE_COLLECTIONS_PATH="/tmp/dotfiles-system-test-collections"
export CI="true"
export UV_PYTHON="/usr/bin/python3"
export UV_PROJECT_ENVIRONMENT="/tmp/dotfiles-system-test-venv"

# local.env is the single operator-facing override file. The DOTFILES_TEST_*
# names are the legacy spelling and remain accepted.
DOTFILES_TEST_PYPI_INDEX_URL="${DOTFILES_PYPI_INDEX_URL:-${DOTFILES_TEST_PYPI_INDEX_URL:-}}"
DOTFILES_TEST_PACMAN_MIRROR_URL="${DOTFILES_PACMAN_MIRROR_URL:-${DOTFILES_TEST_PACMAN_MIRROR_URL:-}}"

validate_https_url() {
  local authority
  local variable_name="$1"
  local value="$2"

  authority="${value#https://}"
  authority="${authority%%/*}"
  if [[ "${value}" != https://* || "${value}" =~ [[:space:]] || -z "${authority}" || "${authority}" == *@* ]]; then
    printf '%s must be an HTTPS URL without whitespace or user info.\n' "${variable_name}" >&2
    exit 1
  fi
}

validate_mirror_settings() {
  local arch_placeholder="\$arch"
  local repo_placeholder="\$repo"

  if [[ -n "${DOTFILES_TEST_PACMAN_MIRROR_URL:-}" ]]; then
    validate_https_url DOTFILES_TEST_PACMAN_MIRROR_URL "${DOTFILES_TEST_PACMAN_MIRROR_URL}"
    if [[ "${DOTFILES_TEST_PACMAN_MIRROR_URL}" != *"${repo_placeholder}"* || "${DOTFILES_TEST_PACMAN_MIRROR_URL}" != *"${arch_placeholder}"* ]]; then
      printf '%s\n' "DOTFILES_TEST_PACMAN_MIRROR_URL must contain literal \$repo and \$arch placeholders." >&2
      exit 1
    fi
  fi

  if [[ -n "${DOTFILES_TEST_PYPI_INDEX_URL:-}" ]]; then
    validate_https_url DOTFILES_TEST_PYPI_INDEX_URL "${DOTFILES_TEST_PYPI_INDEX_URL}"
  fi
}

configure_pacman_mirror() {
  if [[ -z "${DOTFILES_TEST_PACMAN_MIRROR_URL:-}" ]]; then
    return
  fi

  printf 'Server = %s\n' "${DOTFILES_TEST_PACMAN_MIRROR_URL}" >/etc/pacman.d/mirrorlist
  printf '%s\n' 'Using the configured pacman mirror.'
}

install_bootstrap_packages() {
  pacman --disable-sandbox -Syu --noconfirm --needed --noprogressbar \
    go-task uv git python sudo
}

prepare_python_environment() {
  if [[ -z "${DOTFILES_TEST_PYPI_INDEX_URL:-}" ]]; then
    return
  fi

  printf '%s\n' 'Installing locked Python dependencies from the configured index.'
  uv --no-config venv --python "${UV_PYTHON}" "${UV_PROJECT_ENVIRONMENT}" --quiet
  if ! uv export \
      --locked \
      --no-dev \
      --no-emit-project \
      --format requirements-txt \
      --quiet \
      | uv --no-config pip sync \
        --python "${UV_PROJECT_ENVIRONMENT}/bin/python" \
        --default-index "${DOTFILES_TEST_PYPI_INDEX_URL}" \
        --require-hashes \
        --no-build \
        --strict \
        --quiet \
        - >/dev/null 2>&1; then
    printf '%s\n' 'The configured Python index could not provide the locked dependencies.' >&2
    exit 1
  fi
  export UV_NO_SYNC="true"
}

system_package() {
  uv run python -c 'import sys, yaml; print(yaml.safe_load(sys.stdin)[sys.argv[1]])' \
    "$1" <roles/system/vars/archlinux.yml
}

check_system_tag_contract() {
  local package_tasks
  local preinstalled_tasks

  package_tasks="$(uv run ansible-playbook --list-tasks --tags pkg playbook_system.yml)"
  preinstalled_tasks="$(uv run ansible-playbook --list-tasks --skip-tags pkg playbook_system.yml)"

  if ! grep -Fq 'Chrony | Install package' <<<"${package_tasks}" \
      || grep -Fq 'Chrony | Render configuration' <<<"${package_tasks}"; then
    printf '%s\n' 'The pkg tag does not isolate time package installation.' >&2
    exit 1
  fi
  if grep -Fq 'Chrony | Install package' <<<"${preinstalled_tasks}" \
      || ! grep -Fq 'Chrony | Render configuration' <<<"${preinstalled_tasks}"; then
    printf '%s\n' 'Skipping pkg also skipped non-package time configuration.' >&2
    exit 1
  fi
}

# A task list cannot show that a selected tag still writes its files. The fstrim
# tag only starts a timer, which needs a virtual machine.
check_service_tags() {
  local -a managed_files=(
    /etc/ssh/sshd_config.d/20-dotfiles.conf
    /etc/tuned/profiles/workstation-performance/tuned.conf
  )
  local file

  pacman --disable-sandbox -S --noconfirm --needed --noprogressbar openssh >/dev/null
  rm -f -- "${managed_files[@]}"
  uv run ansible-playbook playbook_system.yml --tags sshd,tuned --skip-tags pkg \
    -e '{"system_is_container":false,"system_in_ci":false,"system_can_manage_systemd":false}'
  for file in "${managed_files[@]}"; do
    # Without the host inventory the SSHD file has a header and no setting.
    if ! grep -q '^[[:alpha:]]' "${file}"; then
      printf 'A service tag must write settings to %s\n' "${file}" >&2
      exit 1
    fi
  done
}

readonly chromium_dir=/etc/chromium/policies
readonly chromium_policy=10-dotfiles-managed.json
readonly chromium_backup="${chromium_policy}.1.2026-01-01@00:00:00~"

# A broken tool or playbook also exits nonzero, so the reason has to match.
require_refusal() {
  local output reason="$1"
  shift
  if output="$("$@")" || [[ "${output}" != *"${reason}"* ]]; then
    printf '%s\n' "${output}" "Expected a refusal with: ${reason}" >&2
    exit 1
  fi
}

check_policy_tags() {
  local firefox=/etc/firefox/policies/policies.json
  local -a policy_dirs=(/etc/{brave,chromium,firefox,thunderbird,vscode})
  local -a policy_playbook=(uv run ansible-playbook playbook_browser_policies.yml --tags)
  local -a firefox_playbook=("${policy_playbook[@]}" browser_policies_firefox)

  # The previous apply archived this name. A collision must preserve both files.
  printf 'second\n' >"${chromium_dir}/managed/${chromium_backup}"
  require_refusal 'mv: not replacing' "${policy_playbook[@]}" browser_policies_chromium
  if ! grep -Fxq '{}' "${chromium_dir}/${chromium_backup}" \
      || ! grep -Fxq second "${chromium_dir}/managed/${chromium_backup}"; then
    printf '%s\n' 'A policy backup collision must fail without overwriting either copy.' >&2
    exit 1
  fi

  rm -rf -- "${policy_dirs[@]}"
  mkdir -p "${firefox}"
  require_refusal "failed: [this_host] (item=${firefox})" \
    "${firefox_playbook[@]}" -e browser_policies_state=absent
  rmdir -- "${firefox}"
  "${firefox_playbook[@]}"
  if [[ "$(find "${policy_dirs[@]}" -type f 2>/dev/null)" != "${firefox}" ]]; then
    printf '%s\n' 'A policy family tag must write its own files and no others.' >&2
    exit 1
  fi
  require_refusal 'browser_policies role variables are invalid' \
    "${firefox_playbook[@]}" -e browser_policies_state=unknown
  "${firefox_playbook[@]}" -e browser_policies_state=absent
  if [[ -e "${firefox}" ]]; then
    printf '%s\n' 'The absent state must remove the managed policy file.' >&2
    exit 1
  fi

  # The host inventory turns the role's default extension lockdown off.
  uv run ansible-playbook playbook_browser_policies.yml -e '{
    "browser_policies_extension_lockdown_enabled": true,
    "browser_policies_firefox_extension_settings":
      {"probe@example.invalid": {"installation_mode": "allowed"}},
    "browser_policies_vscode_allowed_extensions": {"*": false, "example.probe": true}
  }'
  python3 - <<'PY'
import json
from pathlib import Path


def load(path):
    return json.loads(Path("/etc", path).read_text())


blocked = {
    "*": {
        "installation_mode": "blocked",
        "blocked_install_message": "Extensions are managed by dotfiles.",
    }
}
probe = {"probe@example.invalid": {"installation_mode": "allowed"}}
for browser in ("brave", "chromium"):
    policy = load(f"{browser}/policies/managed/10-dotfiles-managed.json")
    assert policy["ExtensionSettings"] == blocked, browser
for application, expected in (("firefox", blocked | probe), ("thunderbird", blocked)):
    policy = load(f"{application}/policies/policies.json")
    assert policy.keys() == {"policies"}, application
    assert policy["policies"]["ExtensionSettings"] == expected, application
extensions = load("vscode/policy.json")["AllowedExtensions"]
assert isinstance(extensions, str), "VS Code reads this list as a JSON string"
assert json.loads(extensions) == {"*": False, "example.probe": True}
PY
}

check_system_check_mode() {
  local before
  local -a system_state=(find /etc -printf '%p %y %m %s %T@ %l\n')

  before="$("${system_state[@]}" | sort)"
  CI=false go-task system:check
  if [[ "$("${system_state[@]}" | sort)" != "${before}" ]]; then
    printf '%s\n' 'The system dry run changed /etc.' >&2
    exit 1
  fi
}

check_policy_check_mode() {
  local before
  local -a policy_state=(
    find /etc/brave /etc/chromium /etc/firefox /etc/thunderbird /etc/vscode
    -printf '%p %y %m %s %T@\n'
  )

  before="$("${policy_state[@]}" 2>/dev/null | sort || true)"
  go-task browser-policies:check >/dev/null
  if [[ -z "${before}" || "$("${policy_state[@]}" 2>/dev/null | sort || true)" != "${before}" ]]; then
    printf '%s\n' 'The policy dry run changed a managed path.' >&2
    exit 1
  fi
}

check_time_dropin_tags() {
  local timesyncd=/tmp/dotfiles-time-tags/timesyncd.conf
  local journald=/tmp/dotfiles-time-tags/journald.conf
  local pacman_config=/tmp/dotfiles-time-tags/pacman.conf
  local refusal
  local -a time_playbook=(uv run ansible-playbook playbook_system.yml -e @.test/system/time_dropins.yml)

  "${time_playbook[@]}" --tags time --skip-tags pkg
  if [[ -e "${journald}" ]] \
      || ! grep -Fxq 'NTP=a.example.invalid b.example.invalid' "${timesyncd}" \
      || grep -q '^FallbackNTP=' "${timesyncd}"; then
    printf '%s\n' 'The time tag must write only the time drop-in and leave fallback servers at their system default.' >&2
    exit 1
  fi

  "${time_playbook[@]}" --skip-tags time,pkg,aur -e '{"system_ntp_servers":["changed.example.invalid"]}' \
    -e "system_multilib_db_path=/tmp/missing-multilib.db system_pacman_config_path=${pacman_config}"
  if [[ -e "${pacman_config}" ]]; then
    printf '%s\n' 'Skipping pkg must not enable multilib without its database.' >&2
    exit 1
  fi
  if [[ ! -s "${journald}" ]] || ! grep -Fxq 'NTP=a.example.invalid b.example.invalid' "${timesyncd}"; then
    printf '%s\n' 'Skipping time must leave the time drop-in intact and still manage journald.' >&2
    exit 1
  fi

  "${time_playbook[@]}" --tags time --skip-tags pkg -e '{"system_ntp_fallback_servers":["fallback.example.invalid"]}'
  if ! grep -Fxq 'FallbackNTP=fallback.example.invalid' "${timesyncd}"; then
    printf '%s\n' 'The time tag lost an explicit fallback server override.' >&2
    exit 1
  fi

  # Handlers also run after a failure, so a refusal has to precede every change.
  install -m 0644 /dev/null /etc/systemd/system/chronyd.service
  if refusal="$("${time_playbook[@]}" --check --tags time --skip-tags pkg -e system_time_backend=timesyncd)" \
      || [[ "${refusal}" != *'Refusing to replace unmanaged systemd unit override'* \
        || "${refusal}" == *'RUNNING HANDLER'* ]]; then
    printf '%s\n' "${refusal}" 'A refused time backend must not restart a service.' >&2
    exit 1
  fi
}

check_nodejs_package_migration() {
  local nodejs_package multilib_db
  nodejs_package="$(system_package system_nodejs_package)"
  local -a package_args=(
    --tags pkg
    -e "{\"system_packages\":[\"${nodejs_package}\"],\"system_time_enabled\":false}"
  )

  printf '%s\n' 'Verifying the Node.js LTS package migration...'
  # The current release never leaves the repositories, unlike an older LTS line.
  pacman --disable-sandbox -S --noconfirm --needed --noprogressbar \
    -- nodejs npm >/dev/null
  # The image has multilib enabled and synced, unlike a new host.
  multilib_db="$(system_package system_multilib_db_path)"
  rm -- "${multilib_db}"
  uv run ansible-playbook playbook_system.yml "${package_args[@]}"
  if [[ ! -s "${multilib_db}" ]]; then
    printf '%s\n' 'The pkg tag did not fetch the missing multilib database.' >&2
    exit 1
  fi

  # The query also matches provides, so it names the one installed provider.
  if [[ "$(pacman -Qq -- nodejs)" != "${nodejs_package}" ]]; then
    printf '%s\n' 'The selected Node.js provider did not replace the previous one.' >&2
    exit 1
  fi
  npm --version >/dev/null
  go-task deps-renovate
  run_convergence_check nodejs-package playbook_system.yml "${package_args[@]}"
}

prepare_restore_migration() {
  go-task system -- --tags pkg \
    -e '{"system_packages":["cronie","neovim"],"system_time_enabled":false}'
  # The pkg tag must also reach the packages that service tasks install.
  pacman -Q -- reflector >/dev/null
  printf '%s\n' '#Ansible: neovim lazy restore' '@daily old' '@daily unrelated' | crontab -
  # The plan names the job and leaves it alone.
  [[ "$(go-task dotfiles:plan)$(crontab -l)" == *'cron: neovim lazy restore'*'@daily old'* ]]
}

check_restore_migration() {
  local units=/root/.config/systemd/user name=dotfiles-nvim-restore
  [[ "$(crontab -l)" == '@daily unrelated' ]]
  [[ "${units}/timers.target.wants/${name}.timer" -ef "${units}/${name}.timer" ]]
  XDG_RUNTIME_DIR="$(mktemp -d)" systemd-analyze --user --man=no --recursive-errors=no verify \
    "${units}/${name}.timer" "${units}/${name}.service"
}

seed_previous_policy() {
  local policy="${chromium_dir}/managed/${chromium_policy}"

  # An older policy, the backup that an earlier role version left beside it, and
  # a foreign file that only resembles one.
  install -D -m 0644 /dev/stdin "${policy}" <<<'{}'
  install -m 0644 /dev/stdin "${chromium_dir}/managed/${chromium_backup}" <<<'{}'
  install -m 0644 /dev/stdin "${policy}.1.2@3~" <<<'{}'
}

install_time_contract_package() {
  local time_contract_package

  time_contract_package="$(system_package system_chrony_package)"
  pacman --disable-sandbox -S --noconfirm --needed --noprogressbar \
    -- "${time_contract_package}" >/dev/null
}

run_convergence_check() {
  local result_name="$1"
  local playbook="$2"
  local result_path status=0
  shift 2

  result_path="${convergence_results_dir}/${result_name}.json"
  printf 'Checking %s convergence...\n' "${result_name}"
  ANSIBLE_STDOUT_CALLBACK=ansible.posix.json \
    uv run ansible-playbook "${playbook}" "$@" >"${result_path}" || status="$?"
  python3 .test/assert_ansible_convergence.py "${result_path}"
  return "${status}"
}

prepare_dotfiles_cleanup_contract() {
  local removed_target
  local preserved_target="/tmp/dotfiles-user-owned-nvim"

  mkdir -p /root/.config/nvim /root/.agents/skills "${preserved_target}"
  ln -s "${PWD}/dotfiles/.agents/skills/ponytail" /root/.agents/skills/ponytail
  ln -s "${preserved_target}" /root/.nvim
  removed_target="$(realpath --relative-to=/root/.config/nvim "${PWD}/dotfiles/.vimrc")"
  ln -s "${removed_target}" /root/.config/nvim/init.vim
}

prepare_dotfiles_baseline_contract() {
  local htop_target path

  mkdir -p /root/.config/htop /root/.mplayer /root/.config/pip
  for path in .npmrc .yarnrc .config/pip/pip.conf; do
    ln -s "${PWD}/dotfiles/${path}" "/root/${path}"
  done
  htop_target="$(realpath --relative-to=/root/.config/htop "${PWD}/dotfiles/.config/htop/htoprc")"
  ln -s "${htop_target}" /root/.config/htop/htoprc
  ln -s "${PWD}/dotfiles/.mplayer/config" /root/.mplayer/config
  ln -s "${PWD}/dotfiles/.config/kxkbrc" /root/.config/kxkbrc
  printf '%s\n' '# local defaults' >/root/.config/mimeapps.list
}

check_dotfiles_baseline_check_mode() {
  local check_output="${convergence_results_dir}/baseline-check.json"
  local expected_htop_target

  expected_htop_target="$(
    realpath --relative-to=/root/.config/htop \
      "${PWD}/dotfiles/.config/htop/htoprc"
  )"
  if ! ANSIBLE_JSON_INDENT=0 ANSIBLE_STDOUT_CALLBACK=ansible.posix.json \
    uv run ansible-playbook playbook_install.yml --check --tags configs >"${check_output}"; then
    printf '%s\n' 'Baseline migration failed in check mode.' >&2
    cat "${check_output}" >&2
    exit 1
  fi
  python3 - "${check_output}" <<'PY'
import json
import sys
from pathlib import Path

result = json.loads(Path(sys.argv[1]).read_text())
predicted = {
    item[item["ansible_loop_var"]]["dest"]
    for play in result["plays"]
    for task in play["tasks"]
    for host in task["hosts"].values()
    if host.get("action") == "ansible.builtin.copy"
    for item in host.get("results", [])
    if item.get("changed")
}
expected = {"/root/.config/htop/htoprc", "/root/.mplayer/config", "/root/.config/kxkbrc"}
expected.update({"/root/.npmrc", "/root/.yarnrc", "/root/.config/pip/pip.conf"})
if missing := expected - predicted:
    sys.exit(f"Check mode did not predict seeding {sorted(missing)}")
PY
  if [[ ! -L /root/.config/kxkbrc \
      || ! -L /root/.config/htop/htoprc \
      || "$(readlink -- /root/.config/htop/htoprc)" != "${expected_htop_target}" \
      || ! -L /root/.mplayer/config \
      || "$(readlink -- /root/.mplayer/config)" != "${PWD}/dotfiles/.mplayer/config" ]]; then
    printf '%s\n' 'Check mode modified a legacy baseline symlink.' >&2
    exit 1
  fi
}

mutate_dotfiles_baseline() {
  cmp dotfiles/.npmrc /root/.npmrc
  npm config set fund=true --location=user --offline
  grep -Fqx 'fund=false' dotfiles/.npmrc
  cmp dotfiles/.config/kxkbrc /root/.config/kxkbrc
  printf '%s\n' '# local layout' >>/root/.config/kxkbrc
  printf '%s\n' '# container-local-baseline-marker' >>/root/.config/htop/htoprc
}

verify_dotfiles_baseline_preserved() {
  if ! grep -Fqx 'fund=true' /root/.npmrc \
    || ! grep -Fqx '# container-local-baseline-marker' /root/.config/htop/htoprc \
    || ! grep -Fqx '# local layout' /root/.config/kxkbrc \
    || ! grep -Fqx '# local defaults' /root/.config/mimeapps.list; then
    printf '%s\n' 'Dotfiles convergence overwrote a local baseline change.' >&2
    exit 1
  fi
}

# Print the elapsed time before each step below; functions do not inherit the trap.
trap 'printf "[%s s] %s\n" "${SECONDS}" "${BASH_COMMAND%%[[:cntrl:]]*}"' DEBUG

validate_mirror_settings
configure_pacman_mirror
if [[ -n "${DOTFILES_TEST_PACMAN_MIRROR_URL:-}" ]]; then
  if ! install_bootstrap_packages >/dev/null 2>&1; then
    printf '%s\n' 'The configured pacman mirror could not provide the bootstrap packages.' >&2
    exit 1
  fi
else
  install_bootstrap_packages >/dev/null
fi
prepare_python_environment
uv run ansible-playbook .test/system/packages.yml
check_system_tag_contract
check_system_check_mode
install_time_contract_package
prepare_dotfiles_cleanup_contract
prepare_dotfiles_baseline_contract
convergence_results_dir="$(mktemp -d)"
check_dotfiles_baseline_check_mode
check_nodejs_package_migration
prepare_restore_migration

if [[ -e /usr/lib/systemd/system/dotfiles-absent-ntpd.service || -L /etc/systemd/system/dotfiles-absent-ntpd.service ]]; then
  printf '%s\n' 'The absent-unit time contract fixture unexpectedly exists.' >&2
  exit 1
fi

printf '%s\n' 'Verifying preventative time-service masking and Chrony syntax...'
uv run ansible-playbook .test/system/time_contract.yml
# The package is installed only to provide chronyd for template validation.
# Remove its vendor config so the full role test can still prove that container
# guards do not create the host-only managed Chrony path.
rm -f -- /etc/chrony.conf

seed_previous_policy
check_policy_check_mode
printf '%s\n' 'Applying all repository layers in the Arch container...'
# Exercise real container guards independently from the separate CI guard.
CI=false go-task all -- --skip-tags pkg,aur
check_restore_migration

printf '%s\n' 'Verifying observable post-install state...'
uv run ansible-playbook .test/system/verify.yml
[[ "$(go-task browser-policies:report)" == *"${chromium_dir}/managed/${chromium_policy}.1.2@3~"* ]]

mutate_dotfiles_baseline
run_convergence_check \
  time-contract \
  .test/system/time_contract.yml \
  -e system_time_contract_negative_tests=false
CI=false run_convergence_check dotfiles playbook_install.yml
verify_dotfiles_baseline_preserved
CI=false run_convergence_check system playbook_system.yml --skip-tags pkg,aur
python3 - "${convergence_results_dir}/system.json" <<'PY'
import json
import sys
from pathlib import Path

result = json.loads(Path(sys.argv[1]).read_text())
facts = {}
for play in result["plays"]:
    for task in play["tasks"]:
        for host in task["hosts"].values():
            facts.update(host.get("ansible_facts", {}))
expected = {
    # Any other manager would hide a missing container guard.
    "ansible_service_mgr": "systemd",
    "system_in_ci": False,
    "system_is_container": True,
    "system_can_manage_systemd": False,
    "system_time_backend": "none",
}
if any(facts.get(key) != value for key, value in expected.items()):
    sys.exit("The real system role did not select container guards independently of CI")
print("Verified real container guards with CI=false and time backend=none.")
PY
CI=false run_convergence_check browser-policies playbook_browser_policies.yml
check_policy_tags
check_time_dropin_tags
check_service_tags
printf '%s\n' 'All container checks passed.'
