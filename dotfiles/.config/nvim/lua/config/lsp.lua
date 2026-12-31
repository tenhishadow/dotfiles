-- LSP server configuration, diagnostics and attach-time keymaps.

local M = {}

local executable = require("utils.executable")
local keymaps = require("config.keymaps_spec")
local languages = require("config.languages")

local has_any = executable.has_any

local function make_capabilities()
  local capabilities = vim.lsp.protocol.make_client_capabilities()
  local ok_blink, blink = pcall(require, "blink.cmp")
  if ok_blink and blink.get_lsp_capabilities then
    return blink.get_lsp_capabilities(capabilities)
  end
  return capabilities
end

local diagnostic_icons = {
  Error = "E",
  Warn = "W",
  Hint = "H",
  Info = "I",
}

local function setup_diagnostics()
  local sev = vim.diagnostic.severity
  vim.diagnostic.config({
    virtual_text = false,
    signs = {
      text = {
        [sev.ERROR] = diagnostic_icons.Error,
        [sev.WARN] = diagnostic_icons.Warn,
        [sev.HINT] = diagnostic_icons.Hint,
        [sev.INFO] = diagnostic_icons.Info,
      },
    },
    underline = true,
    update_in_insert = false,
    severity_sort = true,
    float = { border = "rounded", source = "always" },
  })
end

local function diagnostic_jump(count)
  return function()
    vim.diagnostic.jump({ count = count, float = true })
  end
end

local inlay_hint_filetypes = {
  gopls = { go = true },
  lua_ls = { lua = true },
  pylsp = { python = true },
  pyright = { python = true },
  ts_ls = {
    javascript = true,
    javascriptreact = true,
    typescript = true,
    typescriptreact = true,
  },
}

local function supports_inlay_hints(client, bufnr)
  if not (client.server_capabilities and client.server_capabilities.inlayHintProvider) then
    return false
  end
  local allowed = inlay_hint_filetypes[client.name]
  return allowed and allowed[vim.bo[bufnr].filetype] == true
end

local function enable_inlay_hints(client, bufnr)
  if supports_inlay_hints(client, bufnr) then
    pcall(vim.lsp.inlay_hint.enable, true, { bufnr = bufnr })
  end
end

local function setup_attach()
  local group = vim.api.nvim_create_augroup("dotfiles_lsp_attach", { clear = true })

  vim.api.nvim_create_autocmd("LspAttach", {
    group = group,
    callback = function(args)
      local bufnr = args.buf
      local client = vim.lsp.get_client_by_id(args.data.client_id)

      local function map(mode, lhs, rhs, desc)
        vim.keymap.set(mode, lhs, rhs, { buffer = bufnr, silent = true, desc = desc })
      end

      local actions = {
        definition = vim.lsp.buf.definition,
        hover = vim.lsp.buf.hover,
        implementation = vim.lsp.buf.implementation,
        rename = vim.lsp.buf.rename,
        code_action = vim.lsp.buf.code_action,
        previous_diagnostic = diagnostic_jump(-1),
        next_diagnostic = diagnostic_jump(1),
        diagnostics_loclist = vim.diagnostic.setloclist,
      }

      for _, keymap in ipairs(keymaps.lsp) do
        local action = assert(actions[keymap.id], "Missing LSP keymap action: " .. keymap.id)
        map(keymap.mode, keymap.lhs, action, keymap.desc)
      end

      if client then
        enable_inlay_hints(client, bufnr)
      end
    end,
  })
end

local function merge_tables(dst, src)
  for key, value in pairs(src or {}) do
    dst[key] = value
  end
  return dst
end

-- Helm starts its own YAML server. Keep catalog and CRD behavior identical.
local function yaml_settings(options)
  options.schemaStore = { enable = false, url = "" }
  options.kubernetesCRDStore = { enable = true }
  options.completion = true
  options.hover = true
  return options
end

local function add_schema_settings(configs)
  local ok_schemastore, schemastore = pcall(require, "schemastore")

  if configs.yamlls then
    local schemas = {}
    if ok_schemastore then
      merge_tables(schemas, schemastore.yaml.schemas())
    end
    merge_tables(schemas, languages.yaml_schemas)
    -- yamlls merges every matching schema of the highest priority. Associations
    -- rank below settings, so an exact name such as Chart.yaml keeps its own
    -- schema inside the broad Kubernetes directories.
    local kubernetes_globs = schemas.kubernetes
    schemas.kubernetes = nil
    configs.yamlls.on_attach = function(client, bufnr)
      if not client._dotfiles_associations_sent then
        client._dotfiles_associations_sent = true
        client:notify("json/schemaAssociations", { kubernetes = kubernetes_globs })
      end
      -- Exclude only the detected values file. yamlls matches globs against
      -- encoded URIs, and even a single wildcard can span directories.
      vim.schedule(function()
        if not vim.api.nvim_buf_is_valid(bufnr) then
          return
        end
        local ignored = client.settings.yaml.disableSchemaDetection
        local path = vim.uri_from_bufnr(bufnr):gsub("^file://", "")
        local pattern = vim.fn.escape(path, "!()*")
        local values = vim.bo[bufnr].filetype == "yaml.helm-values"
        local index = vim.fn.index(ignored, pattern)
        if values ~= (index >= 0) then
          if values then
            table.insert(ignored, pattern)
          else
            table.remove(ignored, index + 1)
          end
          client:notify("workspace/didChangeConfiguration", { settings = client.settings })
        end
      end)
    end

    configs.yamlls.filetypes = vim.list_extend({ "yaml" }, languages.yaml_filetypes)
    configs.yamlls.settings = {
      yaml = yaml_settings({
        keyOrdering = false,
        format = { enable = true },
        disableDefaultProperties = true,
        maxItemsComputed = 5000,
        validate = true,
        disableSchemaDetection = {},
        schemas = schemas,
      }),
    }
  end

  if configs.jsonls then
    configs.jsonls.settings = {
      json = {
        format = { enable = true },
        validate = { enable = true },
      },
    }

    if ok_schemastore then
      configs.jsonls.settings.json.schemas = schemastore.json.schemas()
    end
  end
