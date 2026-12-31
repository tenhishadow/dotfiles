"""Black-box contracts for portable user dotfiles behavior."""

import os
import re
import shutil
from pathlib import Path

import pytest
import yaml

# Tracked below dotfiles/ on purpose without a destination in the home.
UNMAPPED_PAYLOADS = {
    ".ansible-lint.yml",
    ".codex/config.example.toml",
    ".config/nvim/AGENTS.md",
    "AGENTS.md",
}


def test_every_payload_has_a_destination_or_a_reason(git, repo_root):
    inventory = yaml.safe_load(
        (repo_root / "inventory/host_vars/this_host/dotfiles.yml").read_text(
            encoding="utf-8"
        )
    )
    mapped = {
        Path(item["payload"])
        for key in ("dotfiles_mapping", "dotfiles_baseline_files")
        for item in inventory[key]
    }
    tracked = {
        Path(path).relative_to("dotfiles")
        for path in git(repo_root, "ls-files", "dotfiles").splitlines()
    }
    unmapped = {
        path.as_posix()
        for path in tracked
        if mapped.isdisjoint([path, *path.parents])
    }
    assert unmapped == UNMAPPED_PAYLOADS


def test_neovim_terraform_runtime_state_is_repository_ignored(git, repo_root):
    ignored = {
        ".test/nvim/terraform/.terraform/terraform.tfstate",
        ".test/nvim/terragrunt/.terraform/plugin-cache/example",
    }
    keep = {
        ".test/nvim/terraform/.terraform/.gitkeep",
        ".test/nvim/terragrunt/.terraform/.gitkeep",
    }
    result = git(
        repo_root, "check-ignore", "--no-index", "--", *sorted(ignored | keep)
    )
    assert set(result.splitlines()) == ignored


def test_global_terraform_ignore_preserves_examples(git, tmp_path, repo_root):
    ignored = {
        "terraform.tfvars",
        "production.auto.tfvars",
        "production.tfvars.json",
        "terraform.tfstate",
        "tfplan",
        "tfplan.binary",
        "production.tfplan",
        "production.tfplan.binary",
        "production.tfbackend",
        "production.tfbackend.json",
        ".terraform.d/credentials.tfrc.json",
    }
    keep = {
        "example.tfvars.example",
        "backend.tfbackend.example",
        "notes-tfplan.md",
        "terraform-plan-notes.md",
    }
    git(tmp_path, "init", "--quiet")
    result = git(
        tmp_path,
        "-c",
        f"core.excludesFile={repo_root / 'dotfiles/.gitignore'}",
        "check-ignore",
        "--no-index",
        "--",
        *sorted(ignored | keep),
    )
    assert set(result.splitlines()) == ignored


def test_completion_generators_are_lazy_and_work_on_first_use(
    minimal_shell, minimal_path, tmp_path, write_script
):
    commands = (
        "checkov",
        "docker",
        "gh",
        "go-task",
        "helm",
        "kubectl",
        "register-python-argcomplete",
        "tput",
    )
    trace = tmp_path / "completion-trace"
    for command in commands:
        write_script(
            minimal_path / command,
            '#!/bin/sh\necho "${0##*/}" >>"$HOME/completion-trace"\n',
        )

    minimal_shell("exit 0").check_returncode()
    assert not trace.exists(), "startup eagerly invoked a completion generator"

    write_script(
        minimal_path / "go-task",
        '#!/bin/sh\necho generator >>"$HOME/completion-trace"\n'
        """echo '_task() { echo completion >>"$HOME/completion-trace"; }'\n""",
    )
    minimal_shell("_dotfiles_load_go_task_completion").check_returncode()
    assert trace.read_text().splitlines() == ["generator", "completion"]


@pytest.mark.parametrize(("mode", "loaded"), [(0o600, "no"), (0o700, "yes")])
def test_host_local_shell_settings_need_the_execute_bit(
    minimal_shell, tmp_path, mode, loaded
):
    settings = tmp_path / ".bashrc.d/.env"
    settings.parent.mkdir()
    settings.write_text("HOST_LOCAL=yes\n", encoding="utf-8")
    settings.chmod(mode)

    result = minimal_shell('echo "${HOST_LOCAL-no}"')

    assert result.stdout.strip() == loaded


