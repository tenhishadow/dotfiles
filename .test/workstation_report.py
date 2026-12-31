"""Read-only workstation reports for dotfiles adoption and review."""

# pylint: disable=missing-function-docstring

from __future__ import annotations

import argparse
import getpass
import grp
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Tools and the read-only Taskfile check of each group.
DOCTOR_GROUPS = {
    "User Install": (("uv", "git"), "deps-os"),
    "Repository Validation": (
        ("node", "npm", "stylua", "nvim"),
        "deps-renovate",
    ),
    "System Layers": ((), "deps-os-system"),
    "Agent Tools": (
        ("codex", "codex-context7-mcp", "codex-playwright-mcp"),
        "deps-codex",
    ),
}
DOCTOR_HOST_TOOLS = (
    ("docker", ("--version",)),
    ("crontab", ("-V",)),
    ("systemctl", ("--version",)),
)
DOCTOR_MANAGED_USER_TOOLS = (
    ("gemini", ("--version",)),
    ("k9s", ("version", "--short")),
    ("delta", ("--version",)),
    ("terraform", ("version",)),
    ("bat", ("--version",)),
    ("rg", ("--version",)),
    ("btop", ("--version",)),
    ("direnv", ("version",)),
    ("yarn", ("--version",)),
    ("pip", ("--version",)),
    ("mcp-grafana", ("--version",)),
)

# The dotfiles role decides each action; riskier actions come first.
PLAN_ACTIONS = {
    "conflict": "not managed here, apply stops before the first change",
    "adopt": "moved to *.before-dotfiles, then replaced",
    "migrate": "repository link replaced by a local copy",
    "remove": "stale repository link or cron entry",
    "update": "repository link pointed at its current payload",
    "create": "missing, will be added",
    "keep": "leave existing paths unchanged",
}

# Managed paths owned by the Ansible roles. They are duplicated here on purpose
# to keep this report dependency-light (stdlib only). check_managed_paths.py
# compares them with the role defaults that managed_paths.yml names, so a
# changed default that is not mirrored here fails go-task verify.
SYSTEM_MANAGED_PATHS = [
    "/etc/pacman.conf",
    "/etc/xdg/reflector/reflector.conf",
    "/etc/locale.gen",
    "/etc/locale.conf",
    "/etc/vconsole.conf",
    "/etc/motd",
    "/etc/issue",
    "/etc/sysctl.d/999-ansible.conf",
    "/etc/security/limits.d/10-dotfiles.conf",
    "/etc/modprobe.d/99-dotfiles-camera.conf",
    "/etc/modprobe.d/99-dotfiles-overlay.conf",
    "/etc/docker/daemon.json",
    "/etc/systemd/journald.conf.d/10-dotfiles.conf",
    "/etc/systemd/timesyncd.conf.d/10-dotfiles.conf",
    "/etc/chrony.conf",
    "/etc/ssh/sshd_config.d/20-dotfiles.conf",
    "/etc/tuned/ppd.conf",
    "/etc/tuned/profiles/workstation-performance/tuned.conf",
]
BROWSER_POLICY_PATHS = [
    "/etc/brave/policies/managed/10-dotfiles-managed.json",
    "/etc/chromium/policies/managed/10-dotfiles-managed.json",
    "/etc/firefox/policies/policies.json",
    "/etc/thunderbird/policies/policies.json",
    "/etc/vscode/policy.json",
]


def run_check(command: list[str], timeout: int = 5) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    ok = result.returncode == 0
    # A failed command explains itself on stderr. In GitHub Actions a failed
    # Task also prints an annotation on stdout.
    streams = (result.stdout, result.stderr)
    first, second = streams if ok else reversed(streams)
    return ok, (first or second).strip()


def section(title: str) -> None:
    print(f"\n== {title} ==")


def status(path: Path) -> str:
    if path.exists():
        return "exists"
    if path.is_symlink():
        return "broken symlink"
    return "missing"


def read_os_release() -> dict[str, str]:
    values: dict[str, str] = {}
    os_release = Path("/etc/os-release")
    if not os_release.is_file():
        return values
    for line in os_release.read_text(
        encoding="utf-8", errors="replace"
    ).splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value.strip().strip('"')
    return values


def tool_version_status(
    command: str, args: tuple[str, ...] | list[str] | None = None
) -> tuple[bool, str]:
    path = shutil.which(command)
    if not path:
        return False, f"{command}: path=missing; version=unavailable"
    resolved_path = str(Path(path).resolve())
    ok, output = run_check([path, *(args or ("--version",))], timeout=3)
    if ok and output:
        first_line = ANSI_RE.sub("", output.splitlines()[0])
        return True, f"{command}: path={resolved_path}; version={first_line}"
    if output:
        first_line = ANSI_RE.sub("", output.splitlines()[0])
        return (
            False,
            f"{command}: path={resolved_path}; "
            f"version=unavailable ({first_line})",
        )
    return False, f"{command}: path={resolved_path}; version=unavailable"


def tool_version_line(
    command: str, args: tuple[str, ...] | list[str] | None = None
) -> str:
    return tool_version_status(command, args)[1]


def print_tool_group(
    tools: tuple[tuple[str, tuple[str, ...]], ...],
) -> list[str]:
    unavailable: list[str] = []
    for command, args in tools:
        available, line = tool_version_status(command, args)
        print(line)
        if not available:
            unavailable.append(command)
    return unavailable


