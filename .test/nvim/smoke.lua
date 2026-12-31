-- Headless smoke tests for Neovim config.

vim.o.swapfile = false

local function log(msg)
  vim.api.nvim_echo({ { msg } }, true, {})
end

local errors = {}

-- Counted per kind, so a green run also shows how much of it was skipped.
local results = {}

local function record(kind, result, detail)
  results[kind] = results[kind] or {}
  results[kind][result] = (results[kind][result] or 0) + 1
  log(("%s: %s %s"):format(kind, result, detail))
end

if string.lower(vim.env.NVIM_TS_INSTALL or "auto") == "required" then
  local marker = vim.fn.stdpath("state") .. "/treesitter_install_ok"
  if vim.fn.filereadable(marker) ~= 1 then
    table.insert(errors, "Required Tree-sitter install marker is missing")
  end
end

local function add_error(msg)
  table.insert(errors, msg)
end

local expected_home = vim.fn.fnamemodify(vim.fn.getcwd() .. "/.test/nvim/.home", ":p")
local actual_home = vim.fn.fnamemodify(vim.env.HOME or "", ":p")
if actual_home ~= expected_home then
  add_error("Neovim test HOME is not isolated: " .. actual_home)
end

local function safe_require(name)
  local ok, mod = pcall(require, name)
  if ok then
    return mod
  end
  return nil
end

local executable_utils = safe_require("utils.executable")
local keymaps_spec = safe_require("config.keymaps_spec")

local function has_any(cmds)
  if executable_utils and executable_utils.has_any then
    return executable_utils.has_any(cmds)
  end
  for _, cmd in ipairs(cmds or {}) do
    if vim.fn.executable(cmd) == 1 then
      return true
    end
  end
  return false
end

local base_root = vim.fn.getcwd() .. "/.test/nvim"

local function fixture_path(spec)
  local root = base_root .. "/" .. spec.name
  local file_path = root .. "/" .. spec.path
  return root, file_path
end

local function path_exists(path)
  return vim.fn.isdirectory(path) == 1 or vim.fn.filereadable(path) == 1
end

local function open_file(path)
  vim.cmd("edit " .. vim.fn.fnameescape(path))
  if vim.bo.filetype == "" then
    vim.cmd("filetype detect")
  end
  return vim.api.nvim_get_current_buf()
end

local function ft_label(expected)
  if type(expected) == "string" then
    return expected
  end
  return table.concat(expected, "|")
end

local function ft_matches(actual, expected)
  if type(expected) == "string" then
    return actual == expected
  end
  for _, ft in ipairs(expected) do
    if actual == ft then
      return true
    end
  end
  return false
end

local function get_clients(bufnr)
  if not vim.lsp then
    return {}
  end
  if vim.lsp.get_clients then
    return vim.lsp.get_clients({ bufnr = bufnr })
  end
  return vim.lsp.get_active_clients({ bufnr = bufnr })
end

local function get_matching_client(bufnr, expected)
  local clients = get_clients(bufnr)
  if not expected or #expected == 0 then
    return clients[1]
  end
  for _, c in ipairs(clients) do
    for _, name in ipairs(expected) do
      if c.name == name then
        return c
      end
    end
  end
end

local function wait_for_lsp(bufnr, expected)
  local client
  vim.wait(8000, function()
    client = get_matching_client(bufnr, expected)
    return client ~= nil
  end, 100)
  return client
end

local function pick_candidate(candidates)
  for _, cand in ipairs(candidates or {}) do
    if has_any(cand.binaries or {}) then
      return cand
    end
  end
  return nil
end

local function find_needle_position(bufnr, needle)
  local lines = vim.api.nvim_buf_get_lines(bufnr, 0, -1, false)
  for i, line in ipairs(lines) do
    local s = string.find(line, needle, 1, true)
    if s then
      return { line = i - 1, character = s - 1 }
    end
  end
  return nil
end

local function lsp_supports(client, method)
  if not client then
    return false
  end
  if client.supports_method then
    return client:supports_method(method)
  end
  local caps = client.server_capabilities or {}
  if method == "textDocument/hover" then
    return caps.hoverProvider
  end
  if method == "textDocument/definition" then
    return caps.definitionProvider
  end
  if method == "textDocument/documentSymbol" then
    return caps.documentSymbolProvider
  end
  return true
end

local function mapping(bufnr, keymap, mode)
  return vim.api.nvim_buf_call(bufnr, function()
    return vim.fn.maparg(keymap.lhs, mode, false, true)
  end)
end

local function check_keymaps(maps, label, bufnr)
  local other = bufnr and vim.api.nvim_create_buf(false, true)
  for _, keymap in ipairs(maps) do
    for _, mode in ipairs(vim.iter({ keymap.mode }):flatten():totable()) do
      local map = mapping(bufnr or 0, keymap, mode)
      if map.desc ~= keymap.desc or map.buffer ~= (bufnr and 1 or 0) then
        add_error(
          ("Missing %s keymap for %s: %s in mode %s"):format(bufnr and "local" or "global", label, keymap.lhs, mode)
        )
      end
      if other and mapping(other, keymap, mode).desc == keymap.desc then
        add_error(("Keymap leaked outside %s: %s in mode %s"):format(label, keymap.lhs, mode))
      end
    end
  end
  if other then
    vim.api.nvim_buf_delete(other, { force = true })
  end
