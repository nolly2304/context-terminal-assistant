# Context-based Terminal Assistant: zsh plugin (zsh 5.8 or later).
#
# Records each command with its context and asks the local engine for suggestions,
# shown inline in grey by zsh-autosuggestions. Load it AFTER zsh-autosuggestions:
#
#     source /path/to/zsh-autosuggestions/zsh-autosuggestions.zsh
#     source /path/to/context-terminal-assistant/plugin/cta.plugin.zsh
#
# The engine runs in the background, one per user, and is started on demand.
# Nothing leaves this machine. A command typed with a leading space is not recorded;
# `cta pause` stops recording; `cta forget` deletes everything recorded.
#
# Settings (set before sourcing):
#   CTA_PYTHON   Python 3.9+ to run the engine with (default: python3)
#   CTA_SOCKET   engine socket (default: $XDG_STATE_HOME/cta/ctad.sock)

[[ -n ${ZSH_VERSION:-} ]] || return 0
[[ -o interactive ]] || return 0
zmodload zsh/datetime zsh/net/socket 2>/dev/null || return 0
autoload -Uz add-zsh-hook

typeset -g CTA_ROOT=${CTA_ROOT:-${${(%):-%x}:A:h:h}}
: ${CTA_PYTHON:=python3}
: ${CTA_SOCKET:=${XDG_STATE_HOME:-$HOME/.local/state}/cta/ctad.sock}
# Unix socket paths are limited to about 104 bytes (same rule as the engine).
(( ${#CTA_SOCKET} > 100 )) && CTA_SOCKET=${${TMPDIR:-/tmp}%/}/cta-$UID/ctad.sock
typeset -g __cta_session="${HOST:-host}-$$-$EPOCHSECONDS"
typeset -g __cta_cmd="" __cta_cwd="" __cta_branch="" __cta_dirty=""
typeset -gi __cta_pending=0 __cta_last_start=0

# The `cta` command (pause, forget, import, ...), runnable without installing anything.
cta() {
    PYTHONPATH="$CTA_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" CTA_SOCKET=$CTA_SOCKET \
        command $CTA_PYTHON -m cta.cli "$@"
}

__cta_json() {
    # Print $1 as a JSON string.
    local s=$1
    s=${s//\\/\\\\}
    s=${s//\"/\\\"}
    s=${s//$'\n'/\\n}
    s=${s//$'\r'/\\r}
    s=${s//$'\t'/\\t}
    print -rn -- "\"$s\""
}

__cta_request() {
    # Send one JSON request ($1); the reply line is left in $REPLY. Fails fast if the
    # engine is not running, so the shell never waits on it.
    local fd reply=""
    zsocket $CTA_SOCKET 2>/dev/null || return 1
    fd=$REPLY
    print -r -- "$1" >&$fd
    read -r -t 1 reply <&$fd
    exec {fd}>&-
    REPLY=$reply
    [[ -n $reply ]]
}

__cta_start() {
    # Start the engine in the background, at most once every 30 seconds.
    (( EPOCHSECONDS - __cta_last_start < 30 )) && return
    __cta_last_start=$EPOCHSECONDS
    cta start >/dev/null 2>&1 &!
}

__cta_context() {
    # Context at the moment the next command is typed: directory and Git state.
    __cta_cwd=$PWD
    __cta_branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null) || __cta_branch=""
    __cta_dirty=""
    if [[ -n $__cta_branch ]]; then
        if git diff --no-ext-diff --quiet HEAD -- 2>/dev/null; then
            __cta_dirty=false
        else
            __cta_dirty=true
        fi
    fi
}

__cta_preexec() {
    __cta_pending=0
    [[ $1 == ' '* ]] && return          # leading space: do not record
    [[ -z ${1//[[:space:]]/} ]] && return
    __cta_cmd=$1
    __cta_pending=1
}

__cta_precmd() {
    local exit_status=$?   # must be the first statement
    if (( __cta_pending )) && [[ -n $__cta_cwd ]]; then
        local req="{\"op\":\"record\",\"t\":$EPOCHSECONDS,\"host\":$(__cta_json "${HOST:-}"),\"session\":$(__cta_json "$__cta_session"),\"cwd\":$(__cta_json "$__cta_cwd"),\"git_branch\":$( [[ -n $__cta_branch ]] && __cta_json "$__cta_branch" || print -rn null),\"git_dirty\":${__cta_dirty:-null},\"exit\":$exit_status,\"line\":$(__cta_json "$__cta_cmd")}"
        __cta_request "$req" || __cta_start
    fi
    __cta_pending=0
    __cta_context
    return $exit_status
}

# zsh-autosuggestions strategy: sets $suggestion to the engine's best continuation.
_zsh_autosuggest_strategy_cta() {
    emulate -L zsh
    typeset -g suggestion=""
    local req="{\"op\":\"suggest\",\"prefix\":$(__cta_json "$1"),\"cwd\":$(__cta_json "$PWD"),\"session\":$(__cta_json "$__cta_session")}"
    __cta_request "$req" || return
    local s=$REPLY
    [[ $s == '{"suggestion":"'*'"}' ]] || return
    s=${s#'{"suggestion":"'}
    s=${s%'"}'}
    # Undo JSON escaping (the engine never suggests multi-line commands).
    s=${s//\\\\/$'\x01'}
    s=${s//\\\"/\"}
    s=${s//\\t/$'\t'}
    s=${s//$'\x01'/\\}
    [[ $s == "$1"* ]] && suggestion=$s
}

# Put the cta strategy first, keeping the plugin's own history strategy as the fallback
# when the engine is not running.
if (( ${+ZSH_AUTOSUGGEST_STRATEGY} )); then
    (( ${ZSH_AUTOSUGGEST_STRATEGY[(Ie)cta]} )) || ZSH_AUTOSUGGEST_STRATEGY=(cta $ZSH_AUTOSUGGEST_STRATEGY)
else
    typeset -ga ZSH_AUTOSUGGEST_STRATEGY=(cta history)
fi

add-zsh-hook preexec __cta_preexec
add-zsh-hook precmd __cta_precmd
__cta_request '{"op":"ping"}' || __cta_start
