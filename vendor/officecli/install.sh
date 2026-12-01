#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Symlink OfficeCLI skills (entry-point `officecli` by default, plus optional specialized skills)
# into agent skill directories across the system.
#
# Usage:
#   ./install.sh                            # link `officecli` into Claude Code, Antigravity, ~/.agents, and workspace .agents
#   ./install.sh --claude                   # link into Claude Code only
#   ./install.sh --antigravity              # link into Antigravity only
#   ./install.sh --agents                   # link into ~/.agents/skills only
#   ./install.sh --workspace                # link into current workspace .agents/skills only
#   ./install.sh --all-agents               # link into Claude, Antigravity, ~/.agents, ~/.codex, and workspace .agents
#   ./install.sh --all-skills               # link `officecli` plus all 10 specialized Office skills
#   ./install.sh --skill <name>             # link `officecli` plus a specific skill (e.g. officecli-pptx, morph-ppt)
#   ./install.sh --uninstall                # remove links created by this installer

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

targets=()
selected_skills=()
install_all_skills=false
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
    --all-skills)   install_all_skills=true ;;
    --skill)
      if [[ $# -lt 2 ]]; then
        echo "Missing argument for --skill" >&2
        exit 2
      fi
      selected_skills+=("$2")
      shift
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

if [[ "$mode" == "uninstall" ]]; then
  while IFS= read -r skill_md; do
    src_dir="$(dirname "$skill_md")"
    skill_name="$(basename "$src_dir")"
    for target_root in "${targets[@]}"; do
      dest="$target_root/$skill_name"
      if [[ -L "$dest" ]]; then
        rm -f "$dest"
        echo "Removed symlink: $dest"
      fi
    done
  done < <(find "$SCRIPT_DIR/skills" -mindepth 2 -maxdepth 2 -name "SKILL.md" -type f | sort)
  exit 0
fi

skill_sources=("$SCRIPT_DIR/skills/officecli")

if [[ "$install_all_skills" == true ]]; then
  while IFS= read -r skill_md; do
    skill_sources+=("$(dirname "$skill_md")")
  done < <(find "$SCRIPT_DIR/skills" -mindepth 2 -maxdepth 2 -name "SKILL.md" -type f | sort)
elif [[ ${#selected_skills[@]} -gt 0 ]]; then
  for name in "${selected_skills[@]}"; do
    candidate="$SCRIPT_DIR/skills/$name"
    if [[ ! -f "$candidate/SKILL.md" ]]; then
      candidate="$SCRIPT_DIR/skills/officecli-$name"
    fi
    if [[ ! -f "$candidate/SKILL.md" ]]; then
      echo "Unknown OfficeCLI skill: $name" >&2
      exit 2
    fi
    skill_sources+=("$candidate")
  done
fi

unique_sources=()
for src in "${skill_sources[@]}"; do
  seen=false
  for u in "${unique_sources[@]:-}"; do
    if [[ "$u" == "$src" ]]; then
      seen=true
      break
    fi
  done
  if [[ "$seen" == false ]]; then
    unique_sources+=("$src")
  fi
done

for target_root in "${targets[@]}"; do
  mkdir -p "$target_root"
  for src in "${unique_sources[@]}"; do
    skill_name="$(basename "$src")"
    dest="$target_root/$skill_name"
    ln -sfn "$src" "$dest"
    echo "Linked: $dest -> $src"
  done
done
