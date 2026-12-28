"""Shared checkout, workflow and CLI fixtures for contract tests."""

import functools
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml


@pytest.fixture(name="repo_root", scope="session")
def fixture_repo_root() -> Path:
    """Return the test checkout independently of the shell cwd."""
    return Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def github_yaml(repo_root):
    """Keep GitHub expression values and the YAML 'on' key as strings."""

    def load(path: str):
        return yaml.load(
            (repo_root / ".github" / path).read_text(), Loader=yaml.BaseLoader
        )

    return load


@pytest.fixture(name="run_command", scope="session")
def fixture_run_command() -> Callable[..., subprocess.CompletedProcess[str]]:
    """Capture a CLI result with a timeout; accept subprocess.run overrides."""
    return functools.partial(
        subprocess.run,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )


@pytest.fixture(name="write_script", scope="session")
def fixture_write_script():
    """Write an executable test double in a temporary directory."""

    def write(path: Path, script: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(script, encoding="utf-8")
        path.chmod(0o700)

    return write


@pytest.fixture(name="git")
def fixture_git(monkeypatch, run_command, tmp_path_factory):
    """Give Git, also below other commands, only a test configuration."""
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    config = tmp_path_factory.mktemp("git") / "config"
    config.write_text(
        "[user]\nname = test\nemail = t@t.invalid\n"
        "[core]\nexcludesFile = /dev/null\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def run(directory: Path, *args: str):
        return run_command(["git", *args], cwd=directory, check=True).stdout

    return run
