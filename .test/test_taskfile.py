"""Exercise Task command boundaries with isolated recorder executables."""

import functools
import json
import os
import re
import shutil
from pathlib import Path

import pytest
import yaml

TASK_BINARY = shutil.which("go-task") or shutil.which("task")
RECORDER = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

name = Path(sys.argv[0]).name
record = {
    "tool": name,
    "args": sys.argv[1:],
    "cwd": os.getcwd(),
    "env": {key: os.environ.get(key) for key in (
        "HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
        "XDG_CACHE_HOME", "GOENV", "NVIM_USE_MASON", "NVIM_TS_INSTALL",
        "NVIM_APPNAME", "NVIM_DOTFILES_DISABLE_PLUGINS", "SKIP"
    )},
}
with open(os.environ["TASK_TEST_LOG"], "a", encoding="utf-8") as stream:
    stream.write(json.dumps(record) + "\\n")
if name == "git" and "ls-files" in sys.argv:
    sys.stdout.write("tracked.md\\0draft note.md\\0")
"""


@pytest.fixture(name="task_repo")
def _task_repo(tmp_path, repo_root, monkeypatch, write_script):
    assert TASK_BINARY, "Install Task to run task boundary tests."
    root = tmp_path / "checkout with spaces"
    for path in (
        "Taskfile.yml",
        ".test/workstation_report.py",
        ".test/check_codex_packages.py",
        ".github/scripts/report_actions.py",
    ):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / path, root / path)
    binary_directory = root / "bin"
    for name in (
        "uv",
        "git",
        "grep",
        "sudo",
        "docker",
        "nvim",
        "node",
        "npx",
        "npm",
        "go",
        "renovate-config-validator",
    ):
        write_script(binary_directory / name, RECORDER)
    for name in (
        "DOTFILES_ENV_FILE",
        "DOTFILES_TEST_ENV_FILE",
        "DOTFILES_PYPI_INDEX_URL",
        "DOTFILES_TEST_PYPI_INDEX_URL",
        "UV_PROJECT_ENVIRONMENT",
        "VIRTUAL_ENV",
    ):
        monkeypatch.delenv(name, raising=False)
    home = root / "home with spaces"
    home.mkdir()
    for name, value in {
        "HOME": str(home),
        "PATH": f"{binary_directory}{os.pathsep}{os.environ['PATH']}",
        "TASK_TEST_LOG": str(root / "calls.jsonl"),
        "UV_NO_SYNC": "false",
        "XDG_CONFIG_HOME": "/outside/config",
        "XDG_DATA_HOME": "/outside/data",
        "XDG_STATE_HOME": "/outside/state",
        "XDG_CACHE_HOME": "/outside/cache",
        "GITHUB_TOKEN": "task-test-placeholder",
        "PINACT_GITHUB_TOKEN": "task-test-placeholder",
    }.items():
        monkeypatch.setenv(name, value)
    scratch = root / "scratch"
    scratch.mkdir()
    monkeypatch.setenv("TMPDIR", str(scratch))
    return root


@pytest.fixture(name="run_task")
def _run_task(task_repo, run_command):
    def run(*arguments, subdirectory=False):
        (task_repo / "calls.jsonl").unlink(missing_ok=True)
        workdir = task_repo / "nested" if subdirectory else task_repo
        workdir.mkdir(exist_ok=True)
        return run_command(
            (TASK_BINARY, "--silent", *arguments),
            cwd=workdir,
            timeout=30,
        )

    return run


@pytest.fixture(name="calls_for")
def _calls_for(task_repo, run_task):
    def calls(*arguments, subdirectory=False):
        completed = run_task(*arguments, subdirectory=subdirectory)
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return _read_calls(task_repo)

    return calls


def _read_calls(root):
    return [
        json.loads(line)
        for line in (root / "calls.jsonl").read_text().splitlines()
    ]


def _uv_calls(calls, *subcommand):
    """Return uv invocations whose subcommand matches, ignoring global flags."""
    matched = []
    for call in calls:
        if call["tool"] != "uv":
            continue
        args = call["args"]
        start = 0
        while start < len(args) and args[start].startswith("-"):
            start += 1
        if tuple(args[start : start + len(subcommand)]) == subcommand:
            matched.append(args)
    return matched


def _nvim_config(root):
    config = root / "dotfiles/.config/nvim"
    (config / "lua/plugins").mkdir(parents=True)
    (config / "init.lua").touch()
    lock = config / "lazy-lock.json"
    lock.write_text('{"original": true}\n', encoding="utf-8")
    return lock


def test_default_applies_only_user_dotfiles_from_checkout_root(
    task_repo, calls_for
):
    calls = calls_for("--", "--tags", "links", subdirectory=True)
    assert _uv_calls(calls, "run", "ansible-playbook") == [
        ["run", "ansible-playbook", "playbook_install.yml", "--tags", "links"]
    ]
    assert all(call["cwd"] == str(task_repo) for call in calls)
    assert not any(call["tool"] == "sudo" for call in calls)


@pytest.mark.parametrize(
    "arguments", [[], ["--skip-tags", "pkg"], ["-t", "sshd"]]
)
def test_all_preserves_order_and_sets_up_dependencies_once(
    calls_for, arguments
):
    calls = calls_for("all", *(["--", *arguments] if arguments else []))
    sync = _uv_calls(calls, "sync")
    assert len(sync) == 1
    assert "--locked" in sync[0]
    assert len(_uv_calls(calls, "run", "ansible-galaxy")) == 1
    assert [
        args[2:] for args in _uv_calls(calls, "run", "ansible-playbook")
    ] == [
        ["playbook_install.yml", *arguments],
        ["playbook_system.yml", "--diff", *arguments],
        ["playbook_browser_policies.yml", *arguments],
    ]


@pytest.mark.parametrize("task", ["all", "system:check", "browser-policies"])
def test_privileged_tasks_reject_an_unsupported_system_first(
    task_repo, run_task, task
):
    (task_repo / "bin/grep").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    completed = run_task(task)
    assert completed.returncode != 0
    assert "support Arch Linux only" in completed.stderr
    assert not (task_repo / "calls.jsonl").exists()


@pytest.mark.parametrize("strict", [False, True])
def test_dotfiles_plan_reports_a_dry_run_and_fails_only_when_strict(
    task_repo, run_task, strict
):
    plan = [
        {"action": action, "path": f"/home/{action}", "found": "file"}
        for action in ("keep", "conflict")
    ]
    (task_repo / "bin/uv").write_text(
        f"{RECORDER}\nfor argument in sys.argv:\n"
        '    name, _, path = argument.partition("=")\n'
        '    if name == "dotfiles_plan_path":\n'
        f"        Path(path).write_text({json.dumps(plan)!r})\n",
        encoding="utf-8",
    )
    completed = run_task(
        "dotfiles:plan", *(["--", "--strict"] if strict else [])
    )
    assert (completed.returncode != 0) is strict, completed.stderr
    lines = completed.stdout.splitlines()
    assert lines[0].startswith("1 conflict, ")
    assert lines.index("/home/conflict (file)") < lines.index(
        "/home/keep (file)"
    )
    commands = _uv_calls(_read_calls(task_repo), "run", "ansible-playbook")
    assert [command[2:6] for command in commands] == [
        ["playbook_install.yml", "--check", "--tags", "plan"]
    ]
    assert not list((task_repo / "scratch").iterdir())


@pytest.fixture(name="task_git")
def _task_git(task_repo, git, monkeypatch):
    """Use real Git when testing the Taskfile's Git behavior."""
    (task_repo / "bin/git").unlink()
    monkeypatch.setenv("LC_ALL", "C")
    git(task_repo, "init", "-q", "-b", "topic")
    return functools.partial(git, task_repo)