end

local function run_keymap_checks()
  for _, section in ipairs(keymaps_spec.sections) do
    if section.name ~= "LSP" and section.name ~= "Git" then
      check_keymaps(section.maps, section.name)
    end
  end

  -- GitSigns can still be reading the index after the first mapping appears.
  -- The harness owns this directory until the editor exits.
  local root = assert(vim.env.NVIM_GIT_FIXTURE)
  assert(vim.fn.mkdir(root) == 1, "Cannot create Git fixture")
  assert(vim.fn.writefile({ "tracked" }, root .. "/tracked.txt") == 0)
  for _, args in ipairs({ { "init", "--quiet" }, { "add", "tracked.txt" } }) do
    local output = vim.fn.system(vim.list_extend({ "git", "-C", root }, args))
    assert(vim.v.shell_error == 0, "Git fixture setup failed: " .. output)
  end
  local bufnr = open_file(root .. "/tracked.txt")
  vim.wait(5000, function()
    return mapping(bufnr, keymaps_spec.git[1], "n").buffer == 1
  end, 10)
  check_keymaps(keymaps_spec.git, "Git", bufnr)
  vim.api.nvim_buf_delete(bufnr, { force = true })
end

-- Servers that answered a request with content from the open file.
local answered_servers = {}

local function run_lsp_request(bufnr, client, test)
  local req = test.lsp.request
  if not req then
    return
  end
  local method = req.method or "textDocument/hover"
  local function request_fail(reason)
    if req.required then
      add_error("LSP request " .. reason .. " for " .. test.name .. ": " .. method)
    else
      record("LSP request", "skip", test.name .. " (" .. reason .. ": " .. method .. ")")
    end
  end
  if not lsp_supports(client, method) then
    if req.required then
      add_error("LSP method not supported for " .. test.name .. ": " .. method)
    end
    return
  end
  local pos = req.position
  if not pos and req.needle then
    pos = find_needle_position(bufnr, req.needle)
  end
  if not pos then
    request_fail("position not found")
    return
  end
  local util = vim.lsp.util
  if not util or not util.make_position_params then
    request_fail("util unavailable")
    return
  end
  local enc = client.offset_encoding or "utf-16"
  local ok_params, params = pcall(util.make_position_params, 0, enc)
  if not ok_params then
    ok_params, params = pcall(util.make_position_params)
  end
  if not ok_params or type(params) ~= "table" then
    request_fail("position params failed")
    return
  end
  params.textDocument = util.make_text_document_params(bufnr)
  params.position = pos
  -- A non-empty result is not enough: lua_ls answers "Workspace loading" while
  -- it indexes the project.
  local answered = vim.wait(30000, function()
    local reply = client:request_sync(method, params, 2000, bufnr)
    return reply ~= nil and vim.inspect(reply.result):find(req.needle, 1, true) ~= nil
  end, 200)
  if not answered then
    request_fail("returned no result for " .. req.needle)
    return
  end
  answered_servers[client.name] = true
  record("LSP request", "answered", test.name .. " (" .. client.name .. ": " .. method .. ")")
end

local function get_path(tbl, path)
  local value = tbl
  for _, key in ipairs(path) do
    if type(value) ~= "table" then
      return nil
    end
    value = value[key]
  end
  return value
end

-- Compare values of the attached client's effective configuration, so a
-- merge in config.lsp cannot silently drop an option the server must receive.
local function run_lsp_config_checks(client, test)
  for _, check in ipairs(test.lsp.config or {}) do
    local actual = get_path(client.config, check.path)
    if not vim.deep_equal(actual, check.value) then
      add_error(
        ("LSP config %s for %s: expected %s, got %s"):format(
          table.concat(check.path, "."),
          test.name,
          vim.inspect(check.value),
          vim.inspect(actual)
        )
      )
    end
  end
end

local function run_lsp(test, bufnr)
  if not test.lsp or not test.lsp.candidates then
    return
  end
  local cand = pick_candidate(test.lsp.candidates)
  if not cand then
    record("LSP", "skip", test.name .. " (no healthy binaries)")
    return
  end
  local expected = cand.servers or {}
  local client = wait_for_lsp(bufnr, expected)
  if not client then
    local label = #expected > 0 and table.concat(expected, "/") or "any"
    add_error("LSP not attached for " .. test.name .. " (expected: " .. label .. ")")
    return
  end
  record("LSP", "attached", test.name .. " (" .. table.concat(expected, "/") .. ")")
  check_keymaps(keymaps_spec.lsp, test.name, bufnr)
  run_lsp_config_checks(client, test)
  run_lsp_request(bufnr, client, test)
  return client
end

