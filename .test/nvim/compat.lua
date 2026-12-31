-- Core-only compatibility smoke for old-Neovim-style startup.

local errors = {}

local function add_error(msg)
  table.insert(errors, msg)
end

local expected_home = vim.fn.fnamemodify(vim.fn.getcwd() .. "/.test/nvim/.home", ":p")
local actual_home = vim.fn.fnamemodify(vim.env.HOME or "", ":p")
if actual_home ~= expected_home then
  add_error("Neovim compatibility test HOME is not isolated: " .. actual_home)
end

local function safe_require(name)
  local ok = pcall(require, name)
  if not ok then
    add_error("Failed to require " .. name)
  end
end

if not vim.g.dotfiles_plugins_disabled then
  add_error("Plugin layer was not disabled")
end

for _, module in ipairs({
  "config.options",
  "config.keymaps",
  "config.autocmds",
  "config.filetypes",
  "config.folds",
  "config.quickfix",
  "dotfiles.health",
}) do
  safe_require(module)
end

for _, command in ipairs({
  "DotfilesKubeconform",
  "DotfilesHelmLint",
  "DotfilesKustomizeBuild",
  "DotfilesTerraformValidate",
  "DotfilesTofuValidate",
  "DotfilesTrivyConfig",
  "DotfilesGitleaksDetect",
  "DotfilesSemgrep",
}) do
  if vim.fn.exists(":" .. command) <= 0 then
    add_error("Missing manual command: " .. command)
  end
end

-- Exact names and project structure outrank broad directories and content.
local yaml_root = vim.fn.tempname()
for _, case in ipairs({
  { "overlays/prod/kustomization.yaml", "yaml.kustomize" },
  { "apps/api/compose.yaml", "yaml.docker-compose" },
  { "apps/inventory/deployment.yaml", "yaml.kubernetes" },
  { "apps/chart/Chart.yaml", "yaml" },
  { "apps/chart/values.yaml", "yaml.helm-values" },
  { "apps/gitops/values.yaml", "yaml.kubernetes", new = "yaml.helm-values" },
  {
    "apps/nested/values.yaml",
    "yaml.helm-values",
    lines = { "# apiVersion: v1", "extraDeploy:", "  - apiVersion: v1", "    kind: ConfigMap" },
  },
  { "apps/chart/templates/deployment.yaml", "helm" },
  { "deploy/roles/web/tasks/main.yml", "yaml.ansible" },
  { "apps/web/.github/workflows/ci.yml", "yaml.github-actions" },
  { "api/deployment.yaml", "yaml.kubernetes", new = "yaml" },
  { "deploy/values-prod.yaml", "yaml.helm-values", lines = { "replicaCount: 1" } },
  { "inventory/k8s/hosts.yml", "yaml.ansible", lines = { "all:" } },
}) do
  local file = yaml_root .. "/" .. case[1]
  local function check(state, command, expected)
    vim.cmd(command .. " " .. file)
    if vim.bo.filetype ~= expected then
      add_error(("Filetype of %s %s: expected %s, got %s"):format(state, case[1], expected, vim.bo.filetype))
    end
  end
  vim.fn.mkdir(vim.fn.fnamemodify(file, ":h"), "p")
  check("new", "edit", case.new or case[2])
  vim.fn.writefile(case.lines or { "apiVersion: example.com/v1", "kind: Example" }, file)
  vim.cmd("bwipeout")
  check("existing", "edit", case[2])
  check("reloaded", "edit!", case[2])
  vim.cmd("bwipeout")
end
vim.fn.delete(yaml_root, "rf")