@pytest.mark.parametrize(
    "state", ["behind", "moving", "edited", "diverged", "deleted"]
)
def test_update_applies_nothing_but_the_shown_fast_forward(
    task_repo, run_task, task_git, write_script, state
):
    task_git("init", "-q", "--bare", "origin.git")
    task_git("remote", "add", "origin", str(task_repo / "origin.git"))
    live = task_repo / "dotfiles/live"
    live.parent.mkdir()
    taskfile = task_repo / "Taskfile.yml"
    template = taskfile.read_text()
    for text in ("old", "new", "later"):
        live.write_text(text)
        taskfile.write_text(
            template.replace("playbook_install", f"playbook_{text}")
        )
        task_git("add", "dotfiles", "Taskfile.yml")
        task_git("commit", "-qm", text)
    incoming = task_git("rev-parse", "topic~1")
    task_git("push", "-q", "origin", "topic:later", "topic~2:refs/heads/topic")
    task_git("--git-dir=origin.git", "branch", "-f", "topic", "later~1")
    task_git("switch", "-qC", "topic", "topic~2")
    task_git("branch", "--set-upstream-to=origin/topic")

    if state == "moving":
        # Another commit arrives upstream right after the preview.
        binary = shutil.which("git")
        write_script(
            task_repo / "bin/git",
            f'#!/bin/sh\n"{binary}" "$@" || exit\n'
            f'if [ "$2" = diff ]; then "{binary}" --git-dir=origin.git '
            "branch -qf topic later; fi\n",
        )
    elif state == "edited":
        live.write_text("local")
        task_git("config", "merge.autoStash", "true")
    elif state == "diverged":
        task_git("commit", "-q", "--allow-empty", "-m", "local")
    elif state == "deleted":
        task_git("--git-dir=origin.git", "branch", "-qD", "topic")

    before = task_git("rev-parse", "HEAD"), live.read_text()
    completed = run_task("update", "--", "--tags", "links")
    after = task_git("rev-parse", "HEAD"), live.read_text()
    if state in ("behind", "moving"):
        assert completed.returncode == 0, completed.stderr
        assert after == (incoming, "new")
        if state == "moving":
            assert (
                task_git("--git-dir=origin.git", "rev-parse", "topic")
                != incoming
            )
        assert completed.stdout.index("live |") < completed.stdout.index(
            "Updating"
        )
        applied = _uv_calls(_read_calls(task_repo), "run", "ansible-playbook")
        assert [call[2:] for call in applied] == [
            ["playbook_new.yml", "--tags", "links"]
        ]
    else:
        assert completed.returncode != 0
        assert after == before
        assert not (task_repo / "calls.jsonl").exists()


