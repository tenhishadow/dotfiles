#!/bin/bash
# .bashrc
# shellcheck disable=SC2155
# vim:ft=bash

# Source global definitions
# shellcheck disable=SC1091
[[ -r /etc/bashrc ]] && source /etc/bashrc

# Privacy opt-outs. They sit before the interactive-shell return so that
# non-interactive shells such as `bash -lc` get them too, and they match
# ~/.config/environment.d/99-dotfiles.conf, which covers the graphical session.
# Variables that act on any non-empty value use ${VAR-default}: only an unset
# variable gets the default. Other opt-outs such as DO_NOT_TRACK still apply.
export DO_NOT_TRACK="${DO_NOT_TRACK:-1}"
export GEMINI_TELEMETRY_ENABLED="${GEMINI_TELEMETRY_ENABLED:-false}"
export GEMINI_TELEMETRY_TRACES_ENABLED="${GEMINI_TELEMETRY_TRACES_ENABLED:-false}"
export GEMINI_TELEMETRY_LOG_PROMPTS="${GEMINI_TELEMETRY_LOG_PROMPTS:-false}"
export GEMINI_TELEMETRY_USE_COLLECTOR="${GEMINI_TELEMETRY_USE_COLLECTOR:-false}"
export YARN_ENABLE_TELEMETRY="${YARN_ENABLE_TELEMETRY:-false}"
export DISABLE_TELEMETRY="${DISABLE_TELEMETRY-1}"
export DISABLE_ERROR_REPORTING="${DISABLE_ERROR_REPORTING-1}"
export DISABLE_FEEDBACK_COMMAND="${DISABLE_FEEDBACK_COMMAND-1}"
export CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY="${CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY-1}"
export CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL="${CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL-1}"
export DISABLE_AUTOUPDATER="${DISABLE_AUTOUPDATER-1}"
export GH_TELEMETRY="${GH_TELEMETRY:-false}"
export GH_NO_UPDATE_NOTIFIER="${GH_NO_UPDATE_NOTIFIER-1}"
export GH_NO_EXTENSION_UPDATE_NOTIFIER="${GH_NO_EXTENSION_UPDATE_NOTIFIER-1}"
export GITEA_CLI_NO_UPDATE_NOTIFIER="${GITEA_CLI_NO_UPDATE_NOTIFIER-1}"
export TRIVY_DISABLE_TELEMETRY="${TRIVY_DISABLE_TELEMETRY:-true}"
export TRIVY_SKIP_VERSION_CHECK="${TRIVY_SKIP_VERSION_CHECK:-true}"
export SYFT_CHECK_FOR_APP_UPDATE="${SYFT_CHECK_FOR_APP_UPDATE:-false}"
export SOPS_DISABLE_VERSION_CHECK="${SOPS_DISABLE_VERSION_CHECK:-true}"
export CHECKPOINT_DISABLE="${CHECKPOINT_DISABLE-1}"
export KREW_NO_UPGRADE_CHECK="${KREW_NO_UPGRADE_CHECK-1}"
export ANSIBLE_LINT_SKIP_SCHEMA_UPDATE="${ANSIBLE_LINT_SKIP_SCHEMA_UPDATE:-1}"
export TFLINT_DISABLE_VERSION_CHECK="${TFLINT_DISABLE_VERSION_CHECK:-1}"
export ARDUINO_UPDATER_ENABLE_NOTIFICATION="${ARDUINO_UPDATER_ENABLE_NOTIFICATION:-false}"
export TOMBI_OFFLINE="${TOMBI_OFFLINE:-true}"

# If not running interactively, don't do anything
[[ $- == *i* ]] || return

# User binaries first: everything below looks for tools on PATH.
PATH="${HOME}/.local/bin:${PATH}"

## History config
### don't put duplicate lines or lines starting with space in the history.
HISTCONTROL="ignoreboth"
HISTSIZE="30000"
HISTFILESIZE=${HISTSIZE}
HISTTIMEFORMAT="%h %d %H:%M:%S >  "
# Ensure synchronization between shells by appending history after each command.
# It comes last because it resets $?, which an inherited prompt hook reads.
[[ ${PROMPT_COMMAND[*]} == *"history -a"* ]] ||
  PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND$'\n'}history -a"