-- Manual tools must run beside the editor and keep earlier quickfix lists.
local function run_quickfix_checks()
  local root = vim.fn.tempname()
  local manifests = root .. "/git ops"
  local function write(path, lines)
    vim.fn.mkdir(vim.fn.fnamemodify(path, ":h"), "p")
    vim.fn.writefile(lines, path)
  end
  local function tool(name, script)
    write(root .. "/bin/" .. name, { "#!/bin/sh", script })
    vim.fn.setfperm(root .. "/bin/" .. name, "rwx------")
  end
  local path = vim.env.PATH
  local kubeconform = vim.fn.exepath("kubeconform")
  vim.env.PATH = root .. "/bin:" .. path
  tool("semgrep", "exec sleep 1")
  tool("helm", "echo 'chart is broken'; exit 1")

  local notify = vim.notify
  local function expect(command, outcome)
    local reported = false
    vim.notify = function(message)
      reported = reported or message:find(outcome, 1, true) ~= nil
    end
    vim.cmd(command)
    if reported then
      add_error(command .. " blocked the editor")
    elseif not vim.wait(5000, function()
      return reported
    end, 10) then
      add_error(command .. " did not report: " .. outcome)
    end
  end
  local function title()
    return vim.fn.getqflist({ title = 1 }).title
  end

  local window = vim.api.nvim_get_current_win()
  vim.fn.setqflist({}, " ", { title = "earlier results", items = { { text = "keep" } } })
  expect("DotfilesSemgrep", "completed without output")
  if title() ~= "earlier results" or #vim.api.nvim_list_wins() ~= 1 then
    add_error("A silent success replaced the quickfix list or opened a window")
  end

  local system = vim.system
  vim.system = function(argv, opts, on_exit)
    opts.timeout = opts.timeout and 50
    return system(argv, opts, on_exit)
  end
  expect("DotfilesSemgrep", "timed out")
  vim.system = system

  -- Leaving the editor would also end the time limit, so it must end the tool.
  expect("execute 'DotfilesSemgrep' | doautocmd VimLeavePre", "exited with code 143")

  expect("DotfilesHelmLint", "exited with code 1")
  if not title():find("helm lint", 1, true) or vim.api.nvim_get_current_win() ~= window then
    add_error("A failing tool has no titled quickfix list or moved the focus")
  end
  vim.cmd("silent! colder")
  if title() ~= "earlier results" then
    add_error("A failing tool discarded the earlier quickfix list")
  end

  -- Only a repository has a history to scan. The temporary directory can be in one.
  tool("gitleaks", "echo scanned")
  vim.env.GIT_CEILING_DIRECTORIES = root
  vim.fn.system({ "git", "init", "--quiet", root .. "/repository" })
  for target, scan in pairs({ repository = "git", bin = "dir", ["bin/helm"] = "dir" }) do
    expect("DotfilesGitleaksDetect " .. root .. "/" .. target, "completed")
    if not vim.startswith(title(), "gitleaks " .. scan) or not title():find(root .. "/" .. target, 1, true) then
      add_error("Wrong secret scan for " .. target .. ": " .. title())
    end
  end

  if kubeconform ~= "" then
    tool("kubeconform", ("exec %s -schema-location '%s/{{.ResourceKind}}.json' \"$@\""):format(kubeconform, root))
    write(root .. "/configmap.json", { '{ "properties": { "data": { "type": "object" } } }' })
    write(manifests .. "/ok.yaml", { "apiVersion: v1", "kind: ConfigMap", "metadata: { name: ok }", "data: {}" })
    write(
      manifests .. "/nested/bad.yaml",
      { "apiVersion: v1", "kind: ConfigMap", "metadata: { name: bad }", "data: 1" }
    )
    write(manifests .. "/nested/crd.yaml", { "apiVersion: example.com/v1", "kind: Widget", "metadata: { name: crd }" })
    expect("DotfilesKubeconform " .. manifests .. "/ok.yaml", "completed")
    expect("DotfilesKubeconform " .. manifests, "exited with code 1")
    local invalid, summary = unpack(vim.fn.getqflist())
    if vim.fn.bufname(invalid.bufnr) ~= manifests .. "/nested/bad.yaml" then
      add_error("The invalid nested manifest cannot be opened from quickfix: " .. invalid.text)
    end
    if not summary or not summary.text:find("Valid: 1, Invalid: 1, Errors: 0, Skipped: 1", 1, true) then
      add_error("kubeconform did not report the skipped custom resource")
    end
  elseif vim.env.CI == "true" then
    add_error("Manual manifest checks require kubeconform in CI")
  end

  vim.notify = notify
  vim.env.PATH = path
  vim.fn.delete(root, "rf")
end

run_quickfix_checks()

-- A broken health module fails neither :checkhealth nor Neovim, and Neovim 0.13
-- fills the report later. Tree-sitter is the last section.
vim.cmd("checkhealth dotfiles")
local report
local finished = vim.wait(5000, function()
  report = table.concat(vim.api.nvim_buf_get_lines(0, 0, -1, false), "\n")
  return report:find("Tree-sitter", 1, true) ~= nil
end, 10)
if not finished or not report:find("git found: git", 1, true) then
  add_error("The dotfiles health check did not finish:\n" .. report)
end

if #errors > 0 then
  for _, msg in ipairs(errors) do
    vim.api.nvim_echo({ { msg } }, true, {})
  end
  vim.cmd("cq")
else
  vim.api.nvim_echo({ { "Compat OK" } }, true, {})
  vim.cmd("qa")
end