@pytest.mark.parametrize(
    "task", ["dotfiles:check", "system:check", "browser-policies:check"]
)
def test_check_tasks_preserve_flags_and_quoted_cli_arguments(calls_for, task):
    calls = calls_for(task, "--", "--extra-vars", '{"value":"two words"}')
    commands = _uv_calls(calls, "run", "ansible-playbook")
    assert len(commands) == 1
    command = commands[0]
    assert "--check" in command
    assert "--diff" in command
    assert command[command.index("--extra-vars") + 1] == '{"value":"two words"}'


def test_python_sync_respects_the_container_mirror_environment(
    calls_for, monkeypatch
):
    monkeypatch.setenv("UV_NO_SYNC", "true")
    calls = calls_for("all")
    assert not _uv_calls(calls, "sync")


def test_unsupported_node_is_reported_before_long_checks(
    task_repo, run_task, write_script, monkeypatch
):
    for tool in ("node", "npm", "stylua", "nvim"):
        write_script(
            task_repo / "bin" / tool,
            '#!/bin/sh\n[ "$1" = --version ] && echo v24.0.0\n',
        )
    message = r"Renovate \S+ requires Node\.js \S+ Found v24\.0\.0\."
    # Task then adds an error annotation on stdout, which must not replace it.
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    completed = run_task("verify:fast")
    assert completed.returncode != 0
    assert re.search(message, completed.stderr)
    assert not (task_repo / "calls.jsonl").exists()

    # Do not let doctor execute any installed optional tools.
    for name in ("python3", "sh", "id"):
        (task_repo / "bin" / name).symlink_to(shutil.which(name))
    monkeypatch.setenv("PATH", str(task_repo / "bin"))
    # Another unusable tool must not hide the unsupported version.
    (task_repo / "bin/stylua").write_text("#!/bin/sh\nexit 1\n")
    report = run_task("doctor").stdout
    assert re.search(f"\nRepository Validation: stylua, {message}", report)
    # Doctor names these checks itself, so a rename has to reach it.
    for check in ("deps-os", "deps-os-system", "deps-codex"):
        assert f"{check}: passed" in report.splitlines()


def test_codex_install_targets_the_linked_lockfiles(
    task_repo, calls_for, repo_root, write_script
):
    home = task_repo / "home with spaces"
    binary = home / ".local/share/codex-cli/locked/node_modules/.bin/codex"
    write_script(binary, "#!/bin/sh\n")
    calls = calls_for("codex:install")
    inventory = yaml.safe_load(
        (repo_root / "inventory/host_vars/this_host/dotfiles.yml").read_text(
            encoding="utf-8"
        )
    )
    assert {
        call["args"][call["args"].index("--prefix") + 1]
        for call in calls
        if call["tool"] == "npm"
    } == {
        str(
            Path(entry["dest"].replace("{{ dotfiles_home }}", str(home))).parent
        )
        for entry in inventory["dotfiles_mapping"]
        if entry["dest"].endswith("/package-lock.json")
    }


