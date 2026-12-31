"""Contract tests for read-only workstation reporting."""

import json
import sys

import pytest

import workstation_report as report


def test_tool_group_reports_the_resolved_binary_and_every_failure(
    tmp_path, monkeypatch, write_script, capsys
):
    monkeypatch.setenv("PATH", str(tmp_path))
    write_script(
        tmp_path / "binary",
        '#!/bin/sh\n[ "$1" = --version ] && echo 1.2.3\n',
    )
    (tmp_path / "present").symlink_to("binary")
    write_script(
        tmp_path / "broken", "#!/bin/sh\necho unsupported >&2\nexit 1\n"
    )

    tools = [
        (name, ("--version",)) for name in ("present", "missing", "broken")
    ]
    assert report.print_tool_group(tools) == ["missing", "broken"]
    assert capsys.readouterr().out.splitlines() == [
        f"present: path={tmp_path}/binary; version=1.2.3",
        "missing: path=missing; version=unavailable",
        f"broken: path={tmp_path}/broken; version=unavailable (unsupported)",
    ]


@pytest.mark.parametrize(
    "scenario",
    [
        pytest.param((("uv", "git", "task"), (), 0), id="minimal"),
        pytest.param((("uv", "git", "task"), ("--strict",), 1), id="strict"),
        pytest.param((("uv", "task"), (), 1), id="missing-git"),
    ],
)
def test_doctor_requires_only_the_install_tools_unless_strict(
    tmp_path, repo_root, run_command, write_script, scenario
):
    installed, arguments, exit_code = scenario
    for tool in installed:
        write_script(tmp_path / tool, "#!/bin/sh\necho 1.2.3\n")
    completed = run_command(
        (
            sys.executable,
            str(repo_root / ".test/workstation_report.py"),
            "doctor",
            "--task-exe=task",
            *arguments,
        ),
        env={"HOME": str(tmp_path), "PATH": str(tmp_path)},
        timeout=30,
    )
    assert completed.returncode == exit_code, completed.stderr
    verdict = "ready" if "git" in installed else "git"
    assert f"User Install: {verdict}" in completed.stdout.splitlines()
    assert "\nAgent Tools: codex, codex-context7-mcp," in completed.stdout


@pytest.mark.parametrize(
    ("command", "paths", "closing"),
    [
        (
            "system-report",
            report.SYSTEM_MANAGED_PATHS,
            "docker group membership: ",
        ),
        (
            "browser-policies-report",
            report.BROWSER_POLICY_PATHS,
            "chromium: path=missing; version=unavailable",
        ),
    ],
)
def test_managed_path_reports_work_on_any_host(
    repo_root, run_command, command, paths, closing
):
    """The state of each path depends on the host, so accept every state."""
    completed = run_command(
        (sys.executable, repo_root / ".test/workstation_report.py", command),
        env={"HOME": "/nonexistent", "PATH": "/nonexistent"},
    )
    assert completed.returncode == 0, completed.stderr
    states = dict(
        line.split(": ", 1)
        for line in completed.stdout.splitlines()
        if line.startswith("/etc/")
    )
    assert states.keys() >= set(paths)
    allowed = {"exists", "broken symlink", "missing"}
    assert {states[path] for path in paths} <= allowed
    assert f"\n{closing}" in completed.stdout


@pytest.mark.parametrize(
    ("change", "finding"),
    [
        (lambda paths: paths, None),
        (lambda paths: [*paths, "/etc/new"], "only in Ansible: /etc/new"),
        (lambda paths: paths[1:], "only in report:  /etc/pacman.conf"),
        (lambda paths: paths[::-1], "same paths, different order"),
    ],
    ids=["same", "added", "removed", "reordered"],
)
def test_report_paths_must_match_the_role_paths(
    tmp_path, repo_root, run_command, change, finding
):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "system": change(report.SYSTEM_MANAGED_PATHS),
                "browser_policies": report.BROWSER_POLICY_PATHS,
            }
        )
    )
    completed = run_command(
        (sys.executable, repo_root / ".test/check_managed_paths.py", manifest)
    )
    assert completed.returncode == bool(finding)
    assert (finding or "managed paths consistent") in completed.stdout


def test_browser_policy_report_lists_other_managed_files(
    tmp_path, monkeypatch, capsys
):
    managed = tmp_path / "managed"
    managed.mkdir()
    target = managed / "current.json"
    target.touch()
    old = managed / "old.json"
    old.write_text("private contents")
    (managed / "nested").mkdir()
    monkeypatch.setattr(report, "BROWSER_POLICY_PATHS", [str(target)])
    monkeypatch.setenv("PATH", str(tmp_path))
    report.print_browser_policies_report()
    output = capsys.readouterr().out
    assert output.count(str(target)) == 1
    assert str(old) in output
    assert "private contents" not in output
    assert "nested" not in output
