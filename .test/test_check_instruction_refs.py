"""Regression tests for instruction discovery and provider references."""

import re
import shutil
import sys
from pathlib import Path, PurePosixPath

import pytest
import yaml

import check_instruction_refs
import gen_agents_map

# The required and optional keys of the Agent Skills format. A key that only
# one provider reads needs a visible decision here.
SKILL_KEYS = {
    "allowed-tools",
    "compatibility",
    "description",
    "license",
    "metadata",
    "name",
}


def _write(
    root: Path, relative: str, content: str = "# Instructions\n"
) -> Path:
    """Create a source file and any required fixture directories."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.mark.parametrize("prefix", [".agents", ".claude", ".github", ".test"])
def test_hidden_repository_paths_are_checked(tmp_path: Path, prefix):
    ref = f"{prefix}/missing.md"
    assert check_instruction_refs.check_paths(tmp_path, f"`{ref}`")
    _write(tmp_path, ref)
    assert not check_instruction_refs.check_paths(tmp_path, f"[guide]({ref})")


@pytest.mark.parametrize(
    ("text", "unknown"),
    [
        ("Run `go-task verify`, or `go-task` alone.", []),
        ("sudo pacman -Syu --needed git go-task uv", []),
        ("Run `go-task gone` first.", ["gone"]),
        ("    $ go-task gone:task -- -q", ["gone:task"]),
    ],
    ids=["known", "package-list", "inline", "prompt"],
)
def test_command_references_must_name_a_task(tmp_path: Path, text, unknown):
    _write(
        tmp_path,
        "Taskfile.yml",
        "tasks:\n  default:\n    cmd: x\n  verify:\n    cmd: x\n",
    )
    tasks = check_instruction_refs.taskfile_task_names(tmp_path)
    assert check_instruction_refs.check_go_tasks(text, tasks) == [
        f"unknown go-task target: go-task {name}" for name in unknown
    ]


def test_repository_globs_and_external_paths(tmp_path: Path):
    _write(tmp_path, ".agents/skills/example/SKILL.md")
    text = (
        "Read `.agents/skills/*/SKILL.md`; ignore `/etc/missing.conf`, "
        "`~/.codex/config.toml`, and "
        "[upstream](https://example.com/missing.md)."
    )
    assert not check_instruction_refs.check_paths(tmp_path, text)


@pytest.mark.parametrize(
    ("reference", "optional"),
    [
        (".test/nvim/.cache", True),
        (".test/system/local.env", True),
        (".test/nvim/.cache-missing", False),
        (".test/nvim/smoke.lua", False),
        (".test/system/local.env.example", False),
        (".test/generated/missing.py", False),
        (".test/nvim/.cache/missing.md", False),
    ],
)
def test_optional_runtime_paths_do_not_hide_missing_sources(
    tmp_path: Path, reference, optional
):
    _write(
        tmp_path,
        ".gitignore",
        ".test/nvim/.cache/\n.test/system/local.env\n.test/generated/*\n",
    )
    errors = check_instruction_refs.check_paths(tmp_path, f"`{reference}`")
    assert bool(errors) is not optional


def test_current_instructions_resolve_in_a_clean_source_export(
    run_command, tmp_path: Path, repo_root: Path
):
    files = run_command(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=repo_root,
        check=True,
    ).stdout
    for name in sorted(set(files.split("\0")) - {""}):
        source = repo_root / name
        # Deleted tracked files are absent from the current publication set.
        if not source.exists() and not source.is_symlink():
            continue
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination, follow_symlinks=False)
    assert not (tmp_path / ".test/nvim/.cache").exists()
    assert not (tmp_path / ".test/system/local.env").exists()
    result = run_command(
        [sys.executable, str(tmp_path / ".test/check_instruction_refs.py")],
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_managed_skills_are_scanned_but_generated_workspaces_are_not(
    tmp_path: Path,
):
    managed = _write(tmp_path, "dotfiles/.agents/skills/example/SKILL.md")
    _write(tmp_path, ".test/nvim/.config/nvim/AGENTS.md")
    _write(tmp_path, ".venv/AGENTS.md")
    assert check_instruction_refs.doc_files(tmp_path) == [managed]


def test_ignored_notes_are_not_instruction_documents(git, tmp_path: Path):
    git(tmp_path, "init", "--quiet")
    _write(tmp_path, ".gitignore", "docs/audits/\n")
    _write(tmp_path, "docs/audits/note.md", "`.test/missing.py`\n")
    _write(tmp_path, "docs/audits/AGENTS.md")
    _write(
        tmp_path,
        ".git/info/exclude",
        ".agents/skills/private/\n.github/instructions/private.*\n",
    )
    _write(tmp_path, ".agents/skills/private/SKILL.md")
    _write(tmp_path, ".github/instructions/private.instructions.md")
    assert not check_instruction_refs.check_provider_adapters(tmp_path)
    draft = _write(tmp_path, "docs/draft.md")
    nested = _write(tmp_path, "roles/AGENTS.md")
    assert check_instruction_refs.doc_files(tmp_path) == [draft, nested]
    assert gen_agents_map.nested_agents(tmp_path) == ["roles/AGENTS.md"]
    _write(tmp_path, ".agents/skills/visible/SKILL.md")
    assert len(check_instruction_refs.check_provider_adapters(tmp_path)) == 1


def test_native_imports_resolve_relative_to_the_adapter(tmp_path: Path):
    _write(tmp_path, "CLAUDE.md", "@AGENTS.md\n")
    _write(tmp_path, "GEMINI.md", "@./AGENTS.md\n")
    assert len(check_instruction_refs.check_provider_adapters(tmp_path)) == 2
    _write(tmp_path, "AGENTS.md")
    assert not check_instruction_refs.check_provider_adapters(tmp_path)


@pytest.mark.parametrize(
    "target",
    [
        None,
        "../../.agents/skills/missing",
        "../../.agents/skills",
        "../../.agents/skills/example",
    ],
    ids=["missing-alias", "missing-target", "wrong-directory", "canonical"],
)
def test_claude_skill_links_must_resolve_to_the_canonical_skill(
    tmp_path: Path, target
):
    _write(tmp_path, ".agents/skills/example/SKILL.md")
    alias = tmp_path / ".claude/skills/example"
    alias.parent.mkdir(parents=True)
    if target is not None:
        alias.symlink_to(target)
    errors = check_instruction_refs.check_provider_adapters(tmp_path)
    assert bool(errors) == (target != "../../.agents/skills/example")


def _front_matter(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---\n")[1])


def _skill_problems(manifest: Path) -> list[str]:
    """Name each rule of the Agent Skills format that a manifest breaks."""
    meta = _front_matter(manifest)
    name = str(meta.get("name", ""))
    metadata = meta.get("metadata", {})
    description = meta.get("description")
    broken = {
        "name": not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name)
        or len(name) > 64,
        "directory": name != manifest.parent.name,
        "description": not isinstance(description, str)
        or not description.strip()
        or len(description) > 1024,
        "keys": not meta.keys() <= SKILL_KEYS,
        "metadata": not all(isinstance(v, str) for v in metadata.values()),
    }
    return [rule for rule, is_broken in broken.items() if is_broken]


def test_skills_follow_the_agent_skills_format(repo_root: Path):
    manifests = [
        path
        for path in check_instruction_refs.doc_files(repo_root)
        if path.name == "SKILL.md"
    ]
    assert manifests
    assert not {
        m.parent.name: p for m in manifests if (p := _skill_problems(m))
    }


@pytest.mark.parametrize(
    ("front", "problems"),
    [
        ("name: example\ndescription: x\n", []),
        ("name: other\ndescription: x\n", ["directory"]),
        ("name: Example\ndescription: x\n", ["name", "directory"]),
        ("name: example\n", ["description"]),
        ("name: example\ndescription: x\nmodel: y\n", ["keys"]),
        ("name: example\ndescription:\n", ["description"]),
        ("name: example\ndescription: '  '\n", ["description"]),
        ("name: example\ndescription: 123\n", ["description"]),
        ("name: example\ndescription: " + "x" * 1025 + "\n", ["description"]),
        ("name: example\ndescription: >-\n  Use this\n  skill.\n", []),
        (
            "name: example\ndescription: x\nmetadata: {version: 1}\n",
            ["metadata"],
        ),
    ],
)
def test_malformed_skill_front_matter_is_reported(
    tmp_path: Path, front, problems
):
    manifest = _write(
        tmp_path, "example/SKILL.md", f"---\n{front}---\n# Example\n"
    )
    assert _skill_problems(manifest) == problems


def _dead_scopes(scopes, tracked):
    return {
        scope
        for scope in scopes
        if not any(PurePosixPath(name).full_match(scope) for name in tracked)
    }


def test_review_scopes_match_tracked_files(git, repo_root: Path):
    tracked = git(repo_root, "ls-files").splitlines()
    scopes = set()
    for path in check_instruction_refs.doc_files(repo_root):
        if not path.name.endswith(".instructions.md"):
            continue
        meta = _front_matter(path)
        assert meta.keys() <= {"applyTo", "excludeAgent"}, path.name
        scopes.update(meta["applyTo"].split(","))
    assert {".github/**/*.yml", ".github/**/*.yaml"} <= scopes
    # The second spelling is supported even when only .yml files exist.
    assert _dead_scopes(scopes, tracked) <= {".github/**/*.yaml"}


def test_review_scopes_recognize_both_yaml_suffixes():
    scopes = {".github/**/*.yml", ".github/**/*.yaml", ".github/**/*.ymal"}
    files = [".github/workflows/test.yml", ".github/fixture.yaml"]
    assert _dead_scopes(scopes, files) == {".github/**/*.ymal"}
