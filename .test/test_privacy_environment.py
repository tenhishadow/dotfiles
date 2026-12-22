"""Privacy opt-outs reach shells and the graphical session alike."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASHRC = ROOT / "dotfiles" / ".bashrc"
BASH_PROFILE = ROOT / "dotfiles" / ".bash_profile"
ENVIRONMENT_D = (
    ROOT / "dotfiles" / ".config" / "environment.d" / "99-dotfiles.conf"
)
GENERATOR = Path(
    "/usr/lib/systemd/user-environment-generators/"
    "30-systemd-environment-d-generator"
)
# environment.d entries that are not privacy opt-outs.
NOT_PRIVACY = frozenset({"SSH_AUTH_SOCK"})
# `export NAME="${NAME-default}"` keeps an explicit empty value. Tools that
# act on any non-empty value, such as Claude Code for DISABLE_TELEMETRY, are
# opted back in for one shell that way.
PRESENCE_EXPORT = re.compile(r'^export (\w+)="\$\{\1-[^}]*\}"$', re.MULTILINE)
PRESENCE_VARIABLES = tuple(
    PRESENCE_EXPORT.findall(BASHRC.read_text(encoding="utf-8"))
)
# Values that the consuming tool parses strictly; anything else leaves the
# check on or, for tombi, makes every run fail.
STRICT_VALUES = {
    # tombi 1.12 accepts only true or false for TOMBI_OFFLINE.
    "TOMBI_OFFLINE": {"true"},
    # ansible-lint reads the variable with int().
    "ANSIBLE_LINT_SKIP_SCHEMA_UPDATE": {"1"},
    # TFLint reads the variable with Go's strconv.ParseBool.
    "TFLINT_DISABLE_VERSION_CHECK": {"1", "t", "T", "TRUE", "true", "True"},
    # Arduino CLI 1.5 accepts the strconv.ParseBool forms; any other value,
    # such as "off", leaves the documented default (true) in effect.
    "ARDUINO_UPDATER_ENABLE_NOTIFICATION": {
        "0",
        "f",
        "F",
        "FALSE",
        "false",
        "False",
    },
    # gh documents "false or 0" as the opt-out.
    "GH_TELEMETRY": {"false", "0"},
}


def _environment_d() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENVIRONMENT_D.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.partition("=")
        if not separator:
            raise AssertionError(f"malformed environment.d line: {line!r}")
        values[name] = value
    return {
        name: value for name, value in values.items() if name not in NOT_PRIVACY
    }


def _environment(command: list[str], env: dict[str, str]) -> dict[str, str]:
    result = subprocess.run(
        command, env=env, capture_output=True, check=True, timeout=30
    )
    entries = result.stdout.decode("utf-8").split("\0")
    return dict(entry.split("=", 1) for entry in entries if entry)


def _bash(tmp_path: Path, script: str, preset: dict[str, str]):
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], **preset}
    command = ["bash", "--norc", "--noprofile", "-c", script, "bash"]
    return _environment([*command, str(BASHRC)], env)


def _sourced(tmp_path: Path, preset: dict[str, str] | None = None):
    # `bash -c` is non-interactive, so .bashrc reaches its interactive-shell
    # return: only what it exports before that line is visible here.
    return _bash(tmp_path, 'source "$1"; env -0', preset or {})


def test_non_interactive_shell_gets_every_environment_d_opt_out(
    tmp_path: Path,
):
    expected = _environment_d()
    assert expected, "environment.d declares no privacy opt-outs"
    sourced = _sourced(tmp_path)
    missing = sorted(
        name for name, value in expected.items() if sourced.get(name) != value
    )
    assert not missing, (
        f"non-interactive .bashrc lacks or differs on: {missing}"
    )


def test_login_shell_reads_the_opt_outs_through_bash_profile(tmp_path: Path):
    # Code OSS and other desktop launchers resolve the environment through a
    # login shell, which reaches .bashrc only through .bash_profile.
    shutil.copy(BASH_PROFILE, tmp_path / ".bash_profile")
    shutil.copy(BASHRC, tmp_path / ".bashrc")
    output = tmp_path / "environment"
    subprocess.run(
        ["bash", "-l", "-c", 'env -0 > "$1"', "bash", output],
        env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]},
        capture_output=True,
        check=True,
        timeout=30,
    )
    # A file keeps any output of system profile scripts out of the data.
    entries = output.read_bytes().decode("utf-8").split("\0")
    login = dict(entry.split("=", 1) for entry in entries if entry)
    missing = sorted(
        name
        for name, value in _environment_d().items()
        if login.get(name) != value
    )
    assert not missing, f"login shell lacks or differs on: {missing}"


def test_bashrc_opt_outs_are_all_in_environment_d(tmp_path: Path):
    # .bashrc sources /etc/bashrc first where it exists; subtract that too.
    baseline = _bash(
        tmp_path, "[[ -r /etc/bashrc ]] && source /etc/bashrc; env -0", {}
    )
    added = set(_sourced(tmp_path)) - set(baseline)
    only_in_bashrc = sorted(added - set(_environment_d()))
    assert not only_in_bashrc, (
        f"exported by .bashrc but absent from environment.d: {only_in_bashrc}"
    )


@pytest.mark.skipif(
    not os.access(GENERATOR, os.X_OK),
    reason="systemd environment.d generator is not installed",
)
def test_systemd_generator_exports_the_environment_d_values(tmp_path: Path):
    config = tmp_path / "config" / "environment.d"
    config.mkdir(parents=True)
    shutil.copy(ENVIRONMENT_D, config / ENVIRONMENT_D.name)
    runtime = tmp_path / "run"
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_RUNTIME_DIR": str(runtime),
    }
    result = subprocess.run(
        [GENERATOR],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    generated = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    expected = {
        **_environment_d(),
        "SSH_AUTH_SOCK": f"{runtime}/ssh-agent.socket",
    }
    differs = sorted(
        name for name, value in expected.items() if generated.get(name) != value
    )
    assert not differs, f"systemd --user would not get: {differs}"


def test_presence_defaults_include_the_claude_code_opt_outs():
    assert {"DISABLE_TELEMETRY", "DISABLE_ERROR_REPORTING"} <= set(
        PRESENCE_VARIABLES
    )


@pytest.mark.parametrize("name", PRESENCE_VARIABLES)
def test_empty_presence_variable_stays_an_opt_in(tmp_path: Path, name: str):
    sourced = _sourced(tmp_path, {name: ""})
    assert sourced.get(name) == "", f"{name} was overwritten"


def test_explicit_value_wins_over_the_default(tmp_path: Path):
    sourced = _sourced(tmp_path, {"GH_TELEMETRY": "log"})
    assert sourced.get("GH_TELEMETRY") == "log"


@pytest.mark.parametrize("name", sorted(STRICT_VALUES))
def test_strictly_parsed_values_use_an_accepted_form(name: str):
    assert _environment_d()[name] in STRICT_VALUES[name]


def test_nonessential_traffic_switch_stays_unset(tmp_path: Path):
    # It would also turn off Remote Control and artifacts; the narrower
    # variables above already cover telemetry, reports, surveys and updates.
    name = "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"
    assert name not in _environment_d()
    assert name not in _sourced(tmp_path)


@pytest.mark.skipif(not shutil.which("tombi"), reason="Optional tombi probe")
@pytest.mark.parametrize("valid", [True, False], ids=["managed", "invalid"])
def test_local_tombi_probe_reads_the_offline_value(tmp_path: Path, valid: bool):
    document = tmp_path / "probe.toml"
    document.write_text('key = "value"\n', encoding="utf-8")
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "TOMBI_OFFLINE": _environment_d()["TOMBI_OFFLINE"] if valid else "1",
    }
    result = subprocess.run(
        ["tombi", "lint", str(document)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert (result.returncode == 0) is valid, result.stderr
