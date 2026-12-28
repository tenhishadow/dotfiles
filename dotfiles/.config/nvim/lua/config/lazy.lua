-- lazy.nvim bootstrap and plugin loading.

local lazy_name = "lazy.nvim"
local lazy_repo = "https://github.com/folke/lazy.nvim.git"
local lazy_path = vim.fn.stdpath("data") .. "/lazy/" .. lazy_name
local lazy_lockfile = vim.fn.stdpath("config") .. "/lazy-lock.json"
local text = require("utils.text")
local restoring = vim.env.NVIM_DOTFILES_RESTORE == "1"
local ok_lock, pins = pcall(function()
  return vim.json.decode(table.concat(vim.fn.readfile(lazy_lockfile), "\n"))
end)
if not ok_lock or type(pins) ~= "table" then
  pins = {}
end
local spec = restoring and require("config.restore").prepare(pins) or "plugins"

local function has_ui()
  return #vim.api.nvim_list_uis() > 0
end

local function bootstrap_error(message, output)
  local lines = {
    { message .. "\n", "ErrorMsg" },
  }

  if output and output ~= "" then
    table.insert(lines, { output, "WarningMsg" })
  end

  if has_ui() then
    table.insert(lines, { "\nPress any key to exit..." })
  end

  vim.api.nvim_echo(lines, true, {})

  if has_ui() then
    vim.fn.getchar()
  end

  os.exit(1)
end

local function run_git(args)
  local output = vim.fn.system(args)
  if vim.v.shell_error ~= 0 then
    return false, output
  end
  return true, text.trim(output)
end

local function fs_stat(path)
  return (vim.uv or vim.loop).fs_stat(path)
end

local pin = pins[lazy_name]
local lazy_commit = type(pin) == "table" and type(pin.commit) == "string" and text.trim(pin.commit)
if lazy_commit == "" then
  lazy_commit = nil
end

if not fs_stat(lazy_path) then
  local clone_args = {
    "git",
    "clone",
    "--filter=blob:none",
  }

  if not lazy_commit then
    table.insert(clone_args, "--branch=stable")
  end

  table.insert(clone_args, lazy_repo)
  table.insert(clone_args, lazy_path)

  local ok, output = run_git(clone_args)
  if not ok then
    bootstrap_error("Failed to clone lazy.nvim:", output)
  end
end

if lazy_commit then
  local ok, current_commit = run_git({ "git", "-C", lazy_path, "rev-parse", "HEAD" })
  if not ok then
    bootstrap_error("Failed to inspect lazy.nvim checkout:", current_commit)
  end

  if current_commit ~= lazy_commit then
    local checkout = { "git", "-C", lazy_path, "checkout", "--detach", "--quiet", lazy_commit }
    local checkout_ok, checkout_output = run_git(checkout)

    if not checkout_ok then
      local fetch_ok, fetch_output = run_git({
        "git",
        "-C",
        lazy_path,
        "fetch",
        "--filter=blob:none",
        "origin",
        "+refs/heads/*:refs/remotes/origin/*",
      })

      if not fetch_ok then
        bootstrap_error("Failed to fetch pinned lazy.nvim commit:", fetch_output)
      end

      checkout_ok, checkout_output = run_git(checkout)
      if not checkout_ok then
        bootstrap_error("Failed to checkout pinned lazy.nvim commit:", checkout_output)
      end
    end
  end
end

if not fs_stat(lazy_path .. "/lua/lazy/init.lua") then
  bootstrap_error("lazy.nvim bootstrap checkout is incomplete:", lazy_path)
end

vim.opt.rtp:prepend(lazy_path)

-- Only the isolated dependency updater may publish pins. Scheduled restores
-- share one snapshot with bootstrap. Interactive sessions can reload the file.
local lock = require("lazy.manage.lock")
lock.update = function()
  lock._loaded = false
end
local get_pin = lock.get
lock.get = function(plugin)
  if restoring then
    return pins[plugin.name]
  end
  local entry = get_pin(plugin)
  -- Lazy's log writes the selected commit into this entry. Seed it only
  -- outside an active checkout, so new plugins still install from their specs.
  if not entry and not plugin._.working then
    entry = require("lazy.manage.git").info(plugin.dir)
    lock.lock[plugin.name] = entry
  end
  return entry
end

require("lazy").setup(spec, {
  lockfile = lazy_lockfile,
  -- Lazy only records process failures when output is captured.
  headless = { process = false },
  local_spec = false,
  install = {
    missing = true,
    colorscheme = { "gruvbox", "habamax" },
  },
  checker = {
    enabled = false,
    notify = false,
  },
  change_detection = {
    enabled = true,
    notify = false,
  },
  pkg = {
    sources = { "lazy", "packspec" },
  },
  rocks = {
    enabled = false,
  },
  performance = {
    rtp = {
      disabled_plugins = {
        "gzip",
        "netrwPlugin",
        "tarPlugin",
        "tohtml",
        "tutor",
        "zipPlugin",
      },
    },
  },
})