local function run_format(bufnr, test)
  local conform = safe_require("conform")
  if not conform or type(conform.list_formatters) ~= "function" then
    return
  end
  -- Conform lists only installed formatters here.
  local formatters = conform.list_formatters(bufnr)
  if #formatters == 0 then
    if #conform.list_formatters_for_buffer(bufnr) > 0 then
      record("Format", "skip", test.name .. " (no available formatter)")
    end
    return
  end
  for _, f in ipairs(formatters) do
    local config = conform.get_formatter_config(f.name, bufnr)
    if config and not config.stdin then
      -- A killed formatter must not leave scratch files beside tracked fixtures.
      conform.formatters[f.name] = vim.tbl_extend("force", config, {
        inherit = false,
        tmpfile_format = vim.fn.stdpath("cache") .. "/conform/.conform.$RANDOM.$FILENAME",
      })
    end
  end
  local completed = false
  local ok, err = pcall(conform.format, { bufnr = bufnr, async = false, quiet = true }, function(format_error)
    completed = true
    if format_error then
      add_error("Formatter failed for " .. test.name .. ": " .. format_error)
    end
  end)
  if not ok then
    add_error("Formatter failed for " .. test.name .. ": " .. tostring(err))
  elseif not completed then
    add_error("Formatter did not complete for " .. test.name)
  else
    record("Format", "ran", test.name)
    vim.bo[bufnr].modified = false
  end
end

local function run_markdown_scope_test()
  if not has_any({ "markdownlint-cli2" }) then
    if vim.env.CI == "true" then
      add_error("Markdown save checks require markdownlint-cli2 in CI")
    end
    return
  end
  local root = vim.fn.tempname()
  vim.fn.mkdir(root, "p")
  vim.fn.writefile({ 'globs: ["**/*.md"]', "fix: true" }, root .. "/.markdownlint-cli2.yaml")
  vim.fn.writefile({ "#Selected" }, root .. "/selected.md")
  vim.fn.writefile({ "#Untouched" }, root .. "/unrelated.md")
  local cwd = vim.fn.getcwd()
  vim.cmd("lcd " .. vim.fn.fnameescape(root))
  local bufnr = open_file(root .. "/selected.md")
  -- Vimwiki can own Markdown buffers; select the actual Markdown formatter here.
  vim.bo[bufnr].filetype = "markdown"
  vim.cmd("write")
  local diagnosed = vim.wait(5000, function()
    for _, diagnostic in ipairs(vim.diagnostic.get(bufnr)) do
      if diagnostic.source == "markdownlint" and diagnostic.message:find("MD018", 1, true) then
        return true
      end
    end
    return false
  end, 10)
  if not diagnosed then
    add_error("Markdown save did not report the missing heading space")
  end
  if
    vim.api.nvim_buf_get_lines(bufnr, 0, 1, false)[1] ~= "#Selected"
    or vim.fn.readfile(root .. "/selected.md")[1] ~= "#Selected"
    or vim.fn.readfile(root .. "/unrelated.md")[1] ~= "#Untouched"
  then
    add_error("Markdown save modified content through configured fixes or globs")
  end
  run_format(bufnr, { name = "Markdown file scope" })
  if vim.api.nvim_buf_get_lines(bufnr, 0, 1, false)[1] ~= "# Selected" then
    add_error("Markdown formatter did not fix the selected buffer")
  end
  if vim.fn.readfile(root .. "/unrelated.md")[1] ~= "#Untouched" then
    add_error("Markdown formatter modified an unrelated file through configured globs")
  end
  vim.bo[bufnr].modified = false
  pcall(vim.api.nvim_buf_delete, bufnr, { force = true })
  vim.cmd("lcd " .. vim.fn.fnameescape(cwd))
  vim.fn.delete(root, "rf")
end

local function run_lint(bufnr, test)
  local lint = safe_require("lint")
  if not lint or type(lint.try_lint) ~= "function" then
    return
  end
  local ft = vim.bo[bufnr].filetype
  local linters = lint.linters_by_ft and lint.linters_by_ft[ft] or nil
  if not linters or #linters == 0 then
    return
  end
  local ok, err = pcall(lint.try_lint)
  if not ok then
    add_error("Lint failed for " .. test.name .. ": " .. tostring(err))
  end
end

local function run_treesitter(bufnr, test)
  if not test.treesitter then
    return
  end
  local strict = vim.fn.filereadable(vim.fn.stdpath("state") .. "/treesitter_install_ok") == 1
  local ts = test.treesitter
  local ok_parsers, parsers = pcall(require, "nvim-treesitter.parsers")
  if not ok_parsers then
    if strict then
      add_error("Treesitter not available for " .. test.name)
    else
      record("Treesitter", "skip", test.name .. " (module missing)")
    end
    return
  end
  local ft
  if type(ts) == "table" then
    ft = ts.ft
  end
  if not ft or ft == "" then
    ft = vim.bo[bufnr].filetype
  end
  local lang
  if parsers.ft_to_lang then
    lang = parsers.ft_to_lang(ft)
  elseif parsers.get_buf_lang then
    lang = parsers.get_buf_lang(bufnr)
  end
  if not lang or lang == "" then
    lang = ft
  end
  if parsers.has_parser and not parsers.has_parser(lang) then
    if strict then
      add_error("Treesitter parser missing for " .. test.name .. " (" .. lang .. ")")
    else
      record("Treesitter", "skip", test.name .. " (missing parser: " .. lang .. ")")
    end
    return
  end
  -- A missing parser raises an error or, since Neovim 0.12, returns nil.
  local ok_parser, parser = pcall(vim.treesitter.get_parser, bufnr, lang)
  if not (ok_parser and parser) then
    if strict then
      add_error("Treesitter parser failed for " .. test.name .. " (" .. lang .. ")")
    else
      record("Treesitter", "skip", test.name .. " (parser failed: " .. lang .. ")")
    end
  elseif not vim.treesitter.highlighter.active[bufnr] then
    add_error("Treesitter highlighting is inactive for " .. test.name .. " (" .. lang .. ")")
  else
    record("Treesitter", "active", test.name .. " (" .. lang .. ")")
  end
  -- The parsers of these two languages indent worse than the bundled rules.
  if (lang == "python" or lang == "yaml") and vim.bo[bufnr].indentexpr:find("nvim-treesitter", 1, true) then
    add_error("Treesitter indentation is active for " .. test.name)
  end