### append to the history file, don't overwrite it
shopt -s histappend
### check the window size after each command and, if necessary, update the values of LINES and COLUMNS.
shopt -s checkwinsize
shopt -s promptvars

### Functions
___git_status() {
  # The prompt colors its last line by $? after this substitution.
  local exit_status=$?
  # check | git
  local git_dir
  git_dir=$(git rev-parse --git-dir 2>/dev/null)
  if [[ ! $(type -P git) || ! -d "$git_dir" ]]; then
    return "$exit_status"
  fi
  # get branch
  local branch
  if [[ -f "${git_dir}/HEAD" ]]; then
    branch=$(awk -F 'ref: refs/heads/' '{print $NF}' "${git_dir}/HEAD")
  else
    branch="detached"
  fi
  # get branch stats
  local stats=$(git rev-list --count --left-right "HEAD...@{upstream}" 2>/dev/null)
  local ahead behind
  read -r ahead behind <<<"${stats}"
  local status_output=""
  local stashes=$(git stash list 2>/dev/null | awk 'END {print NR}')
  local conflicts=$(git diff --name-only --diff-filter=U 2>/dev/null | awk 'END {print NR}')
  local staged=$(git diff --cached --name-only 2>/dev/null | awk 'END {print NR}')
  local unstaged=$(git diff --name-only 2>/dev/null | awk 'END {print NR}')
  local untracked=$(git ls-files --others --exclude-standard 2>/dev/null | awk 'END {print NR}')

  ((ahead > 0)) && status_output+="⇡${ahead} "
  ((behind > 0)) && status_output+="⇣${behind} "
  ((stashes > 0)) && status_output+="*${stashes} "
  ((conflicts > 0)) && status_output+="~${conflicts} "
  ((staged > 0)) && status_output+="+${staged} "
  ((unstaged > 0)) && status_output+="!${unstaged} "
  ((untracked > 0)) && status_output+="?${untracked} "

  # make an output
  printf "\e[96m[ %s %s ]\e[0m " "$status_output" "${branch:0:32}"
  return "$exit_status"
}

# find and sort files by size in directory( current by default )
# shellcheck disable=SC2317  # Don't warn about unreachable commands in this function
function duu() {
  find . \
    -maxdepth 1 \
    -exec \
    du -sm '{}' \; |
    sort -n
}
# shellcheck disable=SC2317  # Don't warn about unreachable commands in this function
function duuh() {
  find . \
    -maxdepth 1 \
    -exec \
    du -sh '{}' \; |
    sort -h
}

# AWS: user/account-id
function aws-whoami() {
  [[ ! $(type -P aws) ]] &&
    printf '%s\n' 'please install AWS CLI' &&
    return 1
  [[ ! $(type -P jq) ]] &&
    printf '%s\n' 'please install jq' &&
    return 1
  aws sts get-caller-identity |
    jq -r '.Arn' |
    awk -F ':' '{ print $NF, $(NF-1)}'
}

function az-whoami() {
  [[ ! $(type -P az) ]] &&
    printf '%s\n' 'please install az' &&
    return 1
  az account show
}

# record screen with vlc
function recit() {
  __SCREEN_RECORD_DIR="${HOME}/Videos/RecScreen"
  [[ ! -d ${__SCREEN_RECORD_DIR} ]] &&
    mkdir -p "${__SCREEN_RECORD_DIR}"
  _REC_OUT=$(pactl get-default-sink)
  cvlc \
    -I dummy -q \
    --screen-fps=24.000000 --live-caching=300 screen:// \
    --input-slave="pulse://${_REC_OUT}.monitor" \
    --sout "#transcode{vcodec=h264,acodec=aac,channels=2,samplerate=48000}:standard{mux=mp4,dst=""${__SCREEN_RECORD_DIR}/rec-${1}-$(date +%Y-%m-%d-%H%M).mp4"",access=file}" \
    vlc://quit
}

