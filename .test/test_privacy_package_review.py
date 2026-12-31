"""The privacy package review covers the system package manifest exactly."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import yaml

MANIFEST = "roles/system/vars/archlinux-packages.yml"
MANIFEST_VARS = "roles/system/vars/archlinux.yml"
REVIEW = "docs/privacy-package-review.md"
TEMPLATE = re.compile(r"^\{\{\s*(\w+)\s*\}\}$")
NETWORK_CLASSES = {"none", "on request", "background", "functional"}
CHECK_CODES = {"pkg", "bin", "src", "doc", "run", "test"}


def _manifest_packages(root: Path) -> list[str]:
    entries = yaml.safe_load((root / MANIFEST).read_text(encoding="utf-8"))
    names = yaml.safe_load((root / MANIFEST_VARS).read_text(encoding="utf-8"))
    packages = []
    for entry in entries["system_packages"]:
        match = TEMPLATE.match(entry)
        if match:
            # Only plain variable references are supported; anything else
            # needs a reviewed resolution here.
            entry = names[match.group(1)]
        assert isinstance(entry, str), entry
        assert "{" not in entry, entry
        packages.append(entry)
    return packages


def _review_rows(root: Path) -> list[list[str]]:
    text = (root / REVIEW).read_text(encoding="utf-8")
    section = text.split("\n## Packages\n", 1)[1].split("\n## ", 1)[0]
    return [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in section.splitlines()
        if line.startswith("| `")
    ]


def test_manifest_templates_resolve_to_package_names(repo_root: Path):
    packages = _manifest_packages(repo_root)
    assert {"cronie", "nodejs-lts-krypton"} <= set(packages)


def test_manifest_has_the_markdown_linter_that_the_editor_runs(
    repo_root: Path,
):
    """The Neovim smoke test only skips when this tool is missing."""
    languages = repo_root / "dotfiles/.config/nvim/lua/config/languages.lua"
    assert 'markdown = { "markdownlint-cli2" }' in languages.read_text()
    assert "markdownlint-cli2" in _manifest_packages(repo_root)


def test_review_lists_each_manifest_package_once(repo_root: Path):
    manifest = _manifest_packages(repo_root)
    reviewed = [row[0].strip("`") for row in _review_rows(repo_root)]
    assert not [n for n, c in Counter(manifest).items() if c > 1]
    assert not [n for n, c in Counter(reviewed).items() if c > 1]
    assert sorted(reviewed) == sorted(manifest)


def test_review_rows_use_the_legend(repo_root: Path):
    for row in _review_rows(repo_root):
        assert len(row) == 7, row
        name, _version, _repo, network, control, check, residual = row
        assert network in NETWORK_CLASSES, name
        assert {code.strip() for code in check.split(",")} <= CHECK_CODES, name
        assert re.match(
            r"^(?:managed:|system layer:|manual:|none\b|not needed\b)", control
        ), name
        assert residual, name