@pytest.mark.skipif(not shutil.which("npm"), reason="npm compares versions")
@pytest.mark.parametrize(
    ("package", "installed", "current"),
    [
        ("codex-mcp/context7", None, True),
        ("codex-mcp/context7", ("1.2.3", "2.0.1"), True),
        ("codex-mcp/context7", ("1.2.0", "2.0.1"), False),
        ("codex-mcp/context7", ("1.2.3", None), False),
        ("codex-mcp/context7", ("1.2.3", "2.0.0"), False),
        ("codex-mcp/playwright", ("1.2.0", "2.0.1"), False),
        ("codex-cli/locked", ("1.2.0", "2.0.1"), False),
    ],
)
def test_codex_packages_must_be_complete_and_match_the_lock(
    task_repo, run_task, package, installed, current
):
    for tool in ("node", "npm"):  # The contract depends on real npm.
        (task_repo / "bin" / tool).unlink(missing_ok=True)

    def write(path, versions, root):
        packages = root | {
            "node_modules/direct": {
                "version": versions[0],
                "dependencies": {"indirect": "^2.0.0"},
                "optionalDependencies": {"platform-only": "1.0.0"},
            },
            "node_modules/indirect": {"version": versions[1] or "2.0.1"},
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"lockfileVersion": 3, "packages": packages})
        )
        return packages

    directory = task_repo / "home with spaces/.local/share" / package
    manifest = {"dependencies": {"direct": "1.2.3"}}
    write(directory / "package-lock.json", ("1.2.3", "2.0.1"), {"": manifest})
    (directory / "package.json").write_text(json.dumps(manifest))
    if installed:
        for path, content in write(
            directory / "node_modules/.package-lock.json", installed, {}
        ).items():
            # Removing a package leaves npm's hidden lock intact.
            if path == "node_modules/indirect" and not installed[1]:
                continue
            (directory / path).mkdir()
            (directory / path / "package.json").write_text(
                json.dumps({"name": Path(path).name} | content)
            )
    completed = run_task("deps-codex")
    assert (completed.returncode == 0) is current, completed.stderr
    assert ("run go-task codex:install" in completed.stderr) is not current


def test_python_sync_without_an_index_keeps_the_locked_project_sync(calls_for):
    calls = calls_for("default")
    assert _uv_calls(calls, "sync")
    assert not _uv_calls(calls, "pip", "sync")


@pytest.mark.parametrize("environment_path", [None, "relative", "absolute"])
def test_python_sync_installs_into_the_project_environment_it_creates(
    task_repo, calls_for, monkeypatch, environment_path
):
    (task_repo / "local.env").write_text(
        "DOTFILES_PYPI_INDEX_URL=https://packages.example/simple/\n",
        encoding="utf-8",
    )
    # An activated unrelated environment must not become the sync target:
    # `uv pip sync` resolves to $VIRTUAL_ENV when no --python is given, which
    # would uninstall that environment's packages and leave .venv empty.
    monkeypatch.setenv("VIRTUAL_ENV", "/outside/foreign-venv")
    project_environment = ".venv"
    if environment_path is not None:
        project_environment = "custom environment"
        if environment_path == "absolute":
            project_environment = str(
                task_repo / "scratch" / project_environment
            )
        monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", project_environment)
    calls = calls_for("default")

    assert not _uv_calls(calls, "sync"), (
        "the locked project sync must be skipped"
    )
    venv = _uv_calls(calls, "venv")[0]
    assert venv[-1] == project_environment

    sync = _uv_calls(calls, "pip", "sync")[0]
    assert sync[sync.index("--python") + 1] == (
        f"{project_environment}/bin/python"
    )
    assert (
        sync[sync.index("--default-index") + 1]
        == "https://packages.example/simple/"
    )
    assert "--require-hashes" in sync