# temp dirs for temp things
function poc() {
  POCCTL="/tmp/poc-${USER}"
  case "${1}" in
  "")
    POCDIR="/tmp/${RANDOM}"
    mkdir -p ${POCDIR}
    echo "${POCDIR}" >>"${POCCTL}"
    cd ${POCDIR} || exit 1
    PS1="\[\e[44;37m\][ PoC \${POCDIR} ]\[\e[0m\] ${PS1}"
    ;;
  "list")
    echo "PoC dirs:"
    [[ -r ${POCCTL} ]] && cat "${POCCTL}"
    ;;
  *)
    echo "4to?"
    ;;
  esac
}

function change_git_remote_protocol() {
  local url new_url
  url=$(git remote get-url origin 2>/dev/null) || {
    echo "Failed to get git remote URL"
    return 1
  }

  # Only these forms have one obvious counterpart. A remote with a port,
  # credentials, or an ssh:// scheme stays as it is.
  [[ $url =~ ^https://([A-Za-z0-9._-]+)/(.+)$ ||
    $url =~ ^git@([A-Za-z0-9._-]+):([^/].*)$ ]] || {
    echo "Unsupported remote URL; left unchanged"
    return 1
  }

  case $1 in
  "ssh") new_url="git@${BASH_REMATCH[1]}:${BASH_REMATCH[2]}" ;;
  "https") new_url="https://${BASH_REMATCH[1]}/${BASH_REMATCH[2]}" ;;
  *)
    echo "Invalid argument. Use 'ssh' or 'https'."
    return 1
    ;;
  esac
  [[ $new_url == "$url" ]] || git remote set-url origin "$new_url"
}

# update from any directory; the ~/.bashrc link names the clone
function dotfiles-update() {
  local payload
  [[ -L ~/.bashrc ]] && payload=$(readlink -f ~/.bashrc) &&
    go-task --dir "${payload%/*}/.." update
}

# choose which top to exec
function top() {
  case $1 in
  "-c")
    # shellcheck disable=SC2091
    $(type -P top)
    return
    ;;
  esac

  if [[ -x $(type -P bashtop) ]]; then
    bashtop
  elif [[ -x $(type -P bpytop) ]]; then
    bpytop
  elif [[ -x $(type -P htop) ]]; then
    htop
  elif [[ -x $(type -P top) ]]; then
    # shellcheck disable=SC2091
    $(type -P top)
  else
    echo "no top installed"
    return 1
  fi
}

function temp() {
  [[ ! $(type -P smartctl) ]] &&
    echo "smartctl not found. Please install smartmontools." &&
    return 1
  printf "dev\t\ttype\ttemp\tserial\t\t\t\t\tmodel\n"
  for disk in /dev/sd[a-z] /dev/nvme[0-9]; do
    [[ -c "$disk" || -b "$disk" ]] &&
      sudo smartctl --all --json "$disk" 2>/dev/null |
      jq -r '
          .device.name + "\t" +
          .device.type + "\t" +
          (.temperature.current | tostring) + "C\t" +
          .serial_number + "\t\t\t" +
          .model_name
          '
  done
}

function check_nvme() {
  [[ ! $(type -P nvme) ]] &&
    echo "ERR: nvme-cli is not installed" &&
    return 1
  [[ -z "${1}" ]] &&
    echo "ERR: arg1 is required (disk)" &&
    return 1
  [[ ! -c "${1}" ]] &&
    echo "ERR: arg1 must be nvme root device" &&
    return 1
  sudo nvme id-ctrl "${1}"
  sudo nvme smart-log "${1}"
  sudo nvme error-log "${1}" --log-entries=64
  sudo nvme id-ctrl "${1}" | grep -iE 'oncs|fna|vwc|sanicap'
  sudo nvme get-log "${1}" --log-id=2 --log-len=512 --raw-binary | hexdump -C | head -n 40
}