def test_dumb_terminal_does_not_receive_less_color_sequences(minimal_shell):
    result = minimal_shell(
        'echo "$LESS"; echo "${LESS_TERMCAP_md-unset}"', TERM="dumb"
    )
    assert result.stdout.splitlines() == ["-R", "unset"]


@pytest.fixture(name="minimal_path")
def fixture_minimal_path(tmp_path):
    """Provide Bash, Git, and a few POSIX tools, but none of the extras."""
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in (
        *("awk", "bash", "cat", "git", "grep", "paste"),
        *("readlink", "sh", "tty"),
    ):
        (tools / name).symlink_to(shutil.which(name))
    return tools


@pytest.fixture(name="minimal_shell")
def fixture_minimal_shell(run_command, minimal_path, repo_root):
    """Type commands into an interactive Bash that has only these tools."""
    home = minimal_path.parent
    (home / ".bashrc").symlink_to(repo_root / "dotfiles/.bashrc")

    def run(script, cwd=home, **environment):
        return run_command(
            ["bash", "--noprofile", "--norc", "-i"],
            input=f"source ~/.bashrc\n{script}\n",
            cwd=cwd,
            env={
                "HOME": str(home),
                "PATH": str(minimal_path),
                "TERM": "xterm",
                **environment,
            },
        )

    return run


def test_interactive_shell_needs_no_optional_tool(minimal_shell, tmp_path):
    state = 'printf "%s\n" "$PATH" "${PROMPT_COMMAND[*]}"'
    result = minimal_shell(
        f"{state}; source ~/.bashrc; {state}\n"
        'type -t open copy pbpaste paste vim; echo "$EDITOR"'
    )
    assert "not found" not in result.stderr, result.stderr
    lines = result.stdout.splitlines()
    assert lines[2:4] == lines[:2], "a second source changed PATH or the hooks"
    assert str(tmp_path / ".local/bin") in lines[0].split(os.pathsep)
    assert lines[4:] == ["file", "vi"], "only coreutils paste may resolve"


def test_nested_shell_defines_the_hooks_that_it_inherits_by_name(
    minimal_shell, minimal_path, write_script
):
    hooks = {"starship": "starship_precmd", "direnv": "_direnv_hook"}
    for tool, hook in hooks.items():
        write_script(
            minimal_path / tool, f"#!/bin/sh\necho '{hook}() {{ :; }}'\n"
        )
    result = minimal_shell(
        f"type -t {' '.join(hooks.values())}",
        PROMPT_COMMAND=";".join(hooks.values()),
    )
    assert result.stdout.splitlines() == ["function", "function"]


def test_prompt_hook_beside_the_history_hook_sees_the_exit_status(
    minimal_shell, minimal_path, write_script
):
    write_script(
        minimal_path / "starship",
        """#!/bin/sh\necho 'starship_precmd() { echo "status=$?"; }'\n""",
    )
    result = minimal_shell("(exit 3)", PROMPT_COMMAND="starship_precmd")
    assert result.stdout.splitlines()[-1] == "status=3"


