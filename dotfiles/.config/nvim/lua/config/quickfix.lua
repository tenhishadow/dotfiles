-- Manual validation commands that send tool output to the quickfix list.

local M = {}

if not vim.api.nvim_create_user_command then
  return M
end

local executable = require("utils.executable")
local notify = require("utils.notify")
local text = require("utils.text")

-- Project scans may take minutes; stop a stuck tool instead of leaving it behind.
local timeout_ms = 10 * 60 * 1000

local function path_join(left, right)
  if left == "" then
    return right
  end
  return left:gsub("/+$", "") .. "/" .. right:gsub("^/+", "")
end

local function normalize_target(target)
  target = text.trim(target)
  if target ~= "" then
    return vim.fn.fnamemodify(target, ":p")
  end

  local file = vim.api.nvim_buf_get_name(0)
  if file ~= "" and vim.fn.filereadable(file) == 1 then
    return file
  end
  return vim.fn.getcwd()
end

local function nearest_dir_with(markers, start)
  local dir = start or vim.api.nvim_buf_get_name(0)
  if dir == "" then
    dir = vim.fn.getcwd()
  elseif vim.fn.filereadable(dir) == 1 then
    dir = vim.fn.fnamemodify(dir, ":p:h")
  else
    dir = vim.fn.fnamemodify(dir, ":p")
  end

  while dir and dir ~= "" do
    for _, marker in ipairs(markers) do
      local candidate = path_join(dir, marker)
      if marker:find("*", 1, true) and vim.fn.glob(candidate) ~= "" then
        return dir
      end
      if vim.fn.filereadable(candidate) == 1 or vim.fn.isdirectory(candidate) == 1 then
        return dir
      end
    end

    local parent = vim.fn.fnamemodify(dir, ":h")
    if parent == dir then
      break
    end
    dir = parent
  end

  return vim.fn.getcwd()
end

local function report(argv, title, errorformat, code, output)
  local lines = vim.split(output, "\n", { trimempty = true })
  if #lines > 0 then
    -- Append a list instead of replacing one; :colder returns to earlier results.
    vim.fn.setqflist({}, " ", { nr = "$", title = title, lines = lines, efm = errorformat or "%+G%.%#" })
    local window = vim.api.nvim_get_current_win()
    vim.cmd("botright copen")
    vim.api.nvim_set_current_win(window)
  end

  if code == 0 then
    notify.send(argv[1] .. " completed" .. (#lines == 0 and " without output" or ""), notify.levels.INFO)
  elseif code == 124 then
    notify.send(argv[1] .. " timed out", notify.levels.WARN)
  else
    notify.send(argv[1] .. " exited with code " .. code, notify.levels.WARN)
  end
end

local function run(argv, errorformat)
  if not executable.is_executable(argv[1]) then
    notify.send("Missing executable: " .. argv[1], notify.levels.WARN)
    return
  end

  local title = table.concat(argv, " ") .. " (" .. vim.fn.getcwd() .. ")"
  if not vim.system then
    local output = vim.fn.system(argv)
    report(argv, title, errorformat, vim.v.shell_error, output)
    return
  end

  notify.send(argv[1] .. " started", notify.levels.INFO)
  local on_quit
  local process = vim.system(
    argv,
    { text = true, timeout = timeout_ms },
    vim.schedule_wrap(function(result)
      vim.api.nvim_del_autocmd(on_quit)
      -- Like a shell, do not report a tool that a signal ended as successful.
      local code = result.code == 0 and result.signal > 0 and 128 + result.signal or result.code
      report(argv, title, errorformat, code, result.stdout .. result.stderr)
    end)
  )
  -- The time limit ends with the editor.
  on_quit = vim.api.nvim_create_autocmd("VimLeavePre", {
    callback = function()
      process:kill("sigterm")
    end,
  })
end

local function command(name, desc, callback)
  vim.api.nvim_create_user_command(name, callback, {
    nargs = "?",
    complete = "file",
    desc = desc,
  })
end

command("DotfilesKubeconform", "Validate Kubernetes YAML with kubeconform", function(opts)
  local target = normalize_target(opts.args)
  run({ "kubeconform", "-summary", "-strict", "-ignore-missing-schemas", target }, "%+GSummary: %.%#,%f - %m")
end)

command("DotfilesHelmLint", "Run helm lint for a chart", function(opts)
  local target = text.trim(opts.args)
  if target == "" then
    target = nearest_dir_with({ "Chart.yaml", "Chart.yml" })
  end
  run({ "helm", "lint", target })
end)

command("DotfilesKustomizeBuild", "Run kustomize build", function(opts)
  local target = text.trim(opts.args)
  if target == "" then
    target = nearest_dir_with({ "kustomization.yaml", "kustomization.yml", "Kustomization" })
  end
  run({ "kustomize", "build", target })
end)

command("DotfilesTerraformValidate", "Run terraform validate", function(opts)
  local target = text.trim(opts.args)
  if target == "" then
    target = nearest_dir_with({ ".terraform", "*.tf" })
  end
  run({ "terraform", "-chdir=" .. target, "validate", "-no-color" })
end)

command("DotfilesTofuValidate", "Run tofu validate", function(opts)
  local target = text.trim(opts.args)
  if target == "" then
    target = nearest_dir_with({ ".terraform", "*.tofu", "*.tf" })
  end
  run({ "tofu", "-chdir=" .. target, "validate", "-no-color" })
end)

command("DotfilesTrivyConfig", "Scan configuration with trivy", function(opts)
  local target = normalize_target(opts.args)
  run({ "trivy", "config", "--quiet", target })
end)

command("DotfilesGitleaksDetect", "Scan repository secrets with gitleaks", function(opts)
  local target = text.trim(opts.args)
  if target == "" then
    target = nearest_dir_with({ ".git" })
  end
  -- A history scan outside a repository reads nothing and still succeeds.
  vim.fn.system({ "git", "-C", target, "rev-parse" })
  local scan = vim.v.shell_error == 0 and { "git", target } or { "dir", normalize_target(opts.args) }
  run({ "gitleaks", scan[1], "--no-banner", "--no-color", "--redact", scan[2] })
end)

command("DotfilesSemgrep", "Scan code with semgrep", function(opts)
  local target = normalize_target(opts.args)
  run({ "semgrep", "scan", "--quiet", target })
end)

return M