# Aliases
[[ $(type -P ugrep) ]] && alias grep='ugrep'
alias ls='ls --color=auto'
alias ip='ip -color=auto'
alias diff='diff --color=auto'
alias ll='ls -l'
alias wget='wget -c'
alias aws-whereami='aws configure get region'
[[ $(type -P xdg-open) ]] && alias open='xdg-open'
# Clipboard of the graphical session under its macOS names; `paste` stays coreutils.
if [[ -n "${WAYLAND_DISPLAY}" && $(type -P wl-copy) ]]; then
  alias pbcopy='wl-copy' pbpaste='wl-paste'
elif [[ -n "${DISPLAY}" && $(type -P xclip) ]]; then
  alias pbcopy='xclip -selection clipboard' pbpaste='xclip -selection clipboard -o'
fi
[[ $(type -t pbcopy) ]] && alias copy='pbcopy'
alias kube-temp='kubectl run -it --rm --image debian:trixie tmp-${RANDOM} -- bash'
alias archupdate='yay -Syu --noconfirm; yay -Scc --noconfirm'
alias arch-rekey='sudo pacman-key --refresh-keys'
alias tgfmt='terragrunt hcl format --non-interactive'
alias tfmt='terraform fmt -recursive -diff'
[[ $(type -P nvim) ]] && alias vim='nvim' vimdiff='nvim -d'
alias nmap-fast='sudo nmap -sS -p- -T5 -Pn'
alias nmap-slow='sudo nmap -sS -p- -T0 -Pn'
## clear
alias clear-journald='sudo journalctl --rotate && sudo journalctl --vacuum-time=1s'
alias clear-vim='rm -rf ~/.vim/autoload/ ~/.vim/plugged/'
alias k='kubectl'

function clear-nvim() {
  local nvim_data="${XDG_DATA_HOME:-${HOME}/.local/share}/nvim"
  local nvim_cache="${XDG_CACHE_HOME:-${HOME}/.cache}/nvim"
  local nvim_state="${XDG_STATE_HOME:-${HOME}/.local/state}/nvim"

  rm -rf "${nvim_data}" "${nvim_cache}" "${nvim_state}"
  mkdir -p "${nvim_state}"
  chmod 700 "${nvim_state}"
}

# Vars
## bash prompt
if [[ -x $(type -P starship) ]]; then
  # A nested shell may inherit the hook names without their functions.
  [[ $(type -t starship_precmd) && ${PROMPT_COMMAND[*]} == *starship_precmd* ]] ||
    eval "$(starship init bash)"
else
  PS1='$(___git_status)'                           # git status
  PS1+='\[\033[01;32m\]\u@\h\[\033[00m\] '         # green user@host
  PS1+='\[\033[01;94m\]\w\[\033[00m\]'             # blue current working directory
  PS1+='\n\[\033[01;$((91+!$?))m\]${?#0}\$\[\033[00m\] ' # green $, or red exit code and $ (# for root)
  PS1+='\[\e]0;\u@\h: \w\a\]'                      # terminal title: user@host: dir

  export PS1
fi

## colored GCC warnings and errors
export GCC_COLORS='error=01;31:warning=01;35:note=01;36:caret=01;32:locus=01:quote=01'
## editor
EDITOR="$(type -P nvim || type -P vim || echo vi)"
export EDITOR VISUAL="${EDITOR}"
# for git gpg
GPG_TTY=$(tty)
export GPG_TTY

# Avoid spawning tput repeatedly during every interactive shell startup.
if [[ ${TERM:-dumb} != dumb ]]; then
  export LESS_TERMCAP_mb=$'\e[1;32m'     # bold green
  export LESS_TERMCAP_md=$'\e[1;36m'     # bold cyan
  export LESS_TERMCAP_me=$'\e[0m'
  export LESS_TERMCAP_so=$'\e[1;33;44m'  # bold yellow on blue
  export LESS_TERMCAP_se=$'\e[0m'
  export LESS_TERMCAP_us=$'\e[4;1;37m'   # underlined bold white
  export LESS_TERMCAP_ue=$'\e[0m'
  export LESS_TERMCAP_mr=$'\e[7m'
  export LESS_TERMCAP_mh=$'\e[2m'
  export LESS_TERMCAP_ZN=''
  export LESS_TERMCAP_ZV=''
  export LESS_TERMCAP_ZO=''
  export LESS_TERMCAP_ZW=''
  # shellcheck disable=SC2016
  export LESS='-R --use-color -Dd+r$Du+b$'