def test_python_sync_reads_an_absolute_environment_file(
    task_repo, calls_for, monkeypatch
):
    # `. "./${candidate}"` turns an absolute path into a relative one, so the
    # file cannot be sourced and dependency setup fails.
    env_file = task_repo / "scratch/elsewhere.env"
    env_file.write_text(
        "DOTFILES_PYPI_INDEX_URL=https://absolute.example/simple/\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DOTFILES_ENV_FILE", str(env_file))
    calls = calls_for("default")

    sync = _uv_calls(calls, "pip", "sync")[0]
    assert (
        sync[sync.index("--default-index") + 1]
        == "https://absolute.example/simple/"
    )


@pytest.mark.parametrize(
    "variable",
    ["DOTFILES_ENV_FILE", "DOTFILES_TEST_ENV_FILE"],
)
@pytest.mark.parametrize("path", ["scratch/missing.env", "scratch"])
def test_invalid_explicit_environment_file_stops_before_any_index(
    task_repo, run_task, monkeypatch, variable, path
):
    task = "default" if variable == "DOTFILES_ENV_FILE" else "test:system"
    monkeypatch.setenv(variable, path)
    completed = run_task(task)
    assert completed.returncode != 0
    assert variable in completed.stderr
    if (task_repo / "calls.jsonl").exists():
        assert [call["args"] for call in _read_calls(task_repo)] == [["info"]]


@pytest.mark.parametrize(
    ("task", "needs_galaxy"),
    [("default", False), ("dotfiles:check", False), ("system:check", True)],
)
def test_only_layers_that_use_collections_install_them(
    calls_for, task, needs_galaxy
):
    calls = calls_for(task)
    assert bool(_uv_calls(calls, "run", "ansible-galaxy")) is needs_galaxy


@pytest.mark.parametrize("failed_command", ["venv", "export", "pip"])
def test_mirror_setup_failure_prevents_install_and_public_fallback(
    task_repo, run_task, failed_command
):
    (task_repo / "local.env").write_text(
        "DOTFILES_PYPI_INDEX_URL=https://packages.example/simple/\n",
        encoding="utf-8",
    )
    (task_repo / "bin/uv").write_text(
        RECORDER
        + f"\nif {failed_command!r} in sys.argv:\n    raise SystemExit(9)\n",
        encoding="utf-8",
    )
    completed = run_task("default")
    assert completed.returncode != 0
    calls = _read_calls(task_repo)
    assert not _uv_calls(calls, "sync")
    assert not _uv_calls(calls, "run")


def test_superlinter_quotes_mounts_and_reuses_the_latest_image_runner(
    task_repo,
    calls_for,
):
    envfile = task_repo / "local.env"
    envfile.write_text("TEST_MIRROR=private\n", encoding="utf-8")
    calls = calls_for("superlinter:latest")
    command = next(call["args"] for call in calls if call["args"][0] == "run")
    assert f"{task_repo}:/tmp/lint" in command
    assert f"{task_repo}/local.env.example:/tmp/lint/local.env:ro" in command
    assert command[-1] == "ghcr.io/super-linter/super-linter:slim-latest"


@pytest.fixture(name="staged")
def _staged(task_repo, run_task, task_git, write_script):
    """Run the container task on a checkout with each kind of pending change."""
    # The task removes its copy on exit, so keep what the container would read.
    write_script(
        task_repo / "bin/docker",
        '#!/bin/sh\nfor argument; do case "${argument}" in *:/.dotfiles:ro) '
        'cp -a "${argument%:/.dotfiles:ro}" "${TASK_TEST_LOG}.tree" ;; '
        "esac; done\n",
    )
    tracked = ("kept", "edited", "deleted")
    (task_repo / "closed").mkdir()
    names = ("secret.env", "two words", "two\nlines", "-rf", "closed/new")
    for name in (*tracked, *names):
        (task_repo / name).write_text("old\n")
    (task_repo / ".gitignore").write_text(
        "secret.env\nbin/\nscratch/\nhome with spaces/\ncalls.jsonl*\n"
    )
    task_git("add", *tracked)
    task_git("commit", "-qm", "fixture")
    (task_repo / "edited").write_text("pending\n")
    (task_repo / "deleted").unlink()
    (task_repo / "link").symlink_to("/nonexistent/target")
    (task_repo / "kept").chmod(0o640)
    return lambda: (run_task("test:system"), task_repo / "calls.jsonl.tree")


