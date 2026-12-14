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
# Keys:
#   Tab          accept the suggestion; a long one is accepted in two parts
#                (no suggestion: Tab completes file names as usual)
#   Down / Up    choose another suggestion from the list under the command line
#   Right arrow  accept the whole suggestion at once
#
# Settings (set before sourcing):
#   CTA_PYTHON        Python 3.9+ to run the engine with (default: python3)
#   CTA_SOCKET        engine socket (default: $XDG_STATE_HOME/cta/ctad.sock)
#   CTA_LIST_SIZE     suggestions in the list under the command line; 0 hides it (default: 5)
#   CTA_SUGGEST_STYLE how suggestions are drawn (default: fg=cyan, readable on light and
#                     dark themes; used unless ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE was changed)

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

__cta_unjson() {
    # Undo JSON string escaping in $1 into $REPLY (the engine never sends newlines inside
    # a suggestion; in a list, \n separates the lines).
    local s=$1
    s=${s//\\\\/$'\x01'}
    s=${s//\\\"/\"}
    s=${s//\\t/$'\t'}
    s=${s//\\n/$'\n'}
    REPLY=${s//$'\x01'/\\}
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
    __cta_unjson "$s"
    [[ $REPLY == "$1"* ]] && suggestion=$REPLY
}

# --- Accepting with Tab, in parts -----------------------------------------------------

__cta_chunk() {
    # The part of the suggestion $1 that one Tab accepts, into $REPLY. Up to three words
    # are accepted at once; a longer one stops before its first |, &&, || or ; or else
    # about halfway, so a second Tab accepts the rest.
    emulate -L zsh
    local rest=$1
    local -a w=(${(z)rest})
    if (( ${#w} <= 3 )); then
        REPLY=$rest
        return
    fi
    local -i i n=${#w} take pos=1 idx
    for (( i = 2; i <= n; i++ )); do
        [[ ${w[i]} == ('|'|'||'|'&&'|';'|'|&') ]] && break
    done
    if (( i <= n )); then take=$(( i - 1 )); else take=$(( (n + 1) / 2 )); fi
    for (( i = 1; i <= take; i++ )); do
        idx=${${rest[pos,-1]}[(i)${w[i]}]}
        pos=$(( pos + idx - 1 + ${#w[i]} ))
    done
    REPLY=${rest[1,pos-1]}
}

__cta_show() {
    # Redraw the suggestion highlight after changing POSTDISPLAY ourselves.
    (( $+functions[_zsh_autosuggest_highlight_reset] )) && _zsh_autosuggest_highlight_reset
    (( $+functions[_zsh_autosuggest_highlight_apply] )) && _zsh_autosuggest_highlight_apply
}

typeset -g __cta_tab_fallback=expand-or-complete
cta-tab() {
    if [[ -n $POSTDISPLAY && $CURSOR -eq ${#BUFFER} ]]; then
        __cta_chunk "$POSTDISPLAY"
        local part=$REPLY
        BUFFER+=$part
        POSTDISPLAY=${POSTDISPLAY#"$part"}
        CURSOR=${#BUFFER}
        __cta_show
        __cta_list_for=""   # refresh the list for the new text
    else
        zle $__cta_tab_fallback
    fi
}

# --- The list of suggestions under the command line -----------------------------------

: ${CTA_LIST_SIZE:=5}
typeset -ga __cta_list=()
typeset -g __cta_list_for=""
typeset -gi __cta_sel=0

__cta_list_draw() {
    if (( ${#__cta_list} < 2 )); then
        zle -M ""
        return
    fi
    local out="" line mark nl=$'\n'
    local -i i width=$(( ${COLUMNS:-80} - 4 ))
    for (( i = 1; i <= ${#__cta_list}; i++ )); do
        line=${__cta_list[i]}
        (( ${#line} > width )) && line="${line[1,width-1]}…"
        (( i == __cta_sel )) && mark="› " || mark="  "
        out+="${out:+$nl}$mark$line"
    done
    zle -M -- "$out"
}

__cta_list_update() {
    # Runs before every redraw; asks the engine only when the text has changed.
    (( CTA_LIST_SIZE > 0 )) || return
    [[ $BUFFER == "$__cta_list_for" ]] && return
    __cta_list_for=$BUFFER
    __cta_list=()
    __cta_sel=0
    if [[ -n ${BUFFER//[[:space:]]/} && $CURSOR -eq ${#BUFFER} ]]; then
        local req="{\"op\":\"complete\",\"k\":$CTA_LIST_SIZE,\"prefix\":$(__cta_json "$BUFFER"),\"cwd\":$(__cta_json "$PWD")}"
        if __cta_request "$req" && [[ $REPLY == '{"lines":"'* ]]; then
            local s=${REPLY#'{"lines":"'}
            s=${s%%'","candidates":'*}
            __cta_unjson "$s"
            [[ -n $REPLY ]] && __cta_list=("${(@f)REPLY}")
            __cta_sel=1
        fi
    fi
    __cta_list_draw
}

__cta_list_move() {
    # $1 = +1 (down) or -1 (up); makes the chosen line the suggestion.
    (( __cta_sel = (__cta_sel - 1 + $1 + ${#__cta_list}) % ${#__cta_list} + 1 ))
    POSTDISPLAY=${__cta_list[__cta_sel]#"$BUFFER"}
    __cta_show
    __cta_list_draw
}

typeset -g __cta_down_fallback=down-line-or-history __cta_up_fallback=up-line-or-history
cta-down() {
    if (( ${#__cta_list} > 1 )) && [[ $BUFFER == "$__cta_list_for" ]]; then
        __cta_list_move 1
    else
        zle $__cta_down_fallback
    fi
}
cta-up() {
    if (( ${#__cta_list} > 1 )) && [[ $BUFFER == "$__cta_list_for" ]]; then
        __cta_list_move -1
    else
        zle $__cta_up_fallback
    fi
}

__cta_line_finish() {
    __cta_list=()
    __cta_list_for=""
    zle -M ""
}

# --- Wiring ---------------------------------------------------------------------------

# Put the cta strategy first, keeping the plugin's own history strategy as the fallback
# when the engine is not running.
if (( ${+ZSH_AUTOSUGGEST_STRATEGY} )); then
    (( ${ZSH_AUTOSUGGEST_STRATEGY[(Ie)cta]} )) || ZSH_AUTOSUGGEST_STRATEGY=(cta $ZSH_AUTOSUGGEST_STRATEGY)
else
    typeset -ga ZSH_AUTOSUGGEST_STRATEGY=(cta history)
fi

# A suggestion colour that reads on light and dark themes, unless the user chose one.
if [[ ${ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE:-fg=8} == fg=8 ]]; then
    typeset -g ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE=${CTA_SUGGEST_STYLE:-fg=cyan}
fi

# Our widgets manage the suggestion themselves.
typeset -ga ZSH_AUTOSUGGEST_IGNORE_WIDGETS
ZSH_AUTOSUGGEST_IGNORE_WIDGETS+=(cta-tab cta-down cta-up)

zle -N cta-tab
zle -N cta-down
zle -N cta-up
() {
    local km seq old
    for km in emacs viins; do
        old=${${(z)$(bindkey -M $km '^I')}[2]}
        [[ -n $old && $old != cta-tab && $old != undefined-key ]] && __cta_tab_fallback=$old
        bindkey -M $km '^I' cta-tab
        for seq in '^[[B' '^[OB'; do
            old=${${(z)$(bindkey -M $km $seq)}[2]}
            [[ -n $old && $old != cta-down && $old != undefined-key ]] && __cta_down_fallback=$old
            bindkey -M $km $seq cta-down
        done
        for seq in '^[[A' '^[OA'; do
            old=${${(z)$(bindkey -M $km $seq)}[2]}
            [[ -n $old && $old != cta-up && $old != undefined-key ]] && __cta_up_fallback=$old
            bindkey -M $km $seq cta-up
        done
    done
}

autoload -Uz add-zle-hook-widget
add-zle-hook-widget line-pre-redraw __cta_list_update
add-zle-hook-widget line-finish __cta_line_finish

add-zsh-hook preexec __cta_preexec
add-zsh-hook precmd __cta_precmd
__cta_request '{"op":"ping"}' || __cta_start
