#!/usr/bin/env bash
# Install writing-technical-japanese for Claude Code and Codex (Linux / WSL / macOS).
# Re-running is safe: the skill is replaced and the instruction block is updated, not duplicated.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
NAME="writing-technical-japanese"
BEGIN="<!-- ${NAME}:begin -->"
END="<!-- ${NAME}:end -->"

# 1. Skill folders
for dir in "$HOME/.claude/skills" "$HOME/.agents/skills"; do
  mkdir -p "$dir"
  rm -rf "${dir:?}/${NAME:?}"
  cp -R "$HERE/$NAME" "$dir/$NAME"
  echo "skill   -> $dir/$NAME"
done

# 2. Always-on instructions
codex_home="${CODEX_HOME:-$HOME/.codex}"
codex_file="$codex_home/AGENTS.md"
if [ -s "$codex_home/AGENTS.override.md" ]; then
  codex_file="$codex_home/AGENTS.override.md"   # Codex reads only this file when it exists
fi

for f in "$HOME/.claude/CLAUDE.md" "$codex_file"; do
  mkdir -p "$(dirname "$f")"
  touch "$f"
  # remove an earlier copy of the block, then append the current one
  sed -i.bak "/^${BEGIN}\$/,/^${END}\$/d" "$f" && rm -f "$f.bak"
  # drop trailing blank lines so re-runs do not pile them up
  awk '{ lines[NR] = $0 } END { n = NR; while (n > 0 && lines[n] ~ /^[[:space:]]*$/) n--; for (i = 1; i <= n; i++) print lines[i] }' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
  {
    if [ -s "$f" ]; then printf '\n'; fi
    echo "$BEGIN"
    cat "$HERE/short.md"
    echo "$END"
  } >> "$f"
  echo "rules   -> $f"
done

echo "Done. Restart Claude Code and Codex."
