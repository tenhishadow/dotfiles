"""Tests for machine-readable Ansible convergence recaps."""

import json
import sys
from pathlib import Path

import pytest

import assert_ansible_convergence


def test_recap_rejects_empty_or_incomplete_second_pass():
    stats = {
        "ok": 1,
        "changed": 0,
        "failures": 0,
        "ignored": 0,
        "rescued": 0,
        "unreachable": 0,
    }
    assert not assert_ansible_convergence.check_stats({"host": stats})
    assert assert_ansible_convergence.check_stats({"host": stats | {"ok": 0}})
    del stats["rescued"]
    assert assert_ansible_convergence.check_stats({"host": stats}) == [
        "host: rescued=missing"
    ]


def test_recap_names_the_tasks_behind_a_violation(tmp_path: Path):
    items = [
        {"changed": False, "msg": "fine"},
        {"changed": True, "dest": "/etc/motd"},
        # Ansible reports a failed loop item without "failed".
        {"changed": False, "exception": "none", "msg": "Refusing"},
    ]
    task = {"task": {"name": "Render"}, "hosts": {"host": {"results": items}}}
    path = tmp_path / "result.json"
    path.write_text(
        json.dumps({"stats": {"host": {}}, "plays": [{"tasks": [task]}]}),
        encoding="utf-8",
    )
    assert assert_ansible_convergence.check_recap(path)[-2:] == [
        "host: Render: /etc/motd",
        "host: Render: Refusing",
    ]


def test_recap_reports_all_violations():
    stats = {
        "ok": 1,
        "changed": 1,
        "failures": 2,
        "ignored": 3,
        "rescued": 4,
        "unreachable": 5,
    }
    assert assert_ansible_convergence.check_stats({"host": stats}) == [
        "host: changed=1, failures=2, ignored=3, rescued=4, unreachable=5"
    ]


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("not JSON", "cannot read Ansible JSON"),
        ("{}", "missing the stats mapping"),
        ('{"stats": {}}', "contains no host stats"),
        ('{"stats": {"host": []}}', "recap is not a mapping"),
    ],
    ids=["invalid-json", "missing-stats", "empty-stats", "invalid-host"],
)
def test_malformed_results_are_rejected(tmp_path: Path, content, expected):
    path = tmp_path / "result.json"
    path.write_text(content, encoding="utf-8")
    assert any(
        expected in error
        for error in assert_ansible_convergence.check_recap(path)
    )


def test_exit_status_follows_the_worst_result(
    tmp_path: Path, repo_root, run_command
):
    recap = dict.fromkeys(assert_ansible_convergence.CONVERGENCE_COUNTERS, 0)
    clean, dirty = tmp_path / "clean.json", tmp_path / "dirty.json"
    for path, changed in ((clean, 0), (dirty, 1)):
        stats = {"host": recap | {"ok": 1, "changed": changed}}
        path.write_text(json.dumps({"stats": stats}), encoding="utf-8")
    script = repo_root / ".test/assert_ansible_convergence.py"

    def check(*paths):
        return run_command([sys.executable, script, *paths])

    assert check(clean).returncode == 0
    failed = check(dirty, clean)
    assert failed.returncode == 1
    assert "dirty: convergence failed" in failed.stderr
    assert check().returncode == 2