@pytest.mark.parametrize(
    ("tools", "session", "expected"),
    [
        (
            ("wl-copy", "xclip"),
            True,
            ["alias copy='pbcopy'", "alias pbcopy='wl-copy'"],
        ),
        (
            ("xclip",),
            True,
            [
                "alias copy='pbcopy'",
                "alias pbcopy='xclip -selection clipboard'",
            ],
        ),
        (("pbcopy",), False, ["alias copy='pbcopy'"]),
        (("wl-copy", "xclip"), False, []),
    ],
    ids=["wayland", "x11", "macos", "no-session"],
)
def test_clipboard_aliases_need_a_session_and_an_installed_tool(
    minimal_shell, minimal_path, tools, session, expected
):
    for tool in tools:
        (minimal_path / tool).symlink_to(shutil.which("cat"))
    displays = {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
    result = minimal_shell(
        "alias copy; alias pbcopy", **(displays if session else {})
    )
    assert result.stdout.splitlines() == expected


def test_update_command_finds_the_clone_from_any_directory(
    minimal_shell, minimal_path, repo_root, tmp_path, write_script
):
    write_script(minimal_path / "go-task", "#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
    # Resolve relative links and link chains before locating the checkout.
    (tmp_path / ".bashrc").rename(tmp_path / "chain")
    (tmp_path / ".bashrc").symlink_to("chain")
    result = minimal_shell("dotfiles-update; pwd", cwd=minimal_path)
    assert result.stdout.splitlines() == [
        "--dir",
        f"{repo_root}/dotfiles/..",
        "update",
        str(minimal_path),
    ]

    # Without the link the clone is unknown, so nothing may run.
    (tmp_path / ".bashrc").unlink()
    (tmp_path / ".bashrc").write_text(f". '{repo_root}/dotfiles/.bashrc'\n")
    assert not minimal_shell("dotfiles-update").stdout


@pytest.mark.parametrize("key", ["core.pager", "interactive.diffFilter"])
@pytest.mark.parametrize("delta", [False, True])
def test_git_filters_fall_back_without_delta(
    run_command, repo_root, minimal_path, key, delta
):
    if delta:
        stub = minimal_path / "delta"
        stub.write_text("#!/bin/sh\nprintf 'delta '\ncat\n", encoding="utf-8")
        stub.chmod(0o700)
    config = repo_root / "dotfiles/.gitconfig"
    command = run_command(["git", "config", "--file", config, key], check=True)
    result = run_command(
        ["sh", "-c", command.stdout],
        input="text\n",
        env={"PATH": str(minimal_path), "PAGER": "cat"},
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ("delta text\n" if delta else "text\n")


def test_git_aliases_do_not_hide_behind_git_commands(run_command, repo_root):
    """Git ignores an alias that has the name of one of its commands."""
    config = repo_root / "dotfiles/.gitconfig"
    aliases = run_command(
        [
            *("git", "config", "--file", config),
            *("--name-only", "--get-regexp", r"^alias\."),
        ],
        check=True,
    ).stdout.split()
    commands = run_command(["git", "--list-cmds=main"], check=True).stdout
    names = {alias.removeprefix("alias.") for alias in aliases}
    assert names
    assert names.isdisjoint(commands.split())


@pytest.mark.parametrize(
    ("installed", "expected"),
    [(["vi"], "vi"), (["vi", "vim"], "vim"), (["vim", "nvim"], "nvim")],
)
def test_git_opens_an_installed_editor_outside_interactive_bash(
    run_command, repo_root, minimal_path, installed, expected
):
    for name in installed:
        stub = minimal_path / name
        stub.write_text('#!/bin/sh\necho "${0##*/}" "$@"\n', encoding="utf-8")
        stub.chmod(0o755)

    def opened(**environment):
        environment |= {
            "HOME": str(minimal_path),
            "PATH": str(minimal_path),
            "TERM": "xterm",
            "GIT_CONFIG_GLOBAL": str(repo_root / "dotfiles/.gitconfig"),
        }
        editor = run_command(["git", "var", "GIT_EDITOR"], env=environment)
        command = f"{editor.stdout.strip()} message"
        return run_command(["sh", "-c", command], env=environment).stdout

    assert opened() == f"{expected} message\n"
    assert opened(EDITOR=f"{expected} --wait") == f"{expected} --wait message\n"


def test_fallback_prompt_reports_the_git_direction(
    minimal_shell, git, tmp_path
):
    def commit(directory, message):
        git(directory, "commit", "--allow-empty", "-m", message)

    origin, work = tmp_path / "origin", tmp_path / "work"
    git(tmp_path, "init", str(origin))
    commit(origin, "base")
    git(tmp_path, "clone", str(origin), str(work))
    commit(work, "one")
    commit(work, "two")
    commit(origin, "upstream")
    git(work, "fetch")
    assert "\u21e12 \u21e31" in minimal_shell("", cwd=work).stderr


@pytest.mark.parametrize(
    ("command", "status"), [("true", ""), ("(exit 3)", "3")]
)
def test_fallback_prompt_shows_the_last_exit_status(
    minimal_shell, git, tmp_path, command, status
):
    git(tmp_path, "init", "--quiet")
    screen = minimal_shell(command).stderr
    prompt = screen.splitlines()[-1]
    assert re.search(rf"m\W*{status}[$#]", prompt), screen


@pytest.mark.parametrize(
    ("origin", "after_ssh", "after_https"),
    [
        (
            "https://git.example/group/subgroup/project.git",
            "git@git.example:group/subgroup/project.git",
            "https://git.example/group/subgroup/project.git",
        ),
        (
            "git@git.example:project.git",
            "git@git.example:project.git",
            "https://git.example/project.git",
        ),
    ]
    + [
        (origin, origin, origin)
        for origin in (
            "https://git.example:8443/group/project.git",
            "ssh://git@git.example:2222/group/project.git",
        )
    ],
)
def test_git_protocol_switch_keeps_the_project_or_the_whole_url(
    minimal_shell, origin, after_ssh, after_https
):
    result = minimal_shell(
        f"git init --quiet . && git remote add origin {origin}\n"
        "for protocol in ssh https; do\n"
        "  change_git_remote_protocol $protocol >/dev/null\n"
        "  git config remote.origin.url\n"
        "done"
    )
    assert result.stdout.splitlines() == [after_ssh, after_https]


def test_mplayer_baseline_uses_auto_selection(repo_root: Path):
    config = (repo_root / "dotfiles/.mplayer/config").read_text(
        encoding="utf-8"
    )
    assert not re.search("(?im)^\\s*v[oc]\\s*=", config)


@pytest.mark.skipif(
    not shutil.which("mplayer"), reason="Optional local MPlayer parser probe"
)
@pytest.mark.parametrize(
    "invalid", [False, True], ids=["baseline", "invalid-option"]
)
def test_local_mplayer_probe_reads_the_isolated_config(
    run_command, tmp_path, repo_root, invalid
):
    directory = tmp_path / ".mplayer"
    directory.mkdir()
    config = (repo_root / "dotfiles/.mplayer/config").read_text()
    if invalid:
        config += "\nnot_a_real_mplayer_setting=yes\n"
    (directory / "config").write_text(config, encoding="utf-8")
    result = run_command(
        ["mplayer", "-vo", "help"],
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
    )
    output = result.stdout + result.stderr
    assert "Available video output drivers:" in output
    assert "Failed to read" not in output
    parser_error = bool(re.search(r"(?i)(unknown option|at line \d+)", output))
    assert parser_error is invalid, output


KITTY_PROBE = """
import sys
from kitty.config import load_config
from kitty.fast_data_types import GLFW_MOD_CONTROL, GLFW_MOD_SHIFT, KeyEvent
from kitty.keys import get_shortcut
from kitty.options import utils

*_, release, config = sys.argv
# The same key on a Latin layout and on a layout without Latin letters.
layouts = (0, 0x400)
if release == "0.46":
    # It rejects the fallback option and never falls back to another layout.
    utils.allowed_key_map_options -= {"allow_fallback"}
    layouts = (0,)
keymap = load_config(config, accumulate_bad_lines=[]).keyboard_modes[""].keymap
own = [
    definition.full_key_sequence_to_trigger
    for definitions in keymap.values()
    for definition in definitions
    if definition.definition_location.file and definition.definition
]
print("duplicates", len(own) - len(set(own)))
# A capital stands for the same key with Shift.
for char in "[]acelorvwzCV":
    for offset in layouts:
        event = KeyEvent(
            key=offset + ord(char.lower()),
            shifted_key=offset + ord(char) if char.isupper() else 0,
            alternate_key=ord(char.lower()),
            mods=GLFW_MOD_CONTROL | (GLFW_MOD_SHIFT if char.isupper() else 0),
        )
        found = get_shortcut(keymap, event)
        if found and found[-1].definition:
            print(char, offset, found[-1].definition)
"""


@pytest.mark.skipif(
    not shutil.which("kitty"), reason="Optional local kitty keymap probe"
)
@pytest.mark.parametrize(
    ("release", "kitty_keys"),
    [
        (
            "installed",
            [
                "C 0 copy_to_clipboard",
                "C 1024 copy_to_clipboard",
                "V 0 paste_from_clipboard",
                "V 1024 paste_from_clipboard",
            ],
        ),
        ("0.46", []),
    ],
)
def test_local_kitty_probe_separates_program_and_clipboard_keys(
    run_command, tmp_path, repo_root, release, kitty_keys
):
    config = str(repo_root / "dotfiles/.config/kitty/kitty.conf")
    result = run_command(
        ["kitty", "+runpy", KITTY_PROBE, release, config],
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
        check=True,
    )
    assert result.stdout.splitlines() == ["duplicates 0", *kitty_keys]
