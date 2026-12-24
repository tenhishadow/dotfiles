"""Release Please finds its base release through these committed versions."""

import json
import os
import re
import tomllib

import pytest


def test_committed_release_versions_agree(repo_root):
    # `uv sync --locked` already rejects a uv.lock entry that differs from
    # pyproject.toml, before this suite can start.
    manifest = (repo_root / ".release-please-manifest.json").read_text()
    project = (repo_root / "pyproject.toml").read_text()
    changelog = (repo_root / "CHANGELOG.md").read_text()
    versions = {
        ".release-please-manifest.json": json.loads(manifest)["."],
        "pyproject.toml": tomllib.loads(project)["project"]["version"],
        "CHANGELOG.md": re.search(r"^## \[([^\]]+)", changelog, re.M)[1],
    }
    assert len(set(versions.values())) == 1, versions


@pytest.mark.parametrize(
    "release",
    [("v1.2.3", "false", 0), ("v1.2.3", "true", 1), ("v1.2.2", "false", 1)],
    ids=["published", "draft", "missing"],
)
def test_release_run_fails_while_the_committed_version_is_unpublished(
    tmp_path, github_yaml, write_script, run_command, release
):
    tag, draft, status = release
    workflow = github_yaml("workflows/release.yml")
    script = workflow["jobs"]["release-please"]["steps"][-1]["run"]
    (tmp_path / ".release-please-manifest.json").write_text('{".": "1.2.3"}')
    # The check may only look up a release.
    call = f"release view {tag} --json isDraft --jq .isDraft"
    write_script(
        tmp_path / "gh", f'#!/bin/sh\n[ "$*" = "{call}" ] && echo {draft}\n'
    )
    result = run_command(
        ["bash", "-eo", "pipefail", "-c", script],
        cwd=tmp_path,
        env={"PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"},
    )
    assert result.returncode == status, result.stderr
