#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Symlink `humanizer` skill into agent skill directories across the system.
#
# Usage:
#   ./install.sh                  # link into Claude Code, Antigravity, ~/.agents, and workspace .agents
#   ./install.sh --claude         # link into Claude Code only
#   ./install.sh --antigravity    # link into Antigravity only
#   ./install.sh --agents         # link into ~/.agents/skills only
#   ./install.sh --workspace      # link into current workspace .agents/skills only
#   ./install.sh --all-agents     # link into Claude, Antigravity, ~/.agents, ~/.codex, and workspace .agents
#   ./install.sh --uninstall      # remove symlinks

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="$SCRIPT_DIR/skills/humanizer"

targets=()
mode=install

while [[ $# -gt 0 ]]; do
  case "$1" in
    --claude)       targets+=("$HOME/.claude/skills") ;;
    --antigravity)  targets+=("$HOME/.gemini/antigravity/skills") ;;
    --agents)       targets+=("$HOME/.agents/skills") ;;
    --workspace)    targets+=("$(pwd)/.agents/skills") ;;
    --all-agents)
      targets+=(
        "$HOME/.claude/skills"
        "$HOME/.gemini/antigravity/skills"
        "$HOME/.agents/skills"
        "$HOME/.codex/skills"
        "$(pwd)/.agents/skills"
      )
      ;;
    --uninstall)    mode=uninstall ;;
    -h|--help)
      awk 'NR>1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "Unknown flag: $1" >&2
      exit 2
      ;;
  esac
  shift
done

if [[ ${#targets[@]} -eq 0 ]]; then
  targets=(
    "$HOME/.claude/skills"
    "$HOME/.gemini/antigravity/skills"
    "$HOME/.agents/skills"
    "$(pwd)/.agents/skills"
  )
fi

for target_root in "${targets[@]}"; do
  dest="$target_root/humanizer"
  if [[ "$mode" == "uninstall" ]]; then
    if [[ -L "$dest" ]]; then
      rm -f "$dest"
      echo "Removed symlink: $dest"
    fi
  else
    mkdir -p "$target_root"
    ln -sfn "$SKILL_SRC" "$dest"
    echo "Linked: $dest -> $SKILL_SRC"
  fi
done