end

local function run_vimwiki_command_check()
  local ok_lazy_config, lazy_config = pcall(require, "lazy.core.config")
  if not ok_lazy_config then
    add_error("Lazy config unavailable for Vimwiki command check")
    return
  end

  local plugin = lazy_config.plugins.vimwiki
  if not plugin then
    add_error("Vimwiki plugin metadata unavailable")
    return
  end
  if plugin._ and plugin._.loaded then
    add_error("Vimwiki loaded before its command trigger")
  end
  if vim.fn.exists(":VimwikiIndex") == 0 then
    add_error("VimwikiIndex lazy command is not registered before plugin load")
  end

  local wiki_root = vim.fn.tempname()
  if vim.fn.mkdir(wiki_root, "p") == 0 then
    add_error("Failed to create Vimwiki command fixture")
    return
  end

  vim.g.vimwiki_global_ext = 0
  vim.g.vimwiki_list = {
    {
      path = wiki_root .. "/",
      syntax = "default",
      ext = ".wiki",
    },
  }

  local ok_command, command_error = pcall(vim.cmd, "VimwikiIndex")
  if not ok_command then
    add_error("VimwikiIndex command failed: " .. tostring(command_error))
  else
    if not (plugin._ and plugin._.loaded) then
      add_error("VimwikiIndex did not load the Vimwiki plugin")
    end

    local expected_path = vim.fn.fnamemodify(wiki_root .. "/index.wiki", ":p")
    local actual_path = vim.fn.fnamemodify(vim.api.nvim_buf_get_name(0), ":p")
    if actual_path ~= expected_path then
      add_error("VimwikiIndex opened unexpected path: " .. actual_path)
    end
    if vim.bo.filetype ~= "vimwiki" then
      add_error("VimwikiIndex opened buffer with filetype: " .. vim.bo.filetype)
    end
  end

  local bufnr = vim.api.nvim_get_current_buf()
  vim.bo[bufnr].modified = false
  pcall(vim.api.nvim_buf_delete, bufnr, { force = true })
  vim.fn.delete(wiki_root, "rf")
end

local function run_lazy_option_checks()
  local ok_lazy_config, lazy_config = pcall(require, "lazy.core.config")
  if not ok_lazy_config then
    add_error("Lazy config unavailable for option checks")
    return
  end
  -- The update checker would poll every plugin repository in the background.
  local checker = lazy_config.options and lazy_config.options.checker or {}
  if checker.enabled ~= false then
    add_error("lazy.nvim update checker is enabled")
  end
  -- Resolve the upgrade gates without installing Mason tools or moving pins.
  local mode = vim.env.NVIM_USE_MASON
  vim.env.NVIM_USE_MASON = "auto"
  local upgrade = require("lazy.core.plugin").Spec.new({
    { import = "plugins" },
    { "folke/lazy.nvim" },
    { "editorconfig/editorconfig-vim", enabled = true, lazy = true, optional = true },
  })
  vim.env.NVIM_USE_MASON = mode
  assert(upgrade:report() == 0, "Cannot resolve upgrade plugin specs")
  for name in pairs(vim.json.decode(table.concat(vim.fn.readfile(lazy_config.options.lockfile), "\n"))) do
    if not upgrade.plugins[name] then
      add_error("Pinned plugin excluded from upgrade: " .. name)
    end
  end
end

