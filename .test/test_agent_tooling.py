"""Contract tests for repository-managed Codex configuration and npm locks."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

LAUNCHERS = {
    "codex": ("codex-cli/locked", "codex"),
    "codex-context7-mcp": ("codex-mcp/context7", "context7-mcp"),
    "codex-playwright-mcp": ("codex-mcp/playwright", "playwright-mcp"),
}
# System runtimes the launcher falls back to, in order.
FALLBACK_RUNTIMES = (
    "/usr/local/bin/codex",
    "/usr/bin/codex",
    "/opt/homebrew/bin/codex",
)
# The servers each profile turns on. It must turn the others off by name: a
# profile inherits whatever it leaves out.
PROFILE_SERVERS = {
    "deep-review": {"context7", "openaiDeveloperDocs"},
    "explorer": {"context7", "openaiDeveloperDocs"},
    "github-write": set(),
    "live-readonly": {"grafana"},
    "ui": {"playwright"},
    "validator": set(),
}


@pytest.mark.parametrize("suffix", ["toml", "json"])
def test_managed_configs_parse_to_mappings(repo_root: Path, suffix):
    paths = sorted((repo_root / "dotfiles/.codex").glob(f"*.{suffix}"))
    assert paths, f"no managed Codex {suffix} configuration found"
    for path in paths:
        data = path.read_text(encoding="utf-8")
        parsed = tomllib.loads(data) if suffix == "toml" else json.loads(data)
        assert isinstance(parsed, dict), path.name


def test_network_and_app_access_are_explicit(repo_root):
    directory = repo_root / "dotfiles/.codex"
    configs = {
        path.stem: tomllib.loads(path.read_text(encoding="utf-8"))
        for path in directory.glob("*.toml")
    }
    network = {
        name: config["sandbox_workspace_write"]["network_access"]
        for name, config in configs.items()
        if "sandbox_workspace_write" in config
    }
    assert network == {
        "config.example": False,
        "github-write.config": True,
        "ui.config": False,
    }
    assert {
        name
        for name, config in configs.items()
        if config.get("sandbox_mode") == "workspace-write"
    } == network.keys()
    apps = {
        name: config["apps"]
        for name, config in configs.items()
        if "apps" in config
    }
    assert apps == {
        "config.example": {
            "_default": {
                "enabled": False,
                "destructive_enabled": False,
                "open_world_enabled": False,
                "default_tools_approval_mode": "prompt",
            }
        },
        "github-write.config": {
            "github": {
                "enabled": True,
                "destructive_enabled": False,
                "open_world_enabled": False,
                "default_tools_approval_mode": "writes",
            }
        },
    }


def test_profiles_enable_only_their_own_servers(repo_root: Path):
    def servers(path):
        return tomllib.loads(path.read_text(encoding="utf-8"))["mcp_servers"]

    directory = repo_root / "dotfiles/.codex"
    example = servers(directory / "config.example.toml")
    assert {key for key, config in example.items() if config["enabled"]} == {
        "context7",
        "openaiDeveloperDocs",
    }
    known = example.keys()
    profiles = {
        path.name.removesuffix(".config.toml"): servers(path)
        for path in directory.glob("*.config.toml")
    }
    assert {
        name: {server for server, config in own.items() if config["enabled"]}
        for name, own in profiles.items()
    } == PROFILE_SERVERS
    assert all(own.keys() == known for own in profiles.values())


def test_codex_files_stay_private_under_a_permissive_umask(
    repo_root: Path, tmp_path: Path, run_command, write_script
):
    binary = tmp_path / ".local/share/codex-cli/locked/node_modules/.bin/codex"
    write_script(binary, "#!/bin/sh\numask\n")
    launcher = repo_root / "dotfiles/.local/bin/codex"
    result = run_command(
        ["sh", "-c", 'umask 022; exec "$0"', launcher],
        env={"HOME": str(tmp_path)},
        check=True,
        timeout=5,
    )
    assert result.stdout == "0077\n"


@pytest.mark.parametrize(
    "launcher", ["codex-context7-mcp", "codex-playwright-mcp"]
)
def test_mcp_launcher_without_a_runtime_points_to_the_install_task(
    repo_root: Path, tmp_path: Path, run_command, launcher
):
    result = run_command(
        [repo_root / "dotfiles/.local/bin" / launcher],
        env={"HOME": str(tmp_path)},
        timeout=5,
    )
    assert result.returncode == 127
    assert result.stdout == ""
    assert "go-task codex:mcp:install" in result.stderr


def test_launcher_and_bootstrap_disable_optional_reporting(
    repo_root: Path, tmp_path: Path, run_command, write_script
):
    """The launcher must also protect existing, owner-managed installations."""
    payload = repo_root / "dotfiles"
    example = tomllib.loads(
        (payload / ".codex/config.example.toml").read_text(encoding="utf-8")
    )
    binary = tmp_path / ".local/share/codex-cli/locked/node_modules/.bin/codex"
    write_script(
        binary,
        f"#!{sys.executable}\n"
        "import json, sys\nprint(json.dumps(sys.argv[1:]))\n",
    )
    original = ["exec", "--", "a single argument", ""]
    result = run_command(
        [payload / ".local/bin/codex", *original],
        env={"HOME": str(tmp_path)},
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


@pytest.mark.parametrize("launcher", LAUNCHERS)
def test_launchers_use_the_directory_that_holds_the_linked_lockfiles(
    repo_root: Path, tmp_path: Path, run_command, write_script, launcher
):
    """The role links fixed paths, and Codex drops XDG variables for MCP."""
    package, command = LAUNCHERS[launcher]
    home = tmp_path / "home with spaces"
    binary = home / ".local/share" / package / "node_modules/.bin" / command
    write_script(binary, '#!/bin/sh\nprintf "%s\\n" "$0"\n')
    result = run_command(
        [repo_root / "dotfiles/.local/bin" / launcher, "resume"],
        env={"HOME": str(home), "XDG_DATA_HOME": str(tmp_path / "other")},
        check=True,
        timeout=5,
    )
    assert result.stdout == f"{binary}\n"


@pytest.mark.skipif(
    any(Path(path).exists() for path in FALLBACK_RUNTIMES),
    reason="a system Codex fallback exists on this host",
)
def test_launcher_without_any_runtime_points_to_the_install_task(
    repo_root: Path, tmp_path: Path, run_command
):
    result = run_command(
        [repo_root / "dotfiles/.local/bin/codex", "exec", "hello"],
        env={"HOME": str(tmp_path)},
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


@pytest.mark.parametrize("directory", [path for path, _ in LAUNCHERS.values()])
def test_package_locks_match_manifests_and_have_integrity(
    repo_root: Path, directory
):
    package_dir = repo_root / "dotfiles/.local/share" / directory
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