end

local function build_server_configs(capabilities)
  local configs = {}

  if has_any(languages.lsp_bins.pyright) then
    configs.pyright = {}
  elseif has_any(languages.lsp_bins.pylsp) then
    configs.pylsp = {
      settings = {
        pylsp = {
          plugins = {
            black = { enabled = true },
            mccabe = { enabled = false },
            pycodestyle = { enabled = false },
            pyflakes = { enabled = false },
          },
        },
      },
    }
  end

  -- One Python server is chosen above; systemd_lsp gets its own root below.
  for name, bins in pairs(languages.lsp_bins) do
    if not vim.list_contains({ "pylsp", "pyright", "systemd_lsp" }, name) and has_any(bins) then
      configs[name] = {}
    end
  end

  if configs.lua_ls then
    configs.lua_ls.settings = {
      Lua = {
        diagnostics = {
          globals = { "vim" },
        },
        workspace = {
          checkThirdParty = false,
          library = {
            vim.env.VIMRUNTIME,
            vim.fn.stdpath("config"),
          },
        },
      },
    }
  end

  if configs.docker_compose_language_service then
    configs.docker_compose_language_service.filetypes = { "yaml.docker-compose" }
  end

  if configs.gh_actions_ls then
    configs.gh_actions_ls.filetypes = { "yaml.github-actions" }
  end

  if configs.gitlab_ci_ls then
    configs.gitlab_ci_ls.filetypes = { "yaml.gitlab" }
  end

  if configs.helm_ls then
    local _, helm_cmd = has_any(languages.lsp_bins.helm_ls)
    local yamlls_available, yamlls_cmd = has_any(languages.lsp_bins.yamlls)

    if helm_cmd then
      configs.helm_ls.cmd = { helm_cmd, "serve" }
    end

    configs.helm_ls.filetypes = { "helm", "yaml.helm-values" }
    configs.helm_ls.settings = {
      ["helm-ls"] = {
        logLevel = "warn",
        valuesFiles = {
          mainValuesFile = "values.yaml",
          lintOverlayValuesFile = "values.lint.yaml",
          additionalValuesFilesGlobPattern = "values*.yaml",
        },
        helmLint = {
          enabled = true,
          ignoredMessages = {},
        },
        yamlls = {
          enabled = yamlls_available,
          path = yamlls_cmd or "yaml-language-server",
          diagnosticsLimit = 50,
          showDiagnosticsDirectly = false,
          config = yaml_settings({
            schemas = { kubernetes = "templates/**" },
          }),
        },
      },
    }
  end

  if configs.terraformls then
    configs.terraformls.filetypes = { "terraform", "terraform-vars" }
  end

  if configs.tofu_ls then
    configs.tofu_ls.filetypes = { "opentofu", "opentofu-vars" }
  end

  if configs.ts_ls then
    configs.ts_ls.cmd = { "typescript-language-server", "--stdio" }
    -- Automatic type acquisition installs @types packages from the npm
    -- registry for untyped imports; keep TypeScript on local types only.
    configs.ts_ls.init_options = { disableAutomaticTypingAcquisition = true }
  end

  if has_any(languages.lsp_bins.systemd_lsp) then
    configs.systemd_lsp = {
      cmd = { "systemd-language-server" },
      filetypes = { "systemd" },
      root_dir = function(bufnr, on_dir)
        local name = vim.api.nvim_buf_get_name(bufnr)
        if name ~= "" then
          on_dir(vim.fs.dirname(name))
        end
      end,
    }
  end

  add_schema_settings(configs)

  for _, cfg in pairs(configs) do
    cfg.capabilities = capabilities
  end

  return configs
end

function M.setup()
  setup_diagnostics()
  setup_attach()

  local capabilities = make_capabilities()
  local configs = build_server_configs(capabilities)

  for server, config in pairs(configs) do
    vim.lsp.config(server, config)
    vim.lsp.enable(server)
  end
end

return M
