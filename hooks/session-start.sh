#!/usr/bin/env bash
# BITFRYX Token Optimizer - Claude Code SessionStart hook (startup, /clear, compaction).
#
# Opt-in: prints the "Session mode" rules from SKILL.md only when this project turned it on
# (`bto.py session on` creates <project>/.bitfryx/session-mode) or BTO_SESSION_MODE=1.
# Otherwise it prints nothing, so it adds no context and costs no tokens.
# BTO_SESSION_MODE=0 forces it off. Never blocks, writes files or uses the network.
set -u

project="${CLAUDE_PROJECT_DIR:-$PWD}"
case "${BTO_SESSION_MODE:-}" in
  0|off|false) exit 0 ;;
  1|on|true) ;;
  *) [ -f "$project/.bitfryx/session-mode" ] || exit 0 ;;
esac

root="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
skill="$root/skills/bitfryx-token-optimizer/SKILL.md"
[ -f "$skill" ] || exit 0

echo "BITFRYX Token Optimizer: session mode is ON for this project (turn it off with: bto.py session off)."
echo "Apply these rules from the first message. For repositories, logs, n8n workflows or handoffs, use the bitfryx-token-optimizer skill and its scripts."
echo
sed -n '/<!-- session-mode:start -->/,/<!-- session-mode:end -->/p' "$skill" | sed '1d;$d'
exit 0
