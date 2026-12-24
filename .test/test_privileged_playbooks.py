"""Contract tests for the opt-in playbooks on systems they do not support."""

from pathlib import Path

import pytest


@pytest.mark.skipif(
    Path("/etc/arch-release").exists(), reason="Arch Linux is supported"
)
@pytest.mark.parametrize(
    ("playbook", "message"),
    [
        ("playbook_system.yml", "does not support this distribution"),
        ("playbook_browser_policies.yml", "supports Arch Linux only"),
    ],
)
def test_unsupported_system_is_rejected_before_escalation(
    run_command, repo_root, playbook, message
):
    result = run_command(
        ["ansible-playbook", playbook, "-e", "ansible_become_exe=/nonexistent"],
        cwd=repo_root,
        timeout=60,
    )
    assert result.returncode == 2
    assert message in result.stdout + result.stderr
