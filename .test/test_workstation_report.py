"""Contract tests for read-only workstation reporting."""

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
