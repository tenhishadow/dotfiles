-- Exercise scheduled restores against real Git fixtures without network access.
local workspace = vim.fn.tempname()

local function read(path)
  local file = assert(io.open(path, "rb"))
  local contents = file:read("*a")
  file:close()
  return contents
end

local function write(path, contents)
  vim.fn.mkdir(vim.fn.fnamemodify(path, ":h"), "p")
  local file = assert(io.open(path, "wb"))
  assert(file:write(contents))
  assert(file:close())
end

local function command(args)
  local argv = { "env", "GIT_CONFIG_GLOBAL=/dev/null", "GIT_CONFIG_NOSYSTEM=1", "GIT_CONFIG_COUNT=0" }
  vim.list_extend(argv, args)
  local output = vim.fn.system(argv)
  assert(vim.v.shell_error == 0, table.concat(args, " ") .. "\n" .. output)
  return vim.trim(output)
end

local function git(path, ...)
  local args = { "git", "-C", path }
  vim.list_extend(args, { ... })
  return command(args)
end

local function head(path)
  return git(path, "rev-parse", "HEAD")
end

local ok, err = xpcall(function()
  local expected_home = vim.fn.getcwd() .. "/.test/nvim/.home"
  assert(
    vim.fn.fnamemodify(vim.env.HOME, ":p") == vim.fn.fnamemodify(expected_home, ":p"),
    "Restore tests require the disposable Neovim HOME"
  )
  local source = vim.fn.getcwd() .. "/dotfiles/.config/nvim"
  assert(
    vim.fn.fnamemodify(vim.fn.stdpath("data"), ":p")
      == vim.fn.fnamemodify(vim.fn.getcwd() .. "/.test/nvim/.data/nvim", ":p"),
    "Restore tests require the disposable Neovim data directory"
  )
  local installed_lazy = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
  assert(vim.fn.isdirectory(installed_lazy .. "/.git") == 1, "Run the isolated cold restore first")
  local config = workspace .. "/config/nvim"
  local data = workspace .. "/data/nvim/lazy"
  local lazy_remote = workspace .. "/remotes/lazy.nvim"
  vim.fn.mkdir(workspace .. "/remotes", "p")
  vim.fn.mkdir(workspace .. "/home", "p")
  vim.fn.mkdir(data, "p")
  command({ "cp", "-a", installed_lazy, lazy_remote })
  git(lazy_remote, "remote", "set-url", "origin", "file://" .. lazy_remote)
  command({ "cp", "-a", lazy_remote, data .. "/lazy.nvim" })
  git(data .. "/lazy.nvim", "remote", "set-url", "origin", "https://github.com/folke/lazy.nvim.git")

  for _, path in ipairs({ "lua/config/lazy.lua", "lua/config/restore.lua", "lua/utils/text.lua" }) do
    write(config .. "/" .. path, read(source .. "/" .. path))
  end
  write(config .. "/init.lua", 'require("config.lazy")\n')
  local lock = {
    ["lazy.nvim"] = { branch = "main", commit = head(lazy_remote) },
  }
  local newer = {}
  local specs = {}
  for _, name in ipairs({ "restore-alpha", "restore-beta" }) do
    local remote = workspace .. "/remotes/" .. name
    command({ "git", "init", "--quiet", "--initial-branch=main", remote })
    git(remote, "config", "user.name", "Neovim fixture")
    git(remote, "config", "user.email", "fixture@example.invalid")
    git(remote, "config", "commit.gpgsign", "false")
    write(remote .. "/fixture.txt", "pinned\n")
    -- Lazy regenerates a tracked doc/tags, which must not count as a local change.
    if name == "restore-alpha" then
      write(remote .. "/doc/fixture.txt", "*restore-fixture*\n")
      write(remote .. "/doc/tags", "")
    end
    git(remote, "add", ".")
    git(remote, "commit", "--quiet", "-m", "Pinned fixture")
    lock[name] = { branch = "main", commit = head(remote) }
    write(remote .. "/fixture.txt", "newer\n")
    git(remote, "commit", "--quiet", "-am", "Newer fixture")
    newer[name] = head(remote)
    git(remote, "branch", "master")
    specs[#specs + 1] = { name = name, url = "file://" .. remote, lazy = true }
  end
  local alpha = data .. "/restore-alpha"
  local beta = data .. "/restore-beta"
  local plugin_file = config .. "/lua/plugins/init.lua"
  local function write_specs(build, prelude)
    specs[2].build = build
    write(plugin_file, (prelude or "") .. "return " .. vim.inspect(specs) .. "\n")
  end
  write_specs()
  command({ "git", "clone", "--quiet", "file://" .. workspace .. "/remotes/restore-alpha", alpha })
  git(alpha, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")
  local lockfile = config .. "/lazy-lock.json"
  local original = vim.json.encode(lock) .. "\n"
  write(workspace .. "/repository/lazy-lock.json", original)
  assert(vim.uv.fs_symlink(workspace .. "/repository/lazy-lock.json", lockfile))

  -- The outcome is true, or the reason that a refused restore must report.
  -- Without a session command, run the scheduled restore.
  local function restore(outcome, session)
    local output = vim.fn.system({
      "env",
      "HOME=" .. workspace .. "/home",
      "XDG_CONFIG_HOME=" .. workspace .. "/config",
      "XDG_DATA_HOME=" .. workspace .. "/data",
      "XDG_STATE_HOME=" .. workspace .. "/state",
      "XDG_CACHE_HOME=" .. workspace .. "/cache",
      "NVIM_APPNAME=nvim",
      "NVIM_DOTFILES_RESTORE=" .. (session and "0" or "1"),
      "NVIM_DOTFILES_DISABLE_PLUGINS=0",
      "NVIM_USE_MASON=off",
      "GIT_CONFIG_GLOBAL=/dev/null",
      "GIT_CONFIG_NOSYSTEM=1",
      "GIT_CONFIG_COUNT=1",
      "GIT_CONFIG_KEY_0=url.file://" .. lazy_remote .. ".insteadOf",
      "GIT_CONFIG_VALUE_0=https://github.com/folke/lazy.nvim.git",
      "GIT_ALLOW_PROTOCOL=file",
      "timeout",
      "30s",
      vim.v.progpath,
      "--headless",
      session or "+lua require('config.restore').run()",
      "+cquit",
    })
    local status = vim.v.shell_error
    assert(status ~= 124, "Restore fixture timed out:\n" .. output)
    assert((status == 0) == (outcome == true), "Unexpected restore exit " .. status .. ":\n" .. output)
    assert(
      outcome == true or output:find(outcome, 1, true),
      "Restore did not report: " .. tostring(outcome) .. "\n" .. output
    )
  end

  restore(true)
  assert(read(lockfile) == original, "Warm restore rewrote canonical lock metadata")
  assert(head(alpha) == lock["restore-alpha"].commit, "Installed drift was retained")
  assert(head(beta) == lock["restore-beta"].commit, "Missing plugin used a newer commit")
  -- Plugins that are at their pins need no network.
  assert(vim.uv.fs_rename(workspace .. "/remotes", workspace .. "/offline"))
  restore(true)
  assert(read(lockfile) == original, "Repeated restore rewrote the canonical lock")

  -- A pin without a declaration, such as a plugin gated by version, is unused.
  local undeclared = vim.deepcopy(lock)
  undeclared["restore-undeclared"] = { branch = "main", commit = string.rep("0", 40) }
  local undeclared_contents = vim.json.encode(undeclared)
  write(lockfile, undeclared_contents)
  restore(true)
  assert(read(lockfile) == undeclared_contents, "Restore removed an undeclared pin")
  assert(vim.fn.isdirectory(data .. "/restore-undeclared") == 0, "Restore installed an undeclared plugin")
  write(lockfile, original)

  -- A failed fetch must not build the stale checkout.
  git(beta, "checkout", "--quiet", "--detach", newer["restore-beta"])
  local record_build = "git rev-parse HEAD >>built"
  write_specs(record_build)
  restore("Plugin restore failed: restore-beta (fetch)")
  assert(vim.fn.filereadable(beta .. "/built") == 0, "Failed checkout still ran a build")
  assert(vim.uv.fs_rename(workspace .. "/offline", workspace .. "/remotes"))

  -- The pinned commit alone does not prove that the files are there, whether
  -- the deletion is staged or not.
  assert(vim.fn.delete(alpha .. "/fixture.txt") == 0)
  restore("Restore left local changes: restore-alpha")
  git(alpha, "rm", "--quiet", "--cached", "fixture.txt")
  restore("Restore left local changes: restore-alpha")
  git(alpha, "checkout", "HEAD", "--", "fixture.txt")

  -- The repository can also move while a cold restore starts. The build must see
  -- the validated pin, and a failed build must fail this restore and the next one.
  local moved = vim.deepcopy(lock)
  moved["restore-beta"].commit = newer["restore-beta"]
  local moved_contents = vim.json.encode(moved) .. "\n"
  write(workspace .. "/moved.json", moved_contents)
  local move_lock = ("assert(vim.uv.fs_copyfile(%q, %q))\n"):format(workspace .. "/moved.json", lockfile)
  for _, build in ipairs({ record_build, "echo failed; exit 1" }) do
    local succeeds = build == record_build
    write_specs(build, move_lock)
    assert(vim.fn.delete(beta, "rf") == 0)
    for _ = 1, 2 do
      restore(succeeds or "Plugin restore failed: restore-beta (build)")
      write(lockfile, original)
    end
    if succeeds then
      assert(read(beta .. "/built") == (lock["restore-beta"].commit .. "\n"):rep(2), "Unexpected build commits")
    end
  end
  write_specs()

  -- An ordinary start installs missing plugins without publishing checkout drift.
  git(alpha, "checkout", "--quiet", "--detach", newer["restore-alpha"])
  assert(vim.fn.delete(beta, "rf") == 0)
  restore(true, "+qa")
  assert(read(lockfile) == original, "Ordinary start rewrote the canonical lock")
  assert(vim.fn.getftype(lockfile) == "link", "Ordinary start replaced the lockfile symlink")
  assert(head(beta) == lock["restore-beta"].commit, "Ordinary start ignored a pin")
  assert(vim.fn.delete(beta, "rf") == 0)

  -- The repository can move while a session is open.
  restore(
    true,
    ("+lua assert(vim.uv.fs_copyfile(%q, %q)); require('lazy').restore({ wait = true, show = false }); vim.cmd.qa()"):format(
      workspace .. "/moved.json",
      lockfile
    )
  )
  assert(head(beta) == newer["restore-beta"], "A running session restored outdated pins")
  assert(head(alpha) == lock["restore-alpha"].commit, "A running session kept checkout drift")
  assert(read(lockfile) == moved_contents, "Restore in a session rewrote the canonical lock")
  -- The Lazy log lets a user restore a selected commit without a published pin.
  local missing_pin = vim.deepcopy(lock)
  missing_pin["restore-beta"] = nil
  local unpinned = vim.json.encode(missing_pin)
  write(lockfile, unpinned)
  assert(vim.fn.delete(beta, "rf") == 0)
  restore(true, "+qa")
  assert(read(beta .. "/fixture.txt") == "newer\n", "Cold start left an unpinned plugin empty")
  restore(
    true,
    ([=[+lua
    local plugin = require("lazy.core.config").plugins["restore-beta"]
    local view = { render = { get_plugin = function() return plugin end } }
    local done = false
    vim.api.nvim_create_autocmd("User", {pattern = "LazyRestore", callback = function() done = true end})
    require("lazy.view").restore(view, {commit = %q})
    assert(vim.wait(5000, function() return done end))
    vim.cmd.qa()
  ]=]):format(lock["restore-beta"].commit:sub(1, 7))
  )
  assert(head(beta) == lock["restore-beta"].commit, "Lazy ignored the selected commit")
  assert(read(lockfile) == unpinned, "Lazy published an unpinned plugin")
  write(lockfile, original)
  git(alpha, "checkout", "--quiet", "--detach", newer["restore-alpha"])
  assert(vim.fn.delete(beta, "rf") == 0)
  write(plugin_file, "return { invalid Lua\n")
  restore("Cannot restore invalid plugin specs")
  assert(read(lockfile) == original, "Invalid plugin specs rewrote the canonical lock")
  assert(head(alpha) == newer["restore-alpha"], "Invalid specs changed installed plugins")
  assert(vim.fn.isdirectory(beta) == 0, "Invalid specs installed a plugin")
  write_specs()

  assert(vim.fn.delete(lockfile) == 0)
  restore("Missing lazy.nvim restore pin")
  assert(vim.fn.filereadable(lockfile) == 0, "Missing canonical lockfile was generated")
  assert(vim.fn.isdirectory(beta) == 0, "Missing lockfile installed an unpinned plugin")
  local malformed_pin = vim.deepcopy(lock)
  malformed_pin["restore-beta"].commit = "invalid"
  local missing_bootstrap = vim.deepcopy(lock)
  missing_bootstrap["lazy.nvim"] = nil
  for _, case in ipairs({
    { "{ invalid json\n", "Missing lazy.nvim restore pin" },
    { unpinned, "Plugin has no restore pin: restore-beta" },
    { vim.json.encode(malformed_pin), "Invalid restore pin: restore-beta" },
    { vim.json.encode(missing_bootstrap), "Missing lazy.nvim restore pin" },
  }) do
    local contents, reason = unpack(case)
    write(lockfile, contents)
    restore(reason)
    assert(read(lockfile) == contents, "Rejected lockfile was rewritten")
    assert(head(alpha) == newer["restore-alpha"], "Invalid pins changed installed plugins")
    assert(vim.fn.isdirectory(beta) == 0, "Invalid pins installed an unpinned plugin")
  end

  local unavailable = vim.deepcopy(lock)
  unavailable["restore-beta"].commit = string.rep("0", 40)
  local unavailable_contents = vim.json.encode(unavailable)
  write(lockfile, unavailable_contents)
  restore("Plugin restore failed: restore-beta (checkout)")
  assert(read(lockfile) == unavailable_contents, "Failed Git checkout rewrote the canonical lock")
  assert(vim.fn.delete(beta, "rf") == 0)
  assert(vim.fn.delete(workspace .. "/remotes/restore-beta", "rf") == 0)
  git(alpha, "checkout", "--quiet", "--detach", newer["restore-alpha"])
  restore("Plugin was not installed: restore-beta")
  assert(head(alpha) == lock["restore-alpha"].commit, "One failed plugin blocked the other pins")

  assert(vim.fn.delete(config .. "/init.lua") == 0)
  assert(vim.fn.delete(config .. "/lua/config/restore.lua") == 0)
  restore("module 'config.restore' not found")
  assert(read(lockfile) == unavailable_contents, "Missing restore module changed the canonical lock")
end, debug.traceback)

vim.fn.delete(workspace, "rf")
if not ok then
  vim.api.nvim_err_writeln(err)
  vim.cmd.cquit(1)
end
print("Pinned restore regressions passed without network access")
vim.cmd.qa()