def test_container_reads_pending_changes_without_ignored_files(
    task_repo, staged
):
    completed, tree = staged()
    assert completed.returncode == 0, completed.stderr
    seen = {path.name for path in tree.iterdir()}
    assert seen >= {"kept", "edited", "two words", "two\nlines", "link", "-rf"}
    assert not seen & {"deleted", "secret.env", "bin", "scratch"}
    assert (tree / "edited").read_text() == "pending\n"
    assert (tree / "link").readlink() == Path("/nonexistent/target")
    assert (tree / "kept").stat().st_mode & 0o777 == 0o640
    assert not any((task_repo / "scratch").iterdir())


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file")
@pytest.mark.parametrize("name", ["kept", "closed"])
def test_container_never_starts_from_an_incomplete_copy(
    task_repo, staged, name
):
    (task_repo / name).chmod(0)
    completed, tree = staged()
    (task_repo / name).chmod(0o700)
    assert completed.returncode != 0
    assert not tree.exists()
    assert not any((task_repo / "scratch").iterdir())


def test_neovim_compat_ignores_exported_user_xdg_paths(task_repo, calls_for):
    _nvim_config(task_repo)
    calls = calls_for("test:nvim:compat", subdirectory=True)
    environment = next(call["env"] for call in calls if call["tool"] == "nvim")
    for variable, suffix in (
        ("HOME", ".home"),
        ("XDG_CONFIG_HOME", ".config"),
        ("XDG_DATA_HOME", ".data"),
        ("XDG_STATE_HOME", ".state"),
        ("XDG_CACHE_HOME", ".cache"),
    ):
        assert environment[variable] == str(task_repo / ".test/nvim" / suffix)
    assert environment["NVIM_USE_MASON"] == "off"


def test_failed_neovim_upgrade_cannot_publish_a_partial_lock(
    task_repo, run_task
):
    lock = _nvim_config(task_repo)
    (task_repo / "bin/nvim").write_text(
        RECORDER
        + '\n(Path(os.environ["XDG_CONFIG_HOME"]) / "nvim/lazy-lock.json")'
        '.write_text("partial update\\n", encoding="utf-8")\n'
        "raise SystemExit(9)\n",
        encoding="utf-8",
    )
    completed = run_task("deps-upgrade:nvim")
    assert completed.returncode != 0
    assert "exit status 9" in completed.stderr
    assert lock.read_text() == '{"original": true}\n'
    assert not list((task_repo / "scratch").iterdir())


@pytest.mark.parametrize("task", ["lint:markdown", "pre-commit"])
def test_pre_commit_includes_untracked_paths_with_spaces(calls_for, task):
    calls = calls_for(task)
    command = next(call["args"] for call in calls if "--files" in call["args"])
    assert command[-2:] == ["tracked.md", "draft note.md"]


def test_python_lint_selects_shared_hooks(calls_for):
    calls = calls_for("lint:python")
    assert _uv_calls(calls, "run", "pre-commit") == [
        [
            "run",
            "pre-commit",
            "run",
            hook,
            "--files",
            "tracked.md",
            "draft note.md",
        ]
        for hook in ("ruff", "ruff-format", "pylint")
    ]


@pytest.mark.parametrize(
    ("task", "files"),
    [
        ("test:python", []),
        (
            "test:agent-tooling",
            [".test/test_agent_tooling.py", ".test/test_portable_hook.py"],
        ),
    ],
)
def test_pytest_tasks_forward_selection_arguments(calls_for, task, files):
    calls = calls_for(task, "--", "-k", "some or other", "--maxfail=1")
    assert _uv_calls(calls, "run", "pytest") == [
        ["run", "pytest", *files, "-k", "some or other", "--maxfail=1"]
    ]


def test_ci_hook_skip_preserves_explicit_user_skips(calls_for, monkeypatch):
    monkeypatch.setenv("SKIP", "check-added-large-files")
    calls = calls_for("pre-commit", "SKIP_HOOKS=stylua")
    command = next(call for call in calls if "--files" in call["args"])
    assert command["env"]["SKIP"] == "check-added-large-files,stylua"


@pytest.mark.parametrize("text", ["trailing \n", "<<<<<<< HEAD\n"])
def test_diff_check_reports_errors_that_are_already_committed(
    task_repo, run_task, task_git, text
):
    (task_repo / "probe.conf").write_text(text, encoding="utf-8")
    task_git("add", "probe.conf")
    task_git("commit", "-qm", "probe")
    completed = run_task("diff-check")
    assert completed.returncode != 0
    assert "probe.conf:1:" in completed.stdout


