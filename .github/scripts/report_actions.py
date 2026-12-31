"""Run a read-only Renovate report and require both CI bootstrap pins."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def check_extraction(log: Path) -> None:
    """Check extracted names even when no newer releases were found."""
    if not log.is_file():
        raise SystemExit("Renovate did not write the dependency report")
    for number, line in enumerate(
        log.read_text(encoding="utf-8").splitlines(), 1
    ):
        try:
            event = json.loads(line)
            if event.get("msg") != "packageFiles with updates":
                continue
            config = event["config"]
            if not any(
                item["deps"] for item in config.get("github-actions", [])
            ):
                raise SystemExit("Renovate extracted no GitHub Actions")
            bootstrap = {
                dep["depName"]
                for item in config.get("regex", [])
                if item["packageFile"] == ".github/actions/setup/action.yml"
                for dep in item["deps"]
            }
        except (
            json.JSONDecodeError,
            KeyError,
            TypeError,
            AttributeError,
        ) as error:
            raise SystemExit(
                f"Invalid Renovate log entry at line {number}: {error}"
            ) from error
        missing = {"astral-sh/uv", "go-task/task"} - bootstrap
        if missing:
            raise SystemExit(
                "Missing bootstrap pins: " + ", ".join(sorted(missing))
            )
        return
    raise SystemExit("Renovate did not report extracted dependencies")


def main() -> int:
    """Give the local manager a stable snapshot of publishable CI inputs."""
    paths = subprocess.check_output(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            ".github/actions",
            ".github/workflows",
        ],
        text=True,
    )
    # The local platform can return partial Git listings. In a source export
    # Renovate uses its filesystem walker instead. Keep ignored inputs out.
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        shutil.copyfile("renovate.json", root / "renovate.json")
        for name in paths.split("\0"):
            path = Path(name)
            if path.suffix not in {".yml", ".yaml"} or not path.is_file():
                continue
            if path.is_symlink():
                raise SystemExit(f"Unexpected workflow symlink: {path}")
            (root / path.parent).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, root / path)
        log = root / "report.jsonl"
        result = subprocess.run(
            sys.argv[1:],
            cwd=root,
            env=os.environ
            | {
                "RENOVATE_LOG_FILE": log.name,
                "RENOVATE_LOG_FILE_LEVEL": "debug",
                "RENOVATE_LOG_FILE_FORMAT": "json",
            },
            check=False,
        )
        if result.returncode:
            return result.returncode
        check_extraction(log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