local function run_plugin_checks()
  local ok_lazy, lazy = pcall(require, "lazy")
  if not ok_lazy then
    add_error("Lazy not available")
    return
  end

  local mason_utils = safe_require("utils.mason")
  local mason_mode = mason_utils and mason_utils.resolve_mode() or "off"

  local plugin_cmds = {
    { plugin = "neo-tree.nvim", cmds = { "Neotree" } },
    { plugin = "gitsigns.nvim", cmds = { "Gitsigns" } },
    { plugin = "which-key.nvim", cmds = { "WhichKey" } },
    { plugin = "undotree", cmds = { "UndotreeToggle" } },
    { plugin = "fzf.vim", cmds = { "Files", "Rg", "Buffers" } },
    { plugin = "conform.nvim", cmds = { "ConformInfo", "Format" } },
    { plugin = "nvim-lint", cmds = { "DotfilesLintManual" } },
    { plugin = "mason.nvim", cmds = mason_mode ~= "off" and { "Mason" } or {} },
    { plugin = "nvim-treesitter", cmds = {} },
  }

  local names = {}
  for _, item in ipairs(plugin_cmds) do
    table.insert(names, item.plugin)
  end
  pcall(lazy.load, { plugins = names })

  local function has_command(cmd)
    return vim.fn.exists(":" .. cmd) > 0
  end

  for _, item in ipairs(plugin_cmds) do
    for _, cmd in ipairs(item.cmds or {}) do
      if not has_command(cmd) then
        add_error("Missing command: " .. cmd .. " (plugin: " .. item.plugin .. ")")
      end
    end
  end

  local modules = { "conform", "lint", "gitsigns" }
  for _, mod in ipairs(modules) do
    if not safe_require(mod) then
      add_error("Missing module: " .. mod)
    end
  end

  for _, cmd in ipairs({
    "DotfilesKubeconform",
    "DotfilesHelmLint",
    "DotfilesKustomizeBuild",
    "DotfilesTerraformValidate",
    "DotfilesTofuValidate",
    "DotfilesTrivyConfig",
    "DotfilesGitleaksDetect",
    "DotfilesSemgrep",
  }) do
    if not has_command(cmd) then
      add_error("Missing manual command: " .. cmd)
    end
  end

  if not vim.g.mkdp_filetypes or vim.g.mkdp_filetypes == "" then
    add_error("Missing markdown-preview config (mkdp_filetypes)")
  end

  local ok_lazy_config, lazy_config = pcall(require, "lazy.core.config")
  local markdown_preview = ok_lazy_config and lazy_config.plugins["markdown-preview.nvim"] or nil
  if markdown_preview and markdown_preview.dir then
    local platform = "linux"
    if vim.fn.has("win32") == 1 or vim.fn.has("win64") == 1 then
      platform = "win"
    elseif vim.fn.has("mac") == 1 or vim.fn.has("macvim") == 1 then
      platform = vim.fn.system("arch"):match("arm64") and "macos-arm64" or "macos"
    end

    local binary = markdown_preview.dir .. "/app/bin/markdown-preview-" .. platform
    if platform == "win" then
      binary = binary .. ".exe"
    end

    local node_tslib = markdown_preview.dir .. "/app/node_modules/tslib/package.json"
    if vim.fn.executable(binary) ~= 1 and vim.fn.filereadable(node_tslib) ~= 1 then
      add_error("markdown-preview runtime missing: " .. binary .. " or " .. node_tslib)
    end
  else
    add_error("markdown-preview plugin metadata unavailable")
  end

  local stats = lazy.stats and lazy.stats() or nil
  if not stats or not stats.count or stats.count == 0 then
    add_error("Lazy stats unavailable")
  end
end

local function run_tool_inventory_checks()
  local languages = safe_require("config.languages")
  if not languages then
    return
  end

  if safe_require("conform") then
    for filetype, formatters in pairs(languages.formatters_by_ft or {}) do
      for _, formatter in ipairs(formatters) do
        local ok = pcall(require, "conform.formatters." .. formatter)
        if not ok then
          add_error("Unknown Conform formatter for " .. filetype .. ": " .. formatter)
        end
      end
    end
  end

  if safe_require("lint") then
    for inventory_name, inventory in pairs({
      auto = languages.auto_linters_by_ft or languages.linters_by_ft or {},
      manual = languages.manual_linters_by_ft or {},
    }) do
      for filetype, linters in pairs(inventory) do
        for _, spec in ipairs(linters) do
          local ok = pcall(require, "lint.linters." .. spec.name)
          if not ok then
            add_error("Unknown " .. inventory_name .. " linter for " .. filetype .. ": " .. spec.name)
          end
        end
      end
    end
  end
end

local function run_save_behavior_checks()
  local ok_autocmds, conform_autocmds = pcall(vim.api.nvim_get_autocmds, {
    group = "Conform",
    event = "BufWritePre",
  })
  if ok_autocmds and #conform_autocmds > 0 then
    add_error("Conform format-on-save must stay disabled")
  end

  if vim.g.strip_whitespace_on_save ~= nil and vim.g.strip_whitespace_on_save ~= 0 then
    add_error("Whitespace stripping on save must stay disabled")
  end

  local cases = {
    {
      name = "yaml",
      path = "preserve.yaml",
      lines = {
        "apiVersion: v1",
        "kind: ConfigMap",
        "metadata:",
        "  name: preserve",
        "data:",
        "  # disabled: true  ",
        "  key: value  ",
        "  script: |",
        "    echo keep  ",
        "    # commented line  ",
      },
    },
    {
      name = "lua",
      path = "init.lua",
      lines = {
        "local value = true  ",
        "-- local disabled = false  ",
        "return value  ",
      },
    },
    {
      name = "python",
      path = "main.py",
      lines = {
        "value = True  ",
        "# value = False  ",
        "print(value)  ",
      },
    },
    {
      name = "shell",
      path = "script.sh",
      lines = {
        "#!/usr/bin/env bash",
        "set -euo pipefail  ",
        "# echo disabled  ",
        "echo enabled  ",
      },
    },
    {
      name = "go",
      path = "main.go",
      lines = {
        "package main",
        "",
        "func main() {  ",
        '\t// println("disabled")  ',
        '\tprintln("enabled")  ',
        "}  ",
      },
    },
    {
      name = "terraform",
      path = "main.tf",
      lines = {
        'resource "null_resource" "example" {  ',
        "  # triggers = {}  ",
        "}  ",
      },
    },
    {
      name = "json",
      path = "config.json",
      lines = {
        "{",
        '  "enabled": true  ',
        "}  ",
      },
    },
    {
      name = "markdown",
      path = "README.md",
      lines = {
        "# Title  ",
        "",
        "<!-- hidden comment -->  ",
        "Text with two trailing spaces.  ",
      },
    },
  }

  for _, case in ipairs(cases) do
    local root = vim.fn.tempname()
    if vim.fn.mkdir(root, "p") == 0 then
      add_error("Failed to create save behavior fixture for " .. case.name)
      return
    end

    local path = root .. "/" .. case.path
    if vim.fn.writefile(case.lines, path) ~= 0 then
      add_error("Failed to write save behavior fixture for " .. case.name)
      vim.fn.delete(root, "rf")
      return
    end

    local expected = table.concat(vim.fn.readfile(path, "b"), "\n")
    local bufnr = open_file(path)
    vim.cmd("write")
    local actual = table.concat(vim.fn.readfile(path, "b"), "\n")

    if actual ~= expected then
      add_error("Save modified " .. case.name .. " content")
    end

    vim.bo[bufnr].modified = false
    pcall(vim.api.nvim_buf_delete, bufnr, { force = true })
    vim.fn.delete(root, "rf")
  end
