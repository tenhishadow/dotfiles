"""Managed privacy payloads keep their opt-outs and ownership contracts."""

from __future__ import annotations

import configparser
import json
import re
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest
import yaml

SCHEMA_MEMBER = "modules/policies/policies-schema.json"
POLICY_MODULE = "modules/policies/Policies.sys.mjs"
MOZILLA_APPLICATIONS = {
    "firefox": (
        Path("/usr/lib/firefox/browser/omni.ja"),
        "browser_policies_firefox_base_policies",
    ),
    "thunderbird": (
        Path("/usr/lib/thunderbird/omni.ja"),
        "browser_policies_thunderbird_base_policies",
    ),
}
JSON_TYPES: dict[str, type | tuple[type, ...]] = {
    "array": list,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
    "object": dict,
    "string": str,
}


def _load(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    return json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)


@pytest.mark.parametrize(
    ("payload", "key", "expected"),
    [
        # The only switch for Clearcut usage statistics and installation_id.
        (".gemini/settings.json", "privacy.usageStatisticsEnabled", False),
        (".gemini/settings.json", "telemetry.enabled", False),
        (".gemini/settings.json", "telemetry.traces", False),
        (".gemini/settings.json", "telemetry.logPrompts", False),
        (".gemini/settings.json", "telemetry.useCollector", False),
        (".gemini/settings.json", "general.enableAutoUpdate", False),
        # The update notification is what queries the npm registry.
        (
            ".gemini/settings.json",
            "general.enableAutoUpdateNotification",
            False,
        ),
        (".config/httpie/config.json", "disable_update_warnings", True),
        (".config/k9s/config.yaml", "k9s.skipLatestRevCheck", True),
        (".config/k9s/config.yaml", "k9s.readOnly", True),
    ],
)
def test_managed_payload_keeps_its_opt_out(
    repo_root: Path, payload: str, key: str, expected: bool
):
    value = _load(repo_root / "dotfiles" / payload)
    for part in key.split("."):
        value = value[part]
    assert value is expected


@pytest.mark.parametrize(
    ("payload", "setting"),
    [
        (".npmrc", "update-notifier=false"),
        (".npmrc", "fund=false"),
        (".npmrc", "audit=false"),
        (".yarnrc", "disable-self-update-check true"),
        (".terraformrc", "disable_checkpoint = true"),
        (".terraformrc", "disable_checkpoint_signature = true"),
        (".config/kitty/kitty.conf", "update_check_interval 0"),
    ],
)
def test_text_payload_keeps_its_opt_out(repo_root, payload, setting):
    text = (repo_root / "dotfiles" / payload).read_text(encoding="utf-8")
    assert setting in text.splitlines()


def test_pip_disables_version_checks_for_all_commands(repo_root):
    config = configparser.ConfigParser()
    config.read(repo_root / "dotfiles/.config/pip/pip.conf", encoding="utf-8")
    assert config.getboolean("global", "disable-pip-version-check")


def test_chromium_policy_types_and_brave_scope(repo_root):
    defaults = _load(repo_root / "roles/browser_policies/defaults/main.yml")
    base = defaults["browser_policies_chromium_base_policies"]
    targets = {
        item["name"]: item.get("policies", {})
        for item in defaults["browser_policies_chromium_targets"]
    }
    assert not any("Brave" in name for name in base)
    assert not targets["chromium"]

    def integers(policies):
        # A JSON boolean and the integer 1 compare equal in Python.
        assert all(type(value) in (bool, int) for value in policies.values())
        return {
            key: value
            for key, value in policies.items()
            if not isinstance(value, bool)
        }

    assert integers(base) == {
        "BrowserSignin": 0,
        "NetworkPredictionOptions": 2,
        "DefaultIdleDetectionSetting": 2,
        "DefaultGeolocationSetting": 2,
        "SafeBrowsingProtectionLevel": 1,
        "DefaultNotificationsSetting": 2,
        "MemorySaverModeSavings": 1,
    }
    assert integers(targets["brave"]) == {
        "DefaultBraveAdblockSetting": 2,
        "DefaultBraveFingerprintingV2Setting": 3,
        "DefaultBraveHttpsUpgradeSetting": 3,
        "DefaultBraveReferrersSetting": 2,
    }


@pytest.mark.parametrize(
    "name",
    [
        "gemini_settings",
        "vlcrc",
        "kde_keyboard",
        "mimeapps",
        "npmrc",
        "yarnrc",
        "pip_config",
    ],
)
def test_application_rewritten_config_is_a_copy_once_baseline(
    repo_root: Path, name: str
):
    """Runtime writers must never follow a link back into the checkout."""
    inventory = _load(repo_root / "inventory/host_vars/this_host/dotfiles.yml")
    baselines = {item["name"] for item in inventory["dotfiles_baseline_files"]}
    linked = {item["name"] for item in inventory["dotfiles_mapping"]}
    assert name in baselines
    assert name not in linked


def test_vlc_baseline_skips_the_preselected_network_prompt(repo_root: Path):
    # VLC 3 preselects "Allow metadata network access" in its first-run
    # dialog; this baseline answers the dialog with network access off.
    config = configparser.ConfigParser()
    config.read(repo_root / "dotfiles/.config/vlc/vlcrc", encoding="utf-8")
    assert config["qt"]["qt-privacy-ask"] == "0"
    assert config["core"]["metadata-network-access"] == "0"


