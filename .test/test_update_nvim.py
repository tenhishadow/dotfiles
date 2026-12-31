"""Neovim maintenance commands report failures without using a network."""

import json
import os
import shutil

import pytest

NVIM = shutil.which("nvim")
TASK = shutil.which("go-task") or shutil.which("task")
pytestmark = pytest.mark.skipif(
    not NVIM, reason="Neovim is required for updater process tests"
)


def test_failed_keymap_generator_keeps_the_manual_and_fails_the_check(
    run_command, tmp_path, repo_root
):
    """Neovim itself exits with status 0 when a Lua error precedes +qa."""
    spec = "dotfiles/.config/nvim/lua/config/keymaps_spec.lua"
    for path in ("Taskfile.yml", ".test/nvim/keymap_docs.lua", spec):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / path, tmp_path / path)
    manual = tmp_path / "docs/nvim-keymaps.md"

    def run(task):
        return run_command(
            [TASK, "--silent", task],
            cwd=tmp_path,
            env=os.environ | {"XDG_STATE_HOME": str(tmp_path / "state")},
            timeout=30,
        )

    assert run("docs:nvim-keymaps").returncode == 0
    generated = manual.read_text(encoding="utf-8")
    assert generated == (repo_root / "docs/nvim-keymaps.md").read_text(
        encoding="utf-8"
    )
    assert run("docs:nvim-keymaps:check").returncode == 0

    text = (tmp_path / spec).read_text(encoding="utf-8")
    duplicate = "table.insert(M.sections[2].maps, M.sections[1].maps[1])\n"
    (tmp_path / spec).write_text(
        text.removesuffix("return M\n") + duplicate + "return M\n",
        encoding="utf-8",
    )
    failed = run("docs:nvim-keymaps")
    assert failed.returncode != 0
    assert "duplicate keymap" in failed.stderr
    assert manual.read_text(encoding="utf-8") == generated
    manual.write_text("", encoding="utf-8")
    assert run("docs:nvim-keymaps:check").returncode != 0


@pytest.mark.parametrize(
    ("setup", "outcome"),
    [
        pytest.param(
            "", (0, True, "Updated all 1 Neovim plugins"), id="success"
        ),
        pytest.param(
            (
                "config.plugins.example._.tasks[1].has_errors = "
                "function() return true end"
            ),
            (1, True, "Plugin upgrade failed: example (fetch)"),
            id="task_failure",
        ),
        pytest.param(
            "config.plugins.example._.installed = false",
            (1, True, "Plugin was not installed: example"),
            id="missing_install",
        ),
        pytest.param(
            "config.plugins.example = nil",
            (1, False, "Locked plugin was excluded from the upgrade: example"),
            id="excluded_pin",
        ),
        pytest.param(
            (
                'vim.fn.mkdir(vim.fn.stdpath("data") .. '
                '"/mason/packages/example", "p")'
            ),
            (1, True, "Plugin upgrades must not install Mason tools"),
            id="mason_install",
        ),
        pytest.param(
            "vim.fn.has = function() return 0 end",
            (1, False, "Plugin upgrades require Neovim 0.12 or newer"),
            id="old_neovim",
        ),
    ],
)
def test_upgrade_outcomes_control_the_process_exit(
    run_command, setup, outcome, tmp_path, repo_root
):
    expected_status, did_update, message = outcome
    lock = tmp_path / "lazy-lock.json"
    lock.write_text(json.dumps({"example": {"commit": "old"}}))
    marker = tmp_path / "updated"
    script = tmp_path / "test.lua"
    script.write_text(
        """
vim.opt.rtp:prepend(vim.env.NVIM_TEST_CONFIG)
local config = {
  options = { lockfile = vim.env.NVIM_TEST_LOCK },
  plugins = { example = { _ = { installed = true, tasks = {
    { name = "fetch", has_errors = function() return false end },
  } } } },
}
package.preload["lazy.core.config"] = function() return config end
package.preload.lazy = function()
  return { update = function(opts)
    assert(opts.wait == true and opts.show == false)
    vim.fn.writefile({ "updated" }, vim.env.NVIM_TEST_MARKER)
  end }
end
package.preload["lazy.manage.lock"] = function()
  return { update = function()
    vim.fn.writefile({ "published" }, config.options.lockfile)
  end }
end
-- Ordinary sessions, and therefore the updater's own startup, cannot publish.
require("lazy.manage.lock").update = function() end
"""
        + setup
        + "\ndofile(vim.env.NVIM_TEST_UPDATER)\n",
        encoding="utf-8",
    )
    environment = {
        **os.environ,
        "HOME": str(tmp_path / "home"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "NVIM_APPNAME": "nvim",
        "NVIM_TEST_CONFIG": str(repo_root / "dotfiles/.config/nvim"),
        "NVIM_TEST_LOCK": str(lock),
        "NVIM_TEST_MARKER": str(marker),
        "NVIM_TEST_UPDATER": str(repo_root / ".github/scripts/update_nvim.lua"),
    }
    completed = run_command(
        (NVIM, "--headless", "--clean", "-u", "NONE", "-l", str(script)),
        env=environment,
    )
    output = completed.stdout + completed.stderr
    assert completed.returncode == expected_status, output
    assert message in output
    assert marker.exists() is did_update
    assert ("published" in lock.read_text()) is (expected_status == 0)


def test_helm_and_direct_yaml_clients_disable_the_schema_catalog(
    repo_root, tmp_path, run_command, write_script
):
    """Inspect registered options even when Helm LS is absent in CI."""
    for name in ("helm-ls", "yaml-language-server"):
        write_script(tmp_path / name, "#!/bin/sh\nexit 1\n")
    script = tmp_path / "settings.lua"
    script.write_text(
        """
vim.opt.rtp:prepend("dotfiles/.config/nvim")
require("config.lsp").setup()
local helm = vim.lsp.config.helm_ls.settings["helm-ls"].yamlls
assert(helm.enabled)
for _, yaml in ipairs({ vim.lsp.config.yamlls.settings.yaml, helm.config }) do
  assert(yaml.schemaStore.enable == false and yaml.schemaStore.url == "")
  assert(yaml.kubernetesCRDStore.enable == true)
end
""",
        encoding="utf-8",
    )
    result = run_command(
        [NVIM, "--headless", "--clean", "-u", "NONE", "-l", script],
        cwd=repo_root,
        env={"PATH": str(tmp_path), "HOME": str(tmp_path)},
    )
    assert result.returncode == 0, result.stderr
