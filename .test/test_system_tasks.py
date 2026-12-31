"""Run task files of the system role against stub commands."""

import json
import os

import pytest

# Every unit is a file that holds its state.
SYSTEMCTL = """\
#!/bin/sh
case "$1" in
  show)
    [ "$2" = "$WAITS" ] && boot=enabled || boot=disabled
    printf 'LoadState=loaded\\nUnitFileState=%s\\n' "$boot"
    echo "ActiveState=$(cat "$UNITS/$2")" ;;
  enable) touch "$UNITS/$2.boot" ;;
  stop) [ "$2" != "$STUCK" ] && echo inactive >"$UNITS/$2" ;;
  start | restart) echo active >"$UNITS/$2" ;;
  is-enabled) echo disabled && exit 1 ;;
esac
"""
HANDOVER = """\
- hosts: all
  connection: local
  gather_facts: false
  force_handlers: true
  vars:
    ansible_become: false
    ansible_python_interpreter: "{{ ansible_playbook_python }}"
    ansible_facts:
      services: {old.service: {}, new.service: {}, old-wait.service: {}, new-wait.service: {}}
    units: "{{ root }}/{{ inventory_hostname }}"
    system_can_manage_chrony: false
    system_can_manage_systemd: true
    system_can_manage_timesyncd: true
    system_config_owner: "{{ owner }}"
    system_config_group: "{{ group }}"
    system_is_container: true
    system_packages_enabled: false
    system_systemd_system_unit_dir: "{{ units }}/masks"
    system_time_backend: timesyncd
    system_time_conflicting_services: [old.service]
    system_time_service_name: new.service
    system_time_wait_service_name: new-wait.service
    system_time_wait_services: {chrony: old-wait.service, timesyncd: new-wait.service}
    system_timesyncd_dropin_dir: "{{ units }}/dropins"
    system_timesyncd_main_path: "{{ units }}/timesyncd.conf"
  environment:
    STUCK: "{{ (inventory_hostname == 'stuck') | ternary('old.service', '') }}"
    WAITS: "{{ (inventory_hostname != 'plain') | ternary('old-wait.service', '') }}"
    UNITS: "{{ units }}"
  tasks:
    - ansible.builtin.import_role: {name: system, tasks_from: time}
"""
# pacman -T names an unsatisfied package and exits 127, as does a missing
# library before pacman can answer. A warning decides nothing.
PACMAN = """\
#!/bin/sh
echo "warning: directive not recognized" >&2
[ "$ANSWER" = missing ] && echo "$3"
exit "$CODE"
"""
BOOTSTRAP = """\
- hosts: all
  connection: local
  gather_facts: false
  vars:
    # The first bootstrap task escalates, so no host gets past it.
    ansible_become_exe: /nonexistent
    ansible_python_interpreter: "{{ ansible_playbook_python }}"
    ansible_facts: {user_id: builder}
    system_root_user: root
    system_aur_build_packages: [helper-build]
    system_aur_build_root: "{{ root }}/build"
    system_aur_helper_binary_path: "{{ root }}/helper"
    system_aur_helper_package: helper
    system_aur_helper_repo: "{{ root }}/repository"
  environment: {ANSWER: "{{ inventory_hostname }}", CODE: "{{ code }}"}
  tasks:
    - ansible.builtin.import_role: {name: system, tasks_from: aur}
"""
# Check mode, because the notified handler would load the real kernel settings.
SYSCTL = """\
- hosts: all
  connection: local
  gather_facts: false
  check_mode: true
  diff: true
  vars:
    ansible_become: false
    ansible_python_interpreter: "{{ ansible_playbook_python }}"
    system_config_owner: "{{ owner }}"
    system_config_group: "{{ group }}"
    system_in_ci: false
    system_is_container: false
    system_sysctl_default_settings: {b.default: 1, c.both: 1}
    system_sysctl_file_path: "{{ root }}/sysctl.conf"
    system_sysctl_settings: {c.both: 2, a.host: 2}
  tasks:
    - ansible.builtin.import_role: {name: system, tasks_from: sys-sysctl}
"""