def _jar_member(jar: Path, member: str) -> bytes:
    """Read a member through its local header.

    Firefox ships an optimized omni.ja that the zipfile module rejects, so
    the member is located by its local file header instead.
    """
    data = jar.read_bytes()
    target = member.encode()
    offset = data.find(b"PK\x03\x04")
    while offset != -1:
        fields = struct.unpack_from("<4s5H3I2H", data, offset)
        flags, method, size = fields[2], fields[3], fields[7]
        name_length, extra_length = fields[9], fields[10]
        start = offset + 30
        if data[start : start + name_length] == target and not flags & 0x8:
            body = start + name_length + extra_length
            raw = data[body : body + size]
            return raw if method == 0 else zlib.decompress(raw, -zlib.MAX_WBITS)
        offset = data.find(b"PK\x03\x04", offset + 4)
    raise KeyError(member)


def _schema_errors(value: Any, schema: dict[str, Any], path: str) -> list[str]:
    expected = schema.get("type")
    if expected in JSON_TYPES and not isinstance(value, JSON_TYPES[expected]):
        return [f"{path}: expected {expected}"]
    errors = []
    allowed = schema.get("enum") or [
        option["const"]
        for option in schema.get("oneOf", [])
        if "const" in option
    ]
    if allowed and value not in allowed:
        errors.append(f"{path}: {value!r} is not one of {allowed}")
    properties = schema.get("properties")
    if isinstance(value, dict) and properties is not None:
        for key, item in value.items():
            if key not in properties:
                errors.append(f"{path}.{key}: not in the schema")
            else:
                errors.extend(
                    _schema_errors(item, properties[key], f"{path}.{key}")
                )
    return errors


def _policy_errors(policies: dict[str, Any], jar: Path) -> list[str]:
    schema = json.loads(_jar_member(jar, SCHEMA_MEMBER))["properties"]
    errors = []
    for name, value in policies.items():
        if name not in schema:
            errors.append(f"{name}: unknown policy")
        else:
            errors.extend(_schema_errors(value, schema[name], name))
    return errors


@pytest.mark.parametrize("application", sorted(MOZILLA_APPLICATIONS))
def test_installed_mozilla_schema_accepts_the_managed_policies(
    repo_root: Path, application: str
):
    jar, variable = MOZILLA_APPLICATIONS[application]
    if not jar.is_file():
        pytest.skip(f"Optional local probe: {application} is not installed")
    defaults = _load(repo_root / "roles/browser_policies/defaults/main.yml")
    assert not _policy_errors(defaults[variable], jar)


def test_installed_thunderbird_schema_rejects_flat_notification_keys():
    """Negative control: the schema walk reports keys Thunderbird ignores."""
    jar = MOZILLA_APPLICATIONS["thunderbird"][0]
    if not jar.is_file():
        pytest.skip("Optional local probe: thunderbird is not installed")
    errors = _policy_errors(
        {
            "InAppNotification_Disabled": True,
            "InAppNotification": {"Disabled": "yes", "Unknown": True},
        },
        jar,
    )
    assert errors == [
        "InAppNotification_Disabled: unknown policy",
        "InAppNotification.Disabled: expected boolean",
        "InAppNotification.Unknown: not in the schema",
    ]


def _unhandled_policies(policies: dict[str, Any], jar: Path) -> list[str]:
    """List managed keys that the installed policy code never reads.

    The schema accepts some retired keys, so this looks for the handler of
    each policy and for each nested field inside that handler.
    """
    source = _jar_member(jar, POLICY_MODULE).decode("utf-8")
    unhandled = []
    for name, value in policies.items():
        handler = re.search(
            rf"^  {re.escape(name)}: \{{\n(.*?)^  \}},$",
            source,
            re.MULTILINE | re.DOTALL,
        )
        if handler is None:
            unhandled.append(name)
        elif isinstance(value, dict):
            unhandled.extend(
                f"{name}.{field}"
                for field in value
                if field != "Locked"
                and f'"{field}"' not in handler.group(1)
                and f"param.{field}" not in handler.group(1)
            )
    return unhandled


@pytest.mark.parametrize("application", sorted(MOZILLA_APPLICATIONS))
def test_installed_mozilla_code_handles_the_managed_policies(
    repo_root: Path, application: str
):
    jar, variable = MOZILLA_APPLICATIONS[application]
    if not jar.is_file():
        pytest.skip(f"Optional local probe: {application} is not installed")
    defaults = _load(repo_root / "roles/browser_policies/defaults/main.yml")
    assert not _unhandled_policies(defaults[variable], jar)


def test_installed_firefox_code_reports_retired_policies():
    """Negative control: schema-valid keys without a handler are reported."""
    jar = MOZILLA_APPLICATIONS["firefox"][0]
    if not jar.is_file():
        pytest.skip("Optional local probe: firefox is not installed")
    retired = {
        "DisablePocket": True,
        "FirefoxHome": {"Snippets": False, "Stories": False, "Locked": True},
    }
    assert _unhandled_policies(retired, jar) == [
        "DisablePocket",
        "FirefoxHome.Snippets",
    ]