end

local function run_mason_utils_tests()
  local mason_utils = safe_require("utils.mason")
  if not mason_utils then
    return
  end

  if mason_utils.resolve_mode("auto") ~= "auto" then
    add_error("Mason mode parse failed for auto")
  end
  if mason_utils.resolve_mode("1") ~= "always" then
    add_error("Mason mode parse failed for always")
  end
  if mason_utils.resolve_mode("") ~= "off" then
    add_error("Mason mode parse failed for off")
  end

  local missing = mason_utils.filter_missing(
    { "present", "absent" },
    { present = "present", absent = "absent" },
    function(cmd)
      return cmd == "present"
    end
  )
  if #missing ~= 1 or missing[1] ~= "absent" then
    add_error("Mason missing filter failed")
  end

  local missing_alias = mason_utils.filter_missing({ "alias" }, { alias = { "bin-a", "bin-b" } }, function(cmd)
    return cmd == "bin-b"
  end)
  if #missing_alias ~= 0 then
    add_error("Mason missing filter failed for aliases")
  end
end

local function run_executable_utils_tests()
  if not executable_utils or not executable_utils.command_available then
    return
  end

  local available = executable_utils.command_available("present", {
    is_executable = function(cmd)
      return cmd == "present"
    end,
    runner = function(cmd, probe)
      return cmd == "present" and probe[1] == "--version"
    end,
    probe = { "--version" },
  })
  if not available then
    add_error("Executable availability probe failed")
  end

  local unavailable = executable_utils.command_available("broken", {
    is_executable = function(cmd)
      return cmd == "broken"
    end,
    runner = function()
      return false
    end,
    probe = { "--version" },
  })
  if unavailable then
    add_error("Executable availability accepted a broken command")
  end
end

-- Ask the server itself: names alone do not tell Helm values from a manifest.
local function run_yaml_schema_checks()
  if not has_any({ "yaml-language-server" }) then
    record("YAML schema", "skip", "(no yaml-language-server)")
    return
  end
  local root = vim.fn.tempname()
  local dir = root .. "/k8s/"
  vim.fn.mkdir(dir .. "my (old) chart", "p")
  vim.fn.mkdir(dir .. "myoldchart", "p")
  vim.fn.writefile({ "apiVersion: v2", "name: demo", "version: 0.1.0" }, dir .. "my (old) chart/Chart.yaml")
  vim.fn.writefile({ "replicaCount: 1" }, dir .. "my (old) chart/values.yaml")
  for _, name in ipairs({ "values-api.yaml", "myoldchart/values.yaml" }) do
    vim.fn.writefile({ "apiVersion: v1", "kind: ConfigMap" }, dir .. name)
  end

  -- The values file joins a running server, whose schemas must then still
  -- apply to the manifest.
  for _, case in ipairs({
    { "values-api.yaml", true },
    { "my (old) chart/values.yaml", false },
    { "myoldchart/values.yaml", true },
  }) do
    local name, expected = unpack(case)
    local bufnr = open_file(dir .. name)
    local client = wait_for_lsp(bufnr, { "yamlls" })
    if client then
      -- Exercise real association priorities with local schema content.
      client.handlers["vscode/content"] = function()
        return "{}"
      end
      client:notify("yaml/registerContentRequest", {})
    end
    local settled = client
      and vim.wait(10000, function()
        local reply = client:request_sync("yaml/get/jsonSchema", vim.uri_from_bufnr(bufnr), 2000, bufnr)
        if not (reply and type(reply.result) == "table") then
          return false
        end
        return vim.iter(reply.result):any(function(schema)
          return schema.uri:find("kubernetes", 1, true)
        end) == expected
      end, 200)
    if settled then
      record("YAML schema", "checked", name)
    else
      add_error(("Kubernetes schema for %s: expected %s"):format(name, expected))
    end
  end
  vim.cmd("silent! %bwipeout!")
  vim.fn.delete(root, "rf")
end

dofile(base_root .. "/treesitter_runtime.lua")(add_error)
run_mason_utils_tests()
run_executable_utils_tests()
run_vimwiki_command_check()
run_lazy_option_checks()
run_keymap_checks()
run_plugin_checks()
run_tool_inventory_checks()
run_save_behavior_checks()
run_markdown_scope_test()
run_yaml_schema_checks()

local helm_lsp = {
  candidates = {
    { servers = { "helm_ls" }, binaries = { "helm_ls", "helm-ls" } },
  },
  config = {
    { path = { "settings", "helm-ls", "yamlls", "config", "schemaStore", "enable" }, value = false },
  },
}