def print_doctor(task_exe: str) -> dict[str, list[str]]:
    """Print the host report; return what each group still needs."""
    os_release = read_os_release()
    section("Host")
    print(f"os: {os_release.get('PRETTY_NAME', 'unknown')}")
    print(f"user: {getpass.getuser()}")
    print(f"home: {Path.home()}")
    print(tool_version_line(task_exe))

    missing = {}
    for title, (tools, check) in DOCTOR_GROUPS.items():
        section(title)
        missing[title] = print_tool_group(
            tuple((tool, ("--version",)) for tool in tools)
        )
        ok, detail = run_check(
            [task_exe, "--silent", "--dir", str(ROOT), check], timeout=30
        )
        print(f"{check}: {'passed' if ok else detail}")
        if not ok:
            missing[title].append(detail.partition("\n")[0])

    section("Optional Host Tools")
    print_tool_group(DOCTOR_HOST_TOOLS)

    section("Managed User Tools")
    print_tool_group(DOCTOR_MANAGED_USER_TOOLS)

    docker_ok, docker_output = run_check(["docker", "info"])
    print(f"docker daemon: {'available' if docker_ok else 'unavailable'}")
    if not docker_ok and docker_output:
        print(f"docker daemon detail: {docker_output.splitlines()[0]}")

    systemctl_path = shutil.which("systemctl")
    systemd_ok = Path("/run/systemd/system").is_dir()
    systemd_state = (
        "available" if systemctl_path and systemd_ok else "unavailable"
    )
    print(f"systemd runtime: {systemd_state}")

    section("Result")
    for title, items in missing.items():
        print(f"{title}: {', '.join(items) or 'ready'}")
    return missing


def print_dotfiles_plan(path: Path) -> int:
    """Print the plan written by the role; return the number of conflicts."""
    entries = json.loads(path.read_text(encoding="utf-8"))
    groups = {action: [] for action in PLAN_ACTIONS}
    for entry in entries:
        groups[entry["action"]].append(entry)
    print(", ".join(f"{len(group)} {name}" for name, group in groups.items()))
    for action, group in groups.items():
        if group:
            section(f"{action.capitalize()}: {PLAN_ACTIONS[action]}")
        for entry in group:
            print(f"{entry['path']} ({entry['found']})")
    return len(groups["conflict"])


def print_system_report() -> None:
    section("Managed System Paths")
    print("role default paths; inventory overrides are not shown")
    for path in SYSTEM_MANAGED_PATHS:
        print(f"{path}: {status(Path(path))}")

    section("Docker Group")
    user = getpass.getuser()
    groups = {group.gr_name for group in grp.getgrall() if user in group.gr_mem}
    try:
        primary_group = grp.getgrgid(pwd.getpwnam(user).pw_gid).gr_name
        groups.add(primary_group)
    except KeyError:
        pass
    print(
        "docker group membership: "
        + ("present" if "docker" in groups else "absent")
    )
    print("docker group grants root-equivalent access to the Docker daemon.")

    section("SSHD Include")
    sshd_config = Path("/etc/ssh/sshd_config")
    if not sshd_config.is_file():
        print("/etc/ssh/sshd_config: missing")
        return
    if not os.access(sshd_config, os.R_OK):
        print("/etc/ssh/sshd_config: not readable")
        return
    include_seen = any(
        line.strip() == "Include /etc/ssh/sshd_config.d/*.conf"
        for line in sshd_config.read_text(
            encoding="utf-8", errors="replace"
        ).splitlines()
    )
    print(
        "Include /etc/ssh/sshd_config.d/*.conf: "
        + ("present" if include_seen else "missing")
    )


def print_browser_policies_report() -> None:
    policy_apps = (
        ("brave", ["--version"]),
        ("chromium", ["--version"]),
        ("firefox", ["--version"]),
        ("thunderbird", ["--version"]),
        ("code", ["--version"]),
    )

    section("Policy App Versions")
    print("read-only report; missing tools are reported without failing")
    for command, args in policy_apps:
        print(tool_version_line(command, args))

    section("Expected Managed Policy Files")
    print("role default paths; inventory overrides are not shown")
    expected = [Path(path) for path in BROWSER_POLICY_PATHS]
    for path in expected:
        print(f"{path}: {status(path)}")

    section("Other files in Chromium-family managed directories")
    for directory in sorted(
        {p.parent for p in expected if p.parent.name == "managed"}
    ):
        try:
            for path in sorted(directory.iterdir()):
                if path not in expected and (
                    path.is_symlink() or path.is_file()
                ):
                    print(f"  {path}")
        except FileNotFoundError:
            continue
        except OSError as error:
            print(f"  Cannot inspect {directory}: {error.strerror}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "report",
        choices=(
            "doctor",
            "dotfiles-plan",
            "system-report",
            "browser-policies-report",
        ),
    )
    parser.add_argument(
        "--plan",
        type=Path,
        help="plan file for dotfiles-plan; go-task dotfiles:plan supplies it",
    )
    parser.add_argument(
        "--task-exe",
        default="go-task",
        help="Go Task binary for doctor; go-task doctor passes its own",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="fail on any doctor group that is not ready, not only the user "
        "install, or on a dotfiles-plan conflict",
    )
    args = parser.parse_args()

    if args.report == "doctor":
        missing = print_doctor(args.task_exe)
        required = missing if args.strict else ("User Install",)
        failed = [title for title in required if missing[title]]
        if failed:
            print(f"not ready: {', '.join(failed)}", file=sys.stderr)
            return 1
    elif args.report == "dotfiles-plan":
        if args.plan is None:
            parser.error("dotfiles-plan needs --plan")
        if print_dotfiles_plan(args.plan) and args.strict:
            return 1
    elif args.report == "system-report":
        print_system_report()
    elif args.report == "browser-policies-report":
        print_browser_policies_report()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
