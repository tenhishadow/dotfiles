# Neovim

Edit `dotfiles/.config/nvim/`. The copies in `.test/nvim/` are disposable.
Follow the root and `dotfiles/AGENTS.md` for shared rules.

## Configuration

- Keep `init.lua` minimal, core behavior in `lua/config/`, plugin specs by
  domain in `lua/plugins/`, and health checks in `lua/dotfiles/health.lua`.
  Prefer lazy.nvim `opts` for standard setup. Avoid duplicate plugin families.
- Define keys, leaders, descriptions, and groups in `lua/config/keymaps_spec.lua`.
  Regenerate the manual with `go-task docs:nvim-keymaps` after keymap changes.
- Detect the first buffer in `lua/config/filetypes.lua` before plugins load.
  Exact names and project structure outrank broad directory globs for filetypes
  and YAML schemas. Check the schema the server selects.
- Share parsers, tools, formatters, linters and schemas through
  `lua/config/languages.lua`. Use canonical conform.nvim and nvim-lint names.
  Only registered packages belong in Mason lists. Check optional binaries
  before starting language servers.
- Keep save-time lint file-local and preserve file contents. Manual formatting
  affects only the selected buffer and reports errors. Project and security
  scans in `lua/config/quickfix.lua` stay opt-in, run asynchronously where
  supported and append a titled list only for nonempty output.

## Startup and restore

- Call `require("lazy").setup` once from `lua/config/lazy.lua`. Bootstrap
  lazy.nvim at its pinned commit. Only `go-task deps-upgrade:nvim` may move
  pins in the linked `lazy-lock.json`. A change that adds or removes a plugin
  also adds or deletes that one pin. Interactive restores can reread the file.
- Set `NVIM_DOTFILES_RESTORE=1` before scheduled startup. Use one validated
  snapshot for bootstrap, installs and `lua/config/restore.lua`. Fetch only
  missing or drifted plugins. Retry builds at verified pins and never run
  cleanup. Fail on missing or malformed pins, task errors and commit drift.
- Preserve the core-only fallback for older Debian Neovim. Gate plugins by
  version. The current LSP integration uses Neovim 0.11.3+ `vim.lsp.config`.
  Keep Mason opt-in via `NVIM_USE_MASON` and blink.cmp on stable v1 without a
  default Rust build or binary download.
- Tree-sitter main requires Neovim 0.12+, eager loading and explicit native
  highlighting and indentation. Preserve the 100 KiB limit and Python/YAML
  indentation exceptions. Never auto-install parsers during startup. Missing
  optional parsers stay quiet locally. CI requires successful installation.

## Validation

Use the root validation matrix. Run Neovim tasks sequentially in the isolated
HOME and XDG paths. The smoke suite checks cold installs, checkout drift,
failure reporting, highlighting and save-time diagnostics without edits.
Use `go-task test:nvim:compat` for core, startup, detection, health or manual
command changes. It disables plugins on the installed binary and does not
prove compatibility with older versions. For Mason inventory changes use
`go-task test:nvim:mason-tools` against the pinned registry snapshot.
