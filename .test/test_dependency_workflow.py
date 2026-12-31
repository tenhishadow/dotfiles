"""Exercise weekly dependency refresh and publication boundaries."""

import json
import os
import shutil
import sys

import pytest

import update_dependencies

CI_FILES = {
    ".github/workflows/ansible.yml": (
        "name: Check\non: push\npermissions:\n  contents: read\n"
        "jobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
        f"      - uses: actions/checkout@{'1' * 40} # v1.2.3\n"
    ),
    ".github/actions/setup/action.yml": (
        "name: Setup\ndescription: Setup\nruns:\n  using: composite\n  steps:\n"
        f"    - uses: astral-sh/setup-uv@{'1' * 40} # v1.2.3\n"
        "      with:\n"
        "        # renovate: datasource=github-releases depName=astral-sh/uv\n"
        '        version: "1.2.3"\n'
    ),
}
DEPENDENCY_FILES = (
    *CI_FILES,
    ".github/tools/commitlint/package.json",
    ".github/tools/commitlint/package-lock.json",
    ".pre-commit-config.yaml",
    "Taskfile.yml",
    "requirements.yml",
    "uv.lock",
    "dotfiles/.config/nvim/lazy-lock.json",
    "dotfiles/.local/share/codex-cli/locked/package.json",
    "dotfiles/.local/share/codex-cli/locked/package-lock.json",
    "dotfiles/.local/share/codex-mcp/context7/package.json",
    "dotfiles/.local/share/codex-mcp/context7/package-lock.json",
)


@pytest.fixture(name="workflow", scope="module")
def _workflow(github_yaml):
    return github_yaml("workflows/dependencies.yml")


def test_refresh_passes_the_validation_python_to_dependency_upgrades(
    workflow, tmp_path, github_yaml, run_command, write_script
):
    setup = github_yaml("actions/setup/action.yml")
    python_version = next(
        step["with"]["python-version"]
        for step in setup["runs"]["steps"]
        if step.get("uses", "").startswith("astral-sh/setup-uv@")
    )
    refresh = workflow["jobs"]["refresh"]
    step = next(
        step
        for step in refresh["steps"]
        if "go-task deps-upgrade" in step.get("run", "")
    )
    write_script(tmp_path / "go-task", '#!/bin/sh\necho "$UV_PYTHON"\n')
    result = run_command(
        ["bash", "-euo", "pipefail", "-c", step["run"]],
        cwd=tmp_path,
        env={
            **refresh.get("env", {}),
            "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig"),
            "GITHUB_WORKSPACE": str(tmp_path),
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        },
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == python_version


def test_publisher_keeps_the_shared_release_token_out_of_dependency_execution(
    workflow, github_yaml
):
    release = github_yaml("workflows/release.yml")
    publisher = next(
        step
        for step in workflow["jobs"]["publish"]["steps"]
        if step.get("uses", "").startswith("peter-evans/create-pull-request@")
    )
    release_action = next(
        step
        for step in release["jobs"]["release-please"]["steps"]
        if step.get("uses", "").startswith("googleapis/release-please-action@")
    )

    assert (
        publisher["with"]["token"]
        == release_action["with"]["token"]
        == "${{ secrets.RELEASE_TOKEN }}"
    )
    assert "secrets." not in json.dumps(workflow["jobs"]["refresh"])
    assert all(
        "secrets." not in json.dumps(step)
        for step in workflow["jobs"]["publish"]["steps"]
        if step is not publisher
    )


@pytest.fixture(name="repository")
def _repository(tmp_path, git):
    checkout = tmp_path / "repository"
    checkout.mkdir()
    git(checkout, "init", "--quiet")
    for name in (*DEPENDENCY_FILES, "README.md", "pyproject.toml"):
        path = checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(CI_FILES.get(name, "original\n"))
    git(checkout, "add", ".")
    git(checkout, "commit", "--quiet", "--message", "base")
    return checkout