local tests = {
  {
    name = "lua",
    path = "init.lua",
    ft = "lua",
    treesitter = true,
    root_files = { ".luarc.json" },
    lsp = {
      candidates = {
        { servers = { "lua_ls" }, binaries = { "lua-language-server" } },
      },
      request = {
        method = "textDocument/hover",
        needle = "foo",
        required = true,
      },
    },
  },
  {
    name = "python",
    path = "main.py",
    ft = "python",
    treesitter = true,
    root_files = { "pyproject.toml" },
    lsp = {
      candidates = {
        { servers = { "pyright" }, binaries = { "pyright-langserver", "pyright" } },
        { servers = { "pylsp" }, binaries = { "pylsp" } },
      },
      request = {
        method = "textDocument/hover",
        needle = "foo",
        required = true,
      },
    },
  },
  {
    name = "bash",
    path = "test.sh",
    ft = { "sh", "bash" },
    treesitter = { ft = "bash" },
    lsp = {
      candidates = {
        { servers = { "bashls" }, binaries = { "bash-language-server" } },
      },
    },
  },
  {
    name = "yaml",
    path = "config.yaml",
    ft = "yaml",
    treesitter = true,
    lsp = {
      candidates = {
        { servers = { "yamlls" }, binaries = { "yaml-language-server" } },
      },
      config = {
        { path = { "settings", "yaml", "schemaStore", "enable" }, value = false },
        {
          path = { "filetypes" },
          value = {
            "yaml",
            "yaml.docker-compose",
            "yaml.github-actions",
            "yaml.gitlab",
            "yaml.helm-values",
            "yaml.kubernetes",
            "yaml.kustomize",
          },
        },
      },
    },
  },
  {
    name = "kubernetes",
    path = "deployment.yaml",
    ft = "yaml.kubernetes",
    treesitter = { ft = "yaml" },
    lsp = {
      candidates = {
        { servers = { "yamlls" }, binaries = { "yaml-language-server" } },
      },
      -- Hover needs a downloaded schema; symbols come from the open buffer.
      request = {
        method = "textDocument/documentSymbol",
        needle = "metadata",
        required = true,
      },
    },
  },
  {
    name = "kustomize",
    path = "kustomization.yaml",
    ft = "yaml.kustomize",
    treesitter = { ft = "yaml" },
    lsp = {
      candidates = {
        { servers = { "yamlls" }, binaries = { "yaml-language-server" } },
      },
    },
  },
  {
    name = "helm",
    path = "templates/deployment.yaml",
    ft = "helm",
    root_files = { "Chart.yaml", "values.yaml" },
    lsp = helm_lsp,
  },
  {
    name = "helm",
    path = "values.yaml",
    ft = "yaml.helm-values",
    root_files = { "Chart.yaml" },
    treesitter = { ft = "yaml" },
    lsp = helm_lsp,
  },
  {
    name = "ansible",
    path = "playbook.yml",
    ft = "yaml.ansible",
    lsp = {
      candidates = {
        { servers = { "ansiblels" }, binaries = { "ansible-language-server" } },
      },
    },
  },
  {
    name = "ansible_role",
    path = "roles/web/tasks/main.yaml",
    ft = "yaml.ansible",
  },
  {
    name = "ansible_inventory",
    path = "host_vars/web/main.yaml",
    ft = "yaml.ansible",
  },
  {
    name = "json",
    path = "data.json",
    ft = "json",
    treesitter = true,
    lsp = {
      candidates = {
        {
          servers = { "jsonls" },
          binaries = {
            "vscode-json-language-server",
            "vscode-json-languageserver",
            "vscode-json-language-server-cli",
          },
        },
      },
    },
  },
  {
    name = "terraform",
    path = "main.tf",
    ft = "terraform",
    treesitter = true,
    root_files = { ".terraform" },
    lsp = {
      candidates = {
        { servers = { "terraformls" }, binaries = { "terraform-ls" } },
      },
    },
  },
  {
    name = "terragrunt",
    path = "terragrunt.hcl",
    ft = "terraform",
    root_files = { ".terraform" },
    lsp = {
      candidates = {
        { servers = { "terraformls" }, binaries = { "terraform-ls" } },
      },
    },
  },
  {
    name = "terraform_vars",
    path = "terraform.tfvars",
    ft = "terraform-vars",
  },
  {
    name = "opentofu",
    path = "main.tofu",
    ft = "opentofu",
    lsp = {
      candidates = {
        { servers = { "tofu_ls" }, binaries = { "tofu-ls" } },
      },
    },
  },
  {
    name = "cloudformation",
    path = "template.yaml",
    ft = "yaml.cloudformation",
  },
  {
    name = "mikrotik",
    path = "router.rsc",
    ft = "rsc",
  },
  {
    name = "nginx",
    path = "nginx.conf",
    ft = "nginx",
  },
  {
    name = "vagrant",
    path = "Vagrantfile",
    ft = "ruby",
  },
  {
    name = "go",
    path = "main.go",
    ft = "go",
    treesitter = true,
    root_files = { "go.mod" },
    lsp = {
      candidates = {
        { servers = { "gopls" }, binaries = { "gopls" } },
      },
      request = {
        method = "textDocument/hover",
        needle = "foo",
        required = true,
      },
    },
  },
  {
    name = "compose",
    path = "compose.yaml",
    ft = "yaml.docker-compose",
    treesitter = { ft = "yaml" },
    lsp = {
      candidates = {
        { servers = { "docker_compose_language_service" }, binaries = { "docker-compose-langserver" } },
      },
    },
  },
  {
    name = "github_actions",
    path = ".github/workflows/ci.yml",
    ft = "yaml.github-actions",
    treesitter = { ft = "yaml" },
    lsp = {
      candidates = {
        { servers = { "gh_actions_ls" }, binaries = { "gh-actions-language-server" } },
      },
    },
  },
  {
    name = "gitlab_ci",
    path = ".gitlab-ci.yml",
    ft = "yaml.gitlab",
    treesitter = { ft = "yaml" },
    lsp = {
      candidates = {
        { servers = { "gitlab_ci_ls" }, binaries = { "gitlab-ci-ls" } },
      },
    },
  },
  {
    name = "cue",
    path = "config.cue",
    ft = "cue",
    treesitter = true,
    lsp = {
      candidates = {
        { servers = { "cue" }, binaries = { "cue" } },
      },
    },
  },
  {
    name = "jsonnet",
    path = "main.jsonnet",
    ft = "jsonnet",
    treesitter = true,
    lsp = {
      candidates = {
        { servers = { "jsonnet_ls" }, binaries = { "jsonnet-language-server" } },
      },
    },
  },
  {
    name = "rego",
    path = "policy.rego",
    ft = "rego",
    treesitter = true,
    lsp = {
      candidates = {
        { servers = { "regols" }, binaries = { "regols" } },
      },
    },
  },
  {
    name = "typescript",
    path = "main.ts",
    ft = "typescript",
    root_files = { "package.json" },
    lsp = {
      candidates = {
        { servers = { "ts_ls", "tsserver" }, binaries = { "typescript-language-server" } },
      },
      config = {
        { path = { "init_options", "disableAutomaticTypingAcquisition" }, value = true },
        -- lspconfig's default must survive the deep merge in config.lsp.
        { path = { "init_options", "hostInfo" }, value = "neovim" },
      },
      request = {
        method = "textDocument/hover",
        needle = "foo",
        required = false,
      },
    },
  },
  {
    name = "dockerfile",
    path = "Dockerfile",
    ft = "dockerfile",
    treesitter = true,
    lsp = {
      candidates = {
        { servers = { "dockerls" }, binaries = { "docker-langserver" } },
      },
    },
  },
  {
    name = "systemd",
    path = "smoke.service",
    ft = "systemd",
    lsp = {
      candidates = {
        { servers = { "systemd_lsp", "systemd_ls" }, binaries = { "systemd-language-server" } },
      },
    },
  },
  {
    name = "ruby",
    path = "main.rb",
    ft = "ruby",
    root_files = { "Gemfile" },
    lsp = {
      candidates = {
        { servers = { "ruby_lsp" }, binaries = { "ruby-lsp" } },
      },
    },
  },
  {
    name = "markdown",
    path = "README.md",
    ft = { "markdown", "vimwiki" },
    treesitter = { ft = "markdown" },
  },
}

