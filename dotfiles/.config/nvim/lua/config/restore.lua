-- The scheduled restore consumes canonical pins without writing through their symlink.
local M = {}

local function validate_plugins()
  local config = require("lazy.core.config")
  assert(config.spec:report() == 0, "Cannot restore invalid plugin specs")
  for name, plugin in pairs(config.plugins) do
    if plugin.url then
      assert(M.pins[name], "Plugin has no restore pin: " .. name)
      assert(plugin.commit == M.pins[name].commit, "Restore commit spec was not applied: " .. name)
    end
  end
end

function M.prepare(pins)
  assert(type(pins) == "table" and pins["lazy.nvim"], "Missing lazy.nvim restore pin")

  local spec = { { import = "plugins" } }
  for name, pin in pairs(pins) do
    assert(
      type(pin) == "table" and type(pin.commit) == "string" and #pin.commit == 40 and pin.commit:match("^%x+$"),
      "Invalid restore pin: " .. name
    )
    table.insert(spec, { name, commit = pin.commit, pin = false, optional = true })
  end
  M.pins = pins

  vim.api.nvim_create_autocmd("User", {
    pattern = { "LazyPlugins", "LazyInstallPre", "LazyRestorePre" },
    callback = function()
      local ok, err = pcall(validate_plugins)
      if not ok then
        vim.api.nvim_err_writeln(err)
        vim.cmd.cquit(1)
      end
    end,
  })
  return spec
end

function M.check_tasks(operation)
  for name, plugin in pairs(require("lazy.core.config").plugins) do
    assert(plugin._.installed, "Plugin was not installed: " .. name)
    for _, task in ipairs(plugin._.tasks or {}) do
      assert(not task:has_errors(), "Plugin " .. operation .. " failed: " .. name .. " (" .. task.name .. ")")
    end
  end
end

local function is_pinned(plugin)
  local commit = vim.fn.system({ "git", "-C", plugin.dir, "rev-parse", "HEAD" })
  return vim.v.shell_error == 0 and vim.trim(commit) == M.pins[plugin.name].commit
end

-- A pinned commit does not prove that its tracked files are in place. Lazy
-- regenerates doc/tags, and rename detection may fetch from a partial clone.
local function is_clean(plugin)
  local changes = vim.fn.system({
    "git",
    "-C",
    plugin.dir,
    "status",
    "--porcelain",
    "--untracked-files=no",
    "--no-renames",
    "--",
    ":(exclude)doc/tags",
  })
  return vim.v.shell_error == 0 and changes == ""
end

function M.run()
  if vim.g.dotfiles_plugins_disabled then
    print("The plugin layer is disabled; there is nothing to restore")
    vim.cmd("qa")
  end
  local ok, err = xpcall(function()
    assert(M.pins, "Pinned restore requires NVIM_DOTFILES_RESTORE=1 and successful startup")
    validate_plugins()

    local config = require("lazy.core.config")
    local drift, builds = {}, {}
    for name, plugin in pairs(config.plugins) do
      if plugin.url and not is_pinned(plugin) then
        drift[#drift + 1] = name
      elseif plugin.build and not plugin._.cloned then
        builds[#builds + 1] = name
      end
    end

    -- Lazy already builds installed and changed plugins. Retry earlier failed
    -- builds only on checkouts known to be at the validated commit.
    if #drift > 0 then
      require("lazy").restore({ wait = true, show = false, plugins = drift })
    end
    if #builds > 0 then
      require("lazy").build({ wait = true, show = false, plugins = builds })
    end
    M.check_tasks("restore")

    for name, plugin in pairs(config.plugins) do
      assert(not plugin.url or is_pinned(plugin), "Restore pin mismatch: " .. name)
      -- Lazy repairs no local change and does not see a staged one.
      assert(not plugin.url or is_clean(plugin), "Restore left local changes: " .. name)
    end
    print("Restored Neovim plugins to canonical pins without changing the lockfile")
  end, debug.traceback)

  if not ok then
    vim.api.nvim_err_writeln(err)
    vim.cmd.cquit(1)
  end
  vim.cmd.qa()
end

return M
