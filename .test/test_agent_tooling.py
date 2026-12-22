"""Contract tests for repository-managed Codex configuration and npm locks."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

PACKAGE_DIRS = (
    "dotfiles/.local/share/codex-cli/locked",
    "dotfiles/.local/share/codex-mcp/context7",
    "dotfiles/.local/share/codex-mcp/playwright",
)
# System runtimes the launcher falls back to, in order.
FALLBACK_RUNTIMES = (
    "/usr/local/bin/codex",
    "/usr/bin/codex",
    "/opt/homebrew/bin/codex",
)


@pytest.mark.parametrize("suffix", ["toml", "json"])
def test_managed_configs_parse_to_mappings(repo_root: Path, suffix):
    paths = sorted((repo_root / "dotfiles/.codex").glob(f"*.{suffix}"))
    assert paths, f"no managed Codex {suffix} configuration found"
    for path in paths:
        data = path.read_text(encoding="utf-8")
        parsed = tomllib.loads(data) if suffix == "toml" else json.loads(data)
        assert isinstance(parsed, dict), path.name


def test_launcher_and_bootstrap_disable_optional_reporting(
    repo_root: Path, tmp_path: Path
):
    """The launcher must also protect existing, owner-managed installations."""
    payload = repo_root / "dotfiles"
    example = tomllib.loads(
        (payload / ".codex/config.example.toml").read_text(encoding="utf-8")
    )
    binary = tmp_path / "codex-cli/locked/node_modules/.bin/codex"
    binary.parent.mkdir(parents=True)
    binary.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\nprint(json.dumps(sys.argv[1:]))\n",
        encoding="utf-8",
    )
    binary.chmod(0o700)
    original = ["exec", "--", "a single argument", ""]
    result = subprocess.run(
        [payload / ".local/bin/codex", *original],
        env={"HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    args = json.loads(result.stdout)
    assert args[-len(original) :] == original
    defaults = args[: -len(original)]
    assert defaults
    assert len(defaults) % 2 == 0
    assert all(flag == "-c" for flag in defaults[::2])
    effective = tomllib.loads("\n".join(defaults[1::2]))
    for config in (effective, example):
        assert config["check_for_update_on_startup"] is False
        assert config["analytics"]["enabled"] is False
        assert config["feedback"]["enabled"] is False
        otel = config["otel"]
        for key in ("exporter", "trace_exporter", "metrics_exporter"):
            assert otel[key] == "none"
        assert otel["log_user_prompt"] is False
        assert otel["tool_result"]["max_bytes"] == 0


def test_launcher_finds_the_locked_runtime_in_the_default_data_home(
    repo_root: Path, tmp_path: Path
):
    """`go-task codex:install` writes here when XDG_DATA_HOME is unset."""
    binary = tmp_path / ".local/share/codex-cli/locked/node_modules/.bin/codex"
    binary.parent.mkdir(parents=True)
    binary.write_text(
        f"#!{sys.executable}\nimport sys\nprint(sys.argv[-1])\n",
        encoding="utf-8",
    )
    binary.chmod(0o700)
    result = subprocess.run(
        [repo_root / "dotfiles/.local/bin/codex", "resume"],
        env={"HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    assert result.stdout == "resume\n"


@pytest.mark.skipif(
    any(Path(path).exists() for path in FALLBACK_RUNTIMES),
    reason="a system Codex fallback exists on this host",
)
def test_launcher_without_any_runtime_points_to_the_install_task(
    repo_root: Path, tmp_path: Path
):
    result = subprocess.run(
        [repo_root / "dotfiles/.local/bin/codex", "exec", "hello"],
        env={"HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 127
    assert result.stdout == ""
    assert "go-task codex:install" in result.stderr


def test_ponytail_is_explicit_only(repo_root: Path):
    directory = repo_root / "dotfiles/.agents/skills/ponytail"
    metadata = yaml.safe_load(
        (directory / "SKILL.md").read_text().split("---", 2)[1]
    )
    config = yaml.safe_load((directory / "agents/openai.yaml").read_text())
    assert metadata["metadata"]["local_policy"] == "opt-in-lite"
    assert config["policy"]["allow_implicit_invocation"] is False
    assert "$ponytail" in config["interface"]["default_prompt"]


def test_ponytail_deploys_as_files_and_removes_the_legacy_directory_link(
    repo_root: Path,
):
    inventory = yaml.safe_load(
        (repo_root / "inventory/host_vars/this_host/dotfiles.yml").read_text()
    )
    payload = ".agents/skills/ponytail"
    destination = "{{ dotfiles_home }}/" + payload
    legacy = [
        link
        for link in inventory["dotfiles_legacy_directory_links"]
        if link["payload"] == payload
    ]
    assert [link["dest"] for link in legacy] == [destination]
    mappings = [
        (mapping["payload"], mapping["dest"])
        for mapping in inventory["dotfiles_mapping"]
        if mapping["payload"] == payload
        or mapping["payload"].startswith(payload + "/")
    ]
    assert sorted(mappings) == sorted(
        (f"{payload}/{name}", f"{destination}/{name}")
        for name in ("SKILL.md", "LICENSE", "agents/openai.yaml")
    )


@pytest.mark.parametrize("directory", PACKAGE_DIRS)
def test_package_locks_match_manifests_and_have_integrity(
    repo_root: Path, directory
):
    package_dir = repo_root / directory
    manifest = json.loads((package_dir / "package.json").read_text())
    lock = json.loads((package_dir / "package-lock.json").read_text())
    dependencies = manifest["dependencies"]
    packages = lock["packages"]
    assert isinstance(dependencies, dict)
    assert dependencies
    assert packages[""]["dependencies"] == dependencies
    for name, version in dependencies.items():
        assert packages[f"node_modules/{name}"]["version"] == version, name
    for path, package in packages.items():
        if not path or package.get("link") is True:
            continue
        integrity = package["integrity"]
        assert isinstance(integrity, str), path
        assert integrity, path