for _, test in ipairs(tests) do
  log("Smoke: " .. test.name)
  local root, path = fixture_path(test)
  local ok_fixture = true
  if vim.fn.isdirectory(root) == 0 then
    add_error("Missing fixture dir for " .. test.name .. ": " .. root)
    ok_fixture = false
  end
  if vim.fn.filereadable(path) == 0 then
    add_error("Missing fixture file for " .. test.name .. ": " .. path)
    ok_fixture = false
  end
  if test.root_files then
    for _, rf in ipairs(test.root_files) do
      local root_path = root .. "/" .. rf
      if not path_exists(root_path) then
        add_error("Missing root marker for " .. test.name .. ": " .. root_path)
        ok_fixture = false
      end
    end
  end
  if ok_fixture then
    local bufnr = open_file(path)
    local ft = vim.bo[bufnr].filetype
    if test.ft and not ft_matches(ft, test.ft) then
      add_error("Filetype mismatch for " .. test.name .. ": expected " .. ft_label(test.ft) .. ", got " .. ft)
    end
    local client = run_lsp(test, bufnr)
    run_treesitter(bufnr, test)
    run_format(bufnr, test)
    run_lint(bufnr, test)
    if client and client:is_stopped() then
      add_error("Language server exited for " .. test.name .. ": " .. client.name)
    end
    vim.bo[bufnr].modified = false
  end
end

for _, server in ipairs(vim.split(vim.env.NVIM_LSP_REQUIRED or "", "%s+", { trimempty = true })) do
  if not answered_servers[server] then
    add_error("Required language server did not answer: " .. server)
  end
end

for kind, counts in vim.spairs(results) do
  local parts = {}
  for result, count in vim.spairs(counts) do
    table.insert(parts, count .. " " .. result)
  end
  log(("Summary: %s: %s"):format(kind, table.concat(parts, ", ")))
end

if #errors > 0 then
  log("Smoke FAILED:")
  for _, msg in ipairs(errors) do
    log("  - " .. msg)
  end
  vim.cmd("cq")
else
  log("Smoke OK")
  vim.cmd("qa")
end