@pytest.fixture(name="run_step")
def _run_step(workflow, repository, tmp_path, run_command):
    """Run the workflow scripts in the same disposable checkout."""

    def run(job, step_id):
        step = next(
            step
            for step in workflow["jobs"][job]["steps"]
            if step.get("id") == step_id
        )
        shell = (
            [sys.executable, "-c"]
            if step.get("shell") == "python"
            else ["bash", "-eo", "pipefail", "-c"]
        )
        return run_command(
            [*shell, step["run"]],
            cwd=repository,
            env={
                "PATH": os.environ["PATH"],
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
                "RUNNER_TEMP": str(tmp_path),
                "GITHUB_OUTPUT": str(tmp_path / "output"),
                **workflow["env"],
            },
            timeout=30,
        )

    return run


@pytest.fixture(name="publish")
def _publish(repository, git, tmp_path, run_step):
    """Export the real patch, return to a clean checkout and apply it."""

    def apply():
        run_step("refresh", "patch").check_returncode()
        assert (tmp_path / "output").read_text() == "changed=true\n"
        patch = tmp_path / "dependencies.patch"
        artifact = tmp_path / "dependency-artifact"
        artifact.mkdir()
        patch.rename(artifact / patch.name)
        git(
            repository,
            "restore",
            "--source=HEAD",
            "--staged",
            "--worktree",
            "--",
            ".",
        )
        return run_step("publish", "apply")

    return apply


def test_non_ci_dependency_changes_are_applied_as_data(repository, publish):
    contents = "updated $(touch unexpected-execution)\n"
    names = [name for name in DEPENDENCY_FILES if name not in CI_FILES]
    for name in names:
        (repository / name).write_text(contents, encoding="utf-8")

    result = publish()

    assert result.returncode == 0, result.stderr
    for name in names:
        assert (repository / name).read_text() == contents, name
    assert not (repository / "unexpected-execution").exists()


def test_existing_action_and_annotated_bootstrap_pins_can_update(
    repository, publish
):
    for name, original in CI_FILES.items():
        (repository / name).write_text(
            original.replace("1" * 40, "2" * 40).replace("1.2.3", "2.3.4"),
            encoding="utf-8",
        )

    result = publish()

    assert result.returncode == 0, result.stderr
    for name in CI_FILES:
        assert "2" * 40 in (repository / name).read_text()


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        pytest.param(
            ".github/workflows/ansible.yml",
            "on: push",
            "on: pull_request_target",
            id="privileged-trigger",
        ),
        pytest.param(
            ".github/workflows/ansible.yml",
            "contents: read",
            "contents: write",
            id="write-permission",
        ),
        pytest.param(
            ".github/workflows/ansible.yml",
            "actions/checkout@",
            "attacker/checkout@",
            id="action-repository",
        ),
        pytest.param(
            ".github/workflows/ansible.yml",
            "    steps:",
            "    env:\n      KEY: ${{ secrets.PRIVATE_KEY }}\n    steps:",
            id="credential-exposure",
        ),
        pytest.param(
            ".github/actions/setup/action.yml",
            "depName=astral-sh/uv",
            "depName=attacker/uv",
            id="bootstrap-repository",
        ),
        pytest.param(
            ".github/actions/setup/action.yml",
            'version: "1.2.3"',
            'version: "${{ secrets.PRIVATE_KEY }}"',
            id="bootstrap-expression",
        ),
    ],
)
def test_ci_behavior_changes_are_rejected(repository, publish, name, old, new):
    (repository / name).write_text(
        CI_FILES[name].replace(old, new), encoding="utf-8"
    )

    result = publish()

    assert result.returncode != 0
    assert "CI changes must only update" in result.stderr


def test_the_publisher_accepts_the_pins_that_the_updater_writes(
    repository, publish, git, repo_root, monkeypatch
):
    tools = ".github/actions/setup/action.yml"
    for name in ("Taskfile.yml", tools):
        shutil.copyfile(repo_root / name, repository / name)
    git(repository, "commit", "--quiet", "--all", "--message", "real pins")
    for name, value in {
        "validate_github_authentication": "token",
        "_resolve_repository_pins": update_dependencies.RepositoryPins(
            "99.0.0", "99.0.0", "v5.99.0", "slim-v99.0.0"
        ),
        "_latest_github_release": "v99.0.0",
    }.items():
        monkeypatch.setattr(
            update_dependencies, name, lambda *_, value=value: value
        )
    update_dependencies.update_repository_pins(repository)

    result = publish()

    assert result.returncode == 0, result.stderr
    updated = (repository / tools).read_text()
    assert updated.count('"99.0.0"') == updated.count("# renovate:") > 0
    assert "slim-v99.0.0" in (repository / "Taskfile.yml").read_text()