@pytest.fixture(name="play")
def _play(tmp_path, repo_root, run_command):
    """Run a play on the named local hosts with the stubs first in PATH."""

    def run(playbook, hosts, **environment):
        (tmp_path / "play.yml").write_text(playbook)
        variables = {
            "root": str(tmp_path),
            "owner": os.getuid(),
            "group": os.getgid(),
        }
        inventory = {"all": {"hosts": hosts, "vars": variables}}
        (tmp_path / "hosts.yml").write_text(json.dumps(inventory))
        return run_command(
            [
                "ansible-playbook",
                f"-i{tmp_path}/hosts.yml",
                f"{tmp_path}/play.yml",
            ],
            cwd=repo_root,
            env=os.environ
            | {"PATH": f"{tmp_path}/bin{os.pathsep}{os.environ['PATH']}"}
            | environment,
            timeout=120,
        )

    return run


def test_time_handover(tmp_path, play, write_script):
    """A forced handler must not start a second time daemon."""
    write_script(tmp_path / "bin/systemctl", SYSTEMCTL)
    hosts = [tmp_path / name for name in ("stuck", "control", "plain")]
    for units in hosts:
        (units / "masks").mkdir(parents=True)
        (units / "timesyncd.conf").touch()
        (units / "old.service").write_text("active\n")
        for unit in ("new", "old-wait", "new-wait"):
            (units / f"{unit}.service").write_text("inactive\n")
    result = play(HANDOVER, {units.name: {} for units in hosts})
    assert [
        # The drop-in notified the handler before the stop failed. Only an
        # enabled wait service of the old daemon carries over, for boot only.
        [(units / f"{unit}.service").read_text() for unit in ("old", "new")]
        + [(units / "dropins").exists()]
        + [(units / "new-wait.service.boot").exists()]
        + [(units / "new-wait.service").read_text()]
        for units in hosts
    ] == [
        ["active\n", "inactive\n", True, False, "inactive\n"],
        ["inactive\n", "active\n", True, True, "inactive\n"],
        ["inactive\n", "active\n", True, False, "inactive\n"],
    ], result.stdout
    assert result.returncode == 2, result.stdout


def test_aur_bootstrap_needs_proof_of_absence(tmp_path, play, write_script):
    """Only a helper that pacman reports as missing is bootstrapped."""
    write_script(tmp_path / "bin/pacman", PACMAN)
    codes = {"installed": 0, "missing": 127, "unloadable": 127, "broken": 1}
    result = play(
        BOOTSTRAP,
        {host: {"code": code} for host, code in codes.items()},
        ANSIBLE_STDOUT_CALLBACK="ansible.posix.json",
    )
    assert {
        host: task["task"]["name"]
        for play in json.loads(result.stdout)["plays"]
        for task in play["tasks"]
        for host, outcome in task["hosts"].items()
        if outcome.get("failed")
    } == {
        "missing": "system : AUR | Install build dependencies",
        "unloadable": "system : AUR | Query helper package",
        "broken": "system : AUR | Query helper package",
    }, result.stdout
    assert not (tmp_path / "build").exists()


def test_host_sysctl_settings_override_the_role_defaults(play):
    result = play(
        SYSCTL, {"host": {}}, ANSIBLE_STDOUT_CALLBACK="ansible.posix.json"
    )
    assert result.returncode == 0, result.stdout
    (task,) = json.loads(result.stdout)["plays"][0]["tasks"][:1]
    (diff,) = task["hosts"]["host"]["diff"][:1]
    assert [
        line for line in diff["after"].splitlines() if line[:1] not in ("", "#")
    ] == ["a.host = 2", "b.default = 1", "c.both = 2"]