def test_renovate_uses_a_pinned_package_even_with_a_global_validator(calls_for):
    calls = calls_for("renovate")
    assert not any(
        call["tool"] == "renovate-config-validator" for call in calls
    )
    command = next(call["args"] for call in calls if call["tool"] == "npx")
    assert re.fullmatch(
        r"renovate@\d+\.\d+\.\d+", command[command.index("--package") + 1]
    )
    assert command[-2:] == ["renovate-config-validator", "--strict"]


def test_generator_failure_cannot_be_hidden_by_a_matching_diff(
    task_repo, run_task
):
    script = task_repo / ".test/gen_agents_map.py"
    script.write_text('print("same")\nraise SystemExit(7)\n', encoding="utf-8")
    (task_repo / "AGENTS.md").write_text("same\n", encoding="utf-8")
    completed = run_task("docs:agents:check")
    assert completed.returncode != 0
    assert "exit status 7" in completed.stderr


@pytest.mark.parametrize("authenticated", [True, False])
def test_dependency_upgrade_checks_access_before_ordered_updates(
    task_repo, run_task, authenticated
):
    _nvim_config(task_repo)
    script = task_repo / ".github/scripts/update_dependencies.py"
    script.write_text(
        RECORDER + ("\nraise SystemExit(9)\n" if not authenticated else ""),
        encoding="utf-8",
    )
    completed = run_task("deps-upgrade")
    calls = _read_calls(task_repo)
    operations = [call["args"] for call in calls if call["tool"] != "git"]
    assert operations[:3] == [
        [
            "sync",
            "--locked",
            "--no-build",
            "--no-install-project",
            "--no-dev",
            "--managed-python",
            "--quiet",
        ],
        ["run", "pre-commit", "--version"],
        ["check"],
    ]
    if not authenticated:
        assert completed.returncode != 0
        assert len(operations) == 3
        return
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert operations[3] == ["lock", "--upgrade"]
    assert operations[4][0] == "sync"
    updates = [command for command in operations[5:] if command[0] != "sync"]
    pinact = next(call["args"][1] for call in calls if call["tool"] == "go")
    updater = ["run", "python", ".github/scripts/update_dependencies.py"]
    assert updates == [
        [*updater, "ansible"],
        [
            "run",
            "ansible-galaxy",
            "collection",
            "install",
            "-r",
            "requirements.yml",
            "--upgrade",
        ],
        [*updater, "pre-commit"],
        [*updater, "npm"],
        ["--headless", '+lua dofile(".github/scripts/update_nvim.lua")'],
        [
            "run",
            pinact,
            "run",
            "--update",
            "--verify-comment",
            "tracked.md",
            "draft note.md",
        ],
        [*updater, "repository"],
    ]
    assert re.fullmatch(
        r"github.com/suzuki-shunsuke/pinact/v5/cmd/pinact@v5\.\d+\.\d+", pinact
    )
    environment = next(call["env"] for call in calls if call["tool"] == "nvim")
    assert environment["NVIM_USE_MASON"] == "auto"
    assert environment["NVIM_APPNAME"] == "nvim"
    assert environment["NVIM_DOTFILES_DISABLE_PLUGINS"] == "0"
    assert Path(environment["HOME"]).parent.parent == task_repo / "scratch"
    assert not list((task_repo / "scratch").iterdir())


@pytest.mark.parametrize("gh_available", [False, True])
def test_pinact_rejects_missing_credentials_before_running(
    task_repo, run_task, monkeypatch, gh_available, write_script
):
    isolated_bin = task_repo / "isolated-bin"
    isolated_bin.mkdir()
    (isolated_bin / "sh").symlink_to(shutil.which("sh"))
    if gh_available:
        (isolated_bin / "timeout").symlink_to(shutil.which("timeout"))
        write_script(isolated_bin / "gh", "#!/bin/sh\nexit 1\n")
    monkeypatch.setenv("PATH", str(isolated_bin))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("PINACT_GITHUB_TOKEN", raising=False)
    completed = run_task("deps-upgrade:github-actions")
    assert completed.returncode != 0
    assert "GitHub authentication is required" in completed.stderr
    assert "command not found" not in completed.stderr
    assert not (task_repo / "calls.jsonl").exists()