@pytest.mark.parametrize("unexpected", ["README.md", "pyproject.toml"])
def test_mixed_patch_is_rejected_before_any_file_is_applied(
    repository, publish, git, unexpected
):
    for name in ("uv.lock", unexpected):
        (repository / name).write_text("unexpected\n", encoding="utf-8")

    result = publish()

    assert result.returncode != 0
    assert "outside tracked dependency paths" in result.stderr
    assert unexpected in result.stderr
    assert not git(repository, "status", "--porcelain")
    assert (repository / "uv.lock").read_text() == "original\n"


def test_new_files_are_rejected_even_inside_dependency_directories(
    repository, publish, git
):
    path = repository / ".github/workflows/injected.yml"
    path.write_text("unexpected\n", encoding="utf-8")
    git(repository, "add", "--intent-to-add", str(path))

    result = publish()

    assert result.returncode != 0
    assert "outside tracked dependency paths" in result.stderr
    assert not path.exists()


@pytest.mark.parametrize("mode", ["deleted", "symlink", "executable"])
def test_dependencies_must_remain_regular_nonexecutable_files(
    repository, publish, mode
):
    path = repository / "uv.lock"
    if mode == "executable":
        path.chmod(0o755)
    else:
        path.unlink()
        if mode == "symlink":
            path.symlink_to("README.md")

    result = publish()

    assert result.returncode != 0
    assert "must remain regular" in result.stderr


@pytest.fixture(name="summary")
def _summary(run_step, tmp_path, git, repository):
    def generate():
        git(repository, "add", ".")
        run_step("publish", "summary").check_returncode()
        return (tmp_path / "output").read_bytes().decode()

    return generate


@pytest.mark.parametrize(
    ("changed", "follow_ups"),
    [
        ("uv.lock", set()),
        (
            "dotfiles/.local/share/codex-cli/locked/package-lock.json",
            {"codex:install", "docs/privacy-policy-surfaces.md"},
        ),
        (
            "dotfiles/.local/share/codex-mcp/context7/package-lock.json",
            {"codex:install"},
        ),
    ],
)
def test_weekly_summary_asks_for_the_work_that_a_codex_update_needs(
    repository, summary, changed, follow_ups
):
    (repository / changed).write_text("refreshed\n", encoding="utf-8")
    text = summary()
    assert {
        name
        for name in ("codex:install", "docs/privacy-policy-surfaces.md")
        if name in text
    } == follow_ups


def test_weekly_summary_names_each_dependency_inside_one_fence(
    repository, summary, git
):
    lock, tools = "uv.lock", ".github/actions/setup/action.yml"
    packages = '[[package]]\nname = "{}"\nversion = "{}"\n\n'
    kept = packages.format("kept", "1")
    (repository / lock).write_text(kept + packages.format("gone", "2"))
    git(repository, "add", lock)
    git(repository, "commit", "--quiet", "--message", "packages")

    (repository / lock).write_text(kept)
    updated = CI_FILES[tools].replace("1.2.3", "1.3.0")
    (repository / tools).write_text(updated)
    # A carriage return ends a Markdown line too, so it could close the fence.
    (repository / "Taskfile.yml").write_bytes(b"  original\r````\r@someone\n")
    lines = summary().splitlines()
    assert lines.index('-name = "gone"') + 1 == lines.index('-version = "2"')
    assert (
        "depName=astral-sh/uv"
        in lines[lines.index('-        version: "1.2.3"') - 1]
    )
    assert [line for line in lines if line.startswith("````")] == [
        "````diff",
        "````",
    ]
