#!/usr/bin/env bash

set -euo pipefail

RESURRECT_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/tmux/resurrect"
SAVE_FILE="$(readlink -f "$RESURRECT_DIR/last" 2>/dev/null)" || exit 0
[ -f "$SAVE_FILE" ] || exit 0

sleep 3

declare -A claude_sessions
while IFS=$'\t' read -r type session window pane_idx rest; do
    [ "$type" = "pane" ] || continue
    title=$(echo "$rest" | cut -f3)
    if [[ "$title" == *"Claude Code"* ]]; then
        claude_sessions["$session"]=1
    fi
done < "$SAVE_FILE"

for target in $(tmux list-panes -a -F '#{session_name}:#{window_index}.#{pane_index}' 2>/dev/null); do
    session="${target%%:*}"
    [ "${claude_sessions[$session]+x}" ] || continue
    cmd=$(tmux display-message -t "$target" -p '#{pane_current_command}' 2>/dev/null) || continue
    if [ "$cmd" = "bash" ] || [ "$cmd" = "zsh" ]; then
        tmux send-keys -t "$target" "claude --continue" Enter
    fi
done