@pytest.mark.parametrize(
    ("callback_error", "exit_code"), [(False, 0), (True, 0), (False, 1)]
)
def test_neovim_smoke_rejects_uncaught_callbacks_and_editor_failures(
    task_repo, run_task, callback_error, exit_code
):
    _nvim_config(task_repo)
    (task_repo / "bin/grep").unlink()
    error = "vim.schedule callback: fixture error"
    (task_repo / "bin/nvim").write_text(
        RECORDER
        + f"""
if any("smoke.lua" in arg for arg in sys.argv):
    if {callback_error}:
        print({error!r}, file=sys.stderr)
    print("Smoke OK")
    sys.exit({exit_code})
""",
        encoding="utf-8",
    )
    result = run_task("test:nvim")
    output = result.stdout + result.stderr
    assert "Smoke OK" in output
    assert (error in output) == callback_error
    assert (result.returncode != 0) == (callback_error or exit_code != 0)
    assert not list((task_repo / "scratch").iterdir())


@pytest.mark.parametrize(
    ("actions", "pins", "failure"),
    [
        (True, ["go-task/task", "astral-sh/uv"], ""),
        (False, [], "no GitHub Actions"),
        (True, [], "Missing bootstrap pins"),
        (True, ["go-task/task"], "astral-sh/uv"),
        (True, ["astral-sh/uv"], "go-task/task"),
    ],
)
def test_actions_report_requires_both_managers(
    task_repo, run_task, actions, pins, failure
):
    report = {
        "msg": "packageFiles with updates",
        "config": {
            "github-actions": [{"deps": [{"depName": "actions/checkout"}]}]
            if actions
            else [],
            "regex": [
                {
                    "packageFile": ".github/actions/setup/action.yml",
                    "deps": [{"depName": pin} for pin in pins],
                }
            ],
        },
    }
    (task_repo / "renovate.json").write_text("{}")
    (task_repo / "bin/npx").write_text(
        RECORDER + '\nPath(os.environ["RENOVATE_LOG_FILE"]).write_text('
        f"{json.dumps(report)!r})\n"
    )
    result = run_task("deps-report:github-actions")
    assert (result.returncode != 0) == bool(failure), result.stderr
    if failure:
        assert failure in result.stderr
    assert not list((task_repo / "scratch").iterdir())


def test_actions_report_uses_pending_files_and_propagates_cli_errors(
    task_repo, task_git, run_task
):
    (task_repo / "renovate.json").write_text("{}")
    directory = task_repo / ".github/workflows"
    directory.mkdir()
    (directory / "ci.yml").write_text("original")
    task_git("add", ".github/workflows/ci.yml")
    (directory / "ci.yml").write_text("edited")
    (directory / "pending.yaml").write_text("pending")
    (directory / ".gitignore").write_text("ignored.yml\n")
    (directory / "ignored.yml").write_text("ignored")
    (task_repo / "bin/npx").write_text(
        RECORDER
        + """
files = Path(".github/workflows")
assert (files / "ci.yml").read_text() == "edited"
assert (files / "pending.yaml").read_text() == "pending"
assert not (files / "ignored.yml").exists()
sys.exit("fixture CLI failure")
"""
    )
    result = run_task("deps-report:github-actions")
    assert result.returncode != 0
    assert "fixture CLI failure" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "line", ["", "not JSON", '{"msg":"packageFiles with updates"}']
)
def test_actions_report_identifies_invalid_log_entries(
    task_repo, run_task, line
):
    (task_repo / "renovate.json").write_text("{}")
    (task_repo / "bin/npx").write_text(
        RECORDER + '\nPath(os.environ["RENOVATE_LOG_FILE"]).write_text('
        f"{line!r} + '\\n')\n"
    )
    result = run_task("deps-report:github-actions")
    assert result.returncode != 0
    assert "Invalid Renovate log entry at line 1" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "lock", [None, {"packages": {}}, {"packages": {"node_modules/tool": {}}}]
)
def test_runtime_check_explains_unusable_install_metadata(
    task_repo, run_task, lock
):
    directory = task_repo / "home with spaces/.local/share/codex-cli/locked"
    modules = directory / "node_modules"
    modules.mkdir(parents=True)
    (directory / "package-lock.json").write_text('{"packages": {}}')
    if lock is not None:
        (modules / ".package-lock.json").write_text(json.dumps(lock))
    result = run_task("deps-codex")
    assert result.returncode != 0
    assert "node_modules/.package-lock.json" in result.stderr
    assert "run go-task codex:install" in result.stderr
    assert "Traceback" not in result.stderr