else
  export LESS='-R'
fi
export GROFF_NO_SGR=1 # For Konsole and Gnome-terminal

PAGER="less -RFMIX"
export PAGER

RIPGREP_CONFIG_PATH="${XDG_CONFIG_HOME:-${HOME}/.config}/ripgrep/ripgreprc"
[[ -r "${RIPGREP_CONFIG_PATH}" ]] && export RIPGREP_CONFIG_PATH

# PATH extends
## rbenv
[[ -x $(type -P rbenv) ]] &&
  eval "$(rbenv init -)"

## go
GOPATH="${HOME}/go" &&
  export GOPATH
PATH=$GOPATH/bin:$PATH

## google cloud
[[ -d "/opt/google-cloud-cli/bin" ]] &&
  PATH="$PATH:/opt/google-cloud-cli/bin"

## direnv
[[ -x $(type -P direnv) &&
  ! ($(type -t _direnv_hook) && ${PROMPT_COMMAND[*]} == *_direnv_hook*) ]] &&
  eval "$(direnv hook bash)"

###
# completions
# Load the distro completion framework once. It lazy-loads packaged command
# completions instead of running each command's generator during shell startup.
# shellcheck disable=SC1091
[[ -r /usr/share/bash-completion/bash_completion ]] &&
  source /usr/share/bash-completion/bash_completion
## complete hashicorp-tools
for hashicorp_tool in consul terraform vault packer; do
  [[ -x $(type -P ${hashicorp_tool}) ]] &&
    complete -C "$(type -P ${hashicorp_tool})" ${hashicorp_tool}
done
# complete awscli
[[ -x "$(type -P aws_completer)" ]] &&
  complete -C "$(type -P aws_completer)" aws
# GVM is the Go Version Manager
[[ -s "${HOME}/.gvm/scripts/gvm" ]] && source "${HOME}/.gvm/scripts/gvm"
# complete fzf
for fzf_config in key-bindings completion; do
  # shellcheck disable=SC1090
  [[ -r "/usr/share/fzf/${fzf_config}.bash" ]] && source "/usr/share/fzf/${fzf_config}.bash"
done
# BEGIN_KITTY_SHELL_INTEGRATION
if test -n "$KITTY_INSTALLATION_DIR" -a -e "$KITTY_INSTALLATION_DIR/shell-integration/bash/kitty.bash"; then source "$KITTY_INSTALLATION_DIR/shell-integration/bash/kitty.bash"; fi
# END_KITTY_SHELL_INTEGRATION

_dotfiles_load_checkov_completion() {
  eval "$(register-python-argcomplete checkov)"
  _python_argcomplete "$@"
}

[[ -x "$(type -P checkov)" && -x "$(type -P register-python-argcomplete)" ]] &&
  complete -o nospace -o default -o bashdefault \
    -F _dotfiles_load_checkov_completion checkov

_dotfiles_load_go_task_completion() {
  # The generated script reads TASK_EXE while eval evaluates its output.
  # shellcheck disable=SC2034
  local TASK_EXE=go-task
  eval "$(go-task --completion bash)"
  _task "$@"
}

[[ -x $(type -P go-task) && $(type -t _init_completion) == function ]] &&
  complete -F _dotfiles_load_go_task_completion go-task

[[ -x "${HOME}/.bashrc.d/.env" ]] &&
  source "${HOME}/.bashrc.d/.env"

## final PATH export; nested shells and a repeated source add no duplicates
unique_path=""
IFS=: read -r -a path_entries <<<"${PATH}"
for path_entry in "${path_entries[@]}"; do
  [[ ":${unique_path}:" == *":${path_entry}:"* ]] || unique_path+="${unique_path:+:}${path_entry}"
done
export PATH="${unique_path}"
unset unique_path path_entries path_entry
