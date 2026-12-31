"""Regression tests for repository-specific Ansible semantics."""

import shutil
import sys
from pathlib import Path

import pytest

import check_ansible_semantics


@pytest.mark.parametrize("handler_role", ["alpha", "beta"])
def test_notify_resolves_only_handlers_in_its_role(
    tmp_path: Path, handler_role
):
    task_path = tmp_path / "roles/alpha/tasks/main.yml"
    task_path.parent.mkdir(parents=True)
    task_path.write_text(
        "---\n- name: Alpha | Run command\n"
        "  ansible.builtin.debug:\n    msg: alpha\n"
        "  notify: Service | Restart service\n",
        encoding="utf-8",
    )
    handler_path = tmp_path / f"roles/{handler_role}/handlers/main.yml"
    handler_path.parent.mkdir(parents=True)
    handler_path.write_text(
        "---\n- name: Service | Restart service\n"
        "  ansible.builtin.debug:\n    msg: service\n",
        encoding="utf-8",
    )

    errors = check_ansible_semantics.check_notify(tmp_path, [task_path])

    assert errors == (
        []
        if handler_role == "alpha"
        else [
            "roles/alpha/tasks/main.yml: notify "
            "'Service | Restart service' has no matching handler name"
        ]
    )


@pytest.mark.parametrize(
    ("name", "accepted"),
    [
        ("System | Install package", True),
        ("Install package", False),
        ("system | Install package", False),
        ("System | install package", False),
        ("System | Install", False),
        ("System | Install | Package", False),
    ],
)
def test_names_need_a_domain_a_verb_and_an_object(
    tmp_path: Path, name, accepted
):
    path = tmp_path / "roles/alpha/tasks/main.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"- name: Alpha | Group tasks\n  block:\n    - name: {name}\n",
        encoding="utf-8",
    )
    problems = check_ansible_semantics.check_names(tmp_path, [path])
    assert len(problems) == (not accepted), problems


def test_cli_checks_notifications_in_tasks_and_defaults(
    tmp_path, repo_root, run_command
):
    script = tmp_path / ".test/check_ansible_semantics.py"
    script.parent.mkdir()
    shutil.copyfile(repo_root / ".test/check_ansible_semantics.py", script)
    role = tmp_path / "roles/alpha"
    for directory in ("defaults", "handlers", "tasks"):
        (role / directory).mkdir(parents=True)
    defaults = role / "defaults/main.yml"
    defaults.write_text(
        "alpha_dropins:\n"
        "  - {name: a, notify: Service | Restart service}\n"
        "  - {name: b, notify: Service | Restart renamed service}\n"
        "  - {name: c, notify: '{{ alpha_handler }}'}\n",
        encoding="utf-8",
    )
    (role / "handlers/main.yml").write_text(
        "- name: Service | Restart service\n", encoding="utf-8"
    )
    (role / "tasks/main.yml").write_text(
        "- name: Service | Render file\n"
        "  ansible.builtin.debug: {}\n  notify: Missing\n",
        encoding="utf-8",
    )
    result = run_command([sys.executable, script])
    assert result.returncode == 1
    assert result.stdout.splitlines()[1:] == [
        "  roles/alpha/tasks/main.yml: notify "
        "'Missing' has no matching handler name",
        "  roles/alpha/defaults/main.yml: notify "
        "'Service | Restart renamed service' has no matching handler name",
    ]


@pytest.mark.parametrize("section", ["tasks", "handlers"])
def test_only_task_notifications_require_handlers(tmp_path: Path, section):
    path = tmp_path / f"roles/alpha/{section}/main.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        """\
- block:
    - ansible.builtin.debug:
        msg: {notify: enabled}
      vars: {notify: example}
  rescue:
    - ansible.builtin.debug: {}
      notify: [Missing, '{{ handler }}']
  always:
    - ansible.builtin.debug: {}
      notify: Another
""",
        encoding="utf-8",
    )
    assert check_ansible_semantics.check_notify(tmp_path, [path]) == [
        f"roles/alpha/{section}/main.yml: notify '{name}' "
        "has no matching handler name"
        for name in ("Missing", "Another")
    ]
