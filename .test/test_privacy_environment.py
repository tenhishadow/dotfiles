"""Privacy opt-outs reach shells and the graphical session alike."""

from __future__ import annotations

import os
import re
import shutil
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
# act on any non-empty value can then ignore this particular switch.
PRESENCE_EXPORT = re.compile(r'^export (\w+)="\$\{\1-[^}]*\}"$', re.MULTILINE)
# The reviewed opt-outs and the ones among them that use the presence form.
# Keep both by hand: the payload files only prove that they agree.
EXPECTED_OPT_OUTS = {
    "DO_NOT_TRACK": "1",
    "GEMINI_TELEMETRY_ENABLED": "false",
    "GEMINI_TELEMETRY_TRACES_ENABLED": "false",
    "GEMINI_TELEMETRY_LOG_PROMPTS": "false",
    "GEMINI_TELEMETRY_USE_COLLECTOR": "false",
    "YARN_ENABLE_TELEMETRY": "false",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "DISABLE_FEEDBACK_COMMAND": "1",
    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1",
    "CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL": "1",
    "DISABLE_AUTOUPDATER": "1",
    "GH_TELEMETRY": "false",
    "GH_NO_UPDATE_NOTIFIER": "1",
    "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
    "GITEA_CLI_NO_UPDATE_NOTIFIER": "1",
    "TRIVY_DISABLE_TELEMETRY": "true",
    "TRIVY_SKIP_VERSION_CHECK": "true",
    "SYFT_CHECK_FOR_APP_UPDATE": "false",
    "SOPS_DISABLE_VERSION_CHECK": "true",
    "CHECKPOINT_DISABLE": "1",
    "KREW_NO_UPGRADE_CHECK": "1",
    "ANSIBLE_LINT_SKIP_SCHEMA_UPDATE": "1",
    "TFLINT_DISABLE_VERSION_CHECK": "1",
    "ARDUINO_UPDATER_ENABLE_NOTIFICATION": "false",
    "TOMBI_OFFLINE": "true",
}
EXPECTED_PRESENCE = {
    "DISABLE_TELEMETRY",
    "DISABLE_ERROR_REPORTING",
    "DISABLE_FEEDBACK_COMMAND",
    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY",
    "CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL",
    "DISABLE_AUTOUPDATER",
    "GH_NO_UPDATE_NOTIFIER",
    "GH_NO_EXTENSION_UPDATE_NOTIFIER",
    "GITEA_CLI_NO_UPDATE_NOTIFIER",
    "CHECKPOINT_DISABLE",
    "KREW_NO_UPGRADE_CHECK",
}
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


@pytest.fixture(scope="module", name="environment_d")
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


def _assert_exports(expected, actual):
    # Report keys only. A system profile can add private values.
    wrong = [key for key, value in expected.items() if actual.get(key) != value]
    assert not wrong, f"Missing or different environment variables: {wrong}"


@pytest.fixture(name="shell_environment")
def _shell_environment(tmp_path, run_command):
    """Read only the environment, even if a system profile writes to stdout."""
    shutil.copy(BASH_PROFILE, tmp_path / ".bash_profile")
    shutil.copy(BASHRC, tmp_path / ".bashrc")
    output = tmp_path / "environment"

    def read(*, login=False, script="source ~/.bashrc", **preset):
        flags = ["-l"] if login else ["--noprofile", "--norc"]
        command = 'env -0 > "$1"'
        if not login:
            command = f"{script}; {command}"
        result = run_command(
            ["bash", *flags, "-c", command, "bash", output],
            env={"HOME": str(tmp_path), "PATH": os.environ["PATH"], **preset},
            check=True,
        )
        # Output from a non-interactive .bashrc breaks scp, sftp and rsync.
        assert login or not result.stdout
        entries = output.read_text().split("\0")
        return dict(entry.split("=", 1) for entry in entries if entry)

    return read


def test_environment_d_delivers_the_reviewed_opt_outs(environment_d):
    assert environment_d == EXPECTED_OPT_OUTS


@pytest.mark.parametrize(
    "login", [False, True], ids=["non-interactive", "login"]
)
def test_shell_gets_every_environment_d_opt_out(
    shell_environment, environment_d, login
):
    _assert_exports(environment_d, shell_environment(login=login))


def test_bashrc_opt_outs_are_all_in_environment_d(
    shell_environment, environment_d
):
    # .bashrc sources /etc/bashrc first where it exists; subtract that too.
    baseline = shell_environment(
        script="[[ -r /etc/bashrc ]] && source /etc/bashrc"
    )
    assert shell_environment().keys() - baseline.keys() <= environment_d.keys()


@pytest.mark.skipif(
    not os.access(GENERATOR, os.X_OK),
    reason="systemd environment.d generator is not installed",
)
def test_systemd_generator_exports_the_environment_d_values(
    tmp_path, environment_d, run_command
):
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
    result = run_command([GENERATOR], env=env, check=True)
    generated = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    expected = {
        **environment_d,
        "SSH_AUTH_SOCK": f"{runtime}/ssh-agent.socket",
    }
    _assert_exports(expected, generated)


def test_exactly_the_reviewed_variables_use_the_presence_form():
    exports = PRESENCE_EXPORT.findall(BASHRC.read_text(encoding="utf-8"))
    assert sorted(exports) == sorted(EXPECTED_PRESENCE)


@pytest.mark.parametrize("name", sorted(EXPECTED_PRESENCE))
def test_empty_presence_variable_stays_empty(shell_environment, name: str):
    sourced = shell_environment(**{name: ""})
    assert sourced.get(name) == "", f"{name} was overwritten"


def test_explicit_value_wins_over_the_default(shell_environment):
    preset = dict.fromkeys(
        EXPECTED_OPT_OUTS.keys() - EXPECTED_PRESENCE, "custom"
    )
    _assert_exports(preset, shell_environment(**preset))


def test_reviewed_opt_outs_are_named_in_the_privacy_document(repo_root):
    text = (repo_root / "docs/privacy-policy-surfaces.md").read_text(
        encoding="utf-8"
    )
    names = set(re.findall(r"\b[A-Z][A-Z0-9_]+\b", text))
    assert not EXPECTED_OPT_OUTS.keys() - names


@pytest.mark.parametrize("name", sorted(STRICT_VALUES))
def test_strictly_parsed_values_use_an_accepted_form(environment_d, name: str):
    assert environment_d[name] in STRICT_VALUES[name]


def test_nonessential_traffic_switch_stays_unset(
    shell_environment, environment_d
):
    # It would also turn off Remote Control and artifacts; the narrower
    # variables above already cover telemetry, reports, surveys and updates.
    name = "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"
    assert name not in environment_d
    assert name not in shell_environment()


@pytest.mark.skipif(not shutil.which("tombi"), reason="Optional tombi probe")
@pytest.mark.parametrize("valid", [True, False], ids=["managed", "invalid"])
def test_local_tombi_probe_reads_the_offline_value(
    tmp_path, run_command, environment_d, valid
):
    document = tmp_path / "probe.toml"
    document.write_text('key = "value"\n', encoding="utf-8")
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "TOMBI_OFFLINE": environment_d["TOMBI_OFFLINE"] if valid else "1",
    }
    result = run_command(
        ["tombi", "lint", str(document)], cwd=tmp_path, env=env
    )
    assert (result.returncode == 0) is valid, result.stderr
