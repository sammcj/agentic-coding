#!/usr/bin/env bash
set -euo pipefail

# nono can't prompt for file access on macOS, so its claude profile allows ~/Downloads
# and this hook asks instead. tmp, videos, the folder Claude started in and paths passed
# to cc (CC_GRANTED_PATHS, set by nono-claude) stay prompt-free.

shopt -s nocasematch # the filesystem ignores case

FILE_PATH=$(jq -r '.tool_input.file_path // empty')
DOWNLOADS="$HOME/Downloads"
[[ "$FILE_PATH" == "$DOWNLOADS"/* ]] || exit 0

if [[ "$FILE_PATH" != */../* ]]; then
  IFS=: read -ra free <<<"$DOWNLOADS/tmp:$DOWNLOADS/videos:${CC_GRANTED_PATHS:-}"
  if [[ "${CLAUDE_PROJECT_DIR:-}" == "$DOWNLOADS"* ]]; then free+=("$CLAUDE_PROJECT_DIR"); fi
  for dir in "${free[@]}"; do
    if [[ -n "$dir" && ("$FILE_PATH" == "$dir" || "$FILE_PATH" == "$dir"/*) ]]; then exit 0; fi
  done
fi

jq -n '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    permissionDecision: "ask",
    permissionDecisionReason: "Write to ~/Downloads"
  }
}'
