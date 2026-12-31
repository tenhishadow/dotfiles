"""Check the installed npm tree against the repository and npm lockfiles."""

import json
import subprocess
import sys
from pathlib import Path


def _versions(path: Path) -> dict[str, str]:
    try:
        packages = json.loads(path.read_text(encoding="utf-8"))["packages"]
        versions = {
            key: value["version"] for key, value in packages.items() if key
        }
        if not versions or not all(
            isinstance(v, str) and v for v in versions.values()
        ):
            raise ValueError("Missing package versions")
        return versions
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(
            f"Missing or invalid {path.parent.name}/{path.name}, "
            "run go-task codex:install."
        ) from error


def check_install(directory: Path) -> None:
    """Check completeness with npm and exact indirect versions with its lock."""
    modules = directory / "node_modules"
    if not modules.is_dir():
        return
    installed = _versions(modules / ".package-lock.json")
    expected = _versions(directory / "package-lock.json")
    # Platform-specific optional packages need not be installed.
    try:
        result = subprocess.run(
            ["npm", "ls", "--all", "--logs-max=0", "--no-update-notifier"],
            cwd=directory,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError as error:
        raise SystemExit(f"Cannot run npm ls: {error.strerror}") from error
    if result.returncode or not installed.items() <= expected.items():
        raise SystemExit(
            f"Installed {directory.name} packages differ from the linked "
            "manifests, run go-task codex:install."
        )


if __name__ == "__main__":
    for package in sys.argv[1:]:
        check_install(Path.home() / ".local/share" / package)
