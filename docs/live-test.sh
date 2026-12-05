#!/usr/bin/env bash
# docs/live-test.sh <repo> [claude options] -- "<prompt>"
#
# Builder tool (doesn't ship): run the plugin in <repo> as a headless, top-level Claude Code session,
# isolated like ./try-plugin. Use it when an agent (or a script) runs live tests from inside another
# Claude Code session.
#
# Why not plain `claude -p` from inside a session:
#   - the nested claude inherits CLAUDE_CODE_CHILD_SESSION and the parent's session variables, so it
#     runs as a child session (no project CLAUDE.md or .claude/rules at startup);
#   - Claude Code won't load CLAUDE.md or .claude/rules/ from a session scratchpad
#     (/tmp/claude-<uid>/<project>/<session>/scratchpad), so keep test repos elsewhere,
#     e.g. /mnt/data/AI/twice-sandbox/<name>.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
[ $# -ge 1 ] && [ -d "$1" ] || { echo "usage: docs/live-test.sh <repo> [claude options] -- \"<prompt>\""; exit 2; }
repo="$1"; shift
case "$repo" in /tmp/claude-*/*/scratchpad*) echo "refusing: $repo is in a session scratchpad (CLAUDE.md and rules won't load there)"; exit 2 ;; esac
cd "$repo"
exec env -u CLAUDECODE -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_ENTRYPOINT \
  -u CLAUDE_CODE_CHILD_NOTES_DIR -u CLAUDE_CODE_MESSAGING_SOCKET -u CLAUDE_CODE_MESSAGING_TOKEN \
  -u CLAUDE_CODE_SESSION_ATTENDED -u CLAUDE_PID -u CLAUDE_CODE_EXECPATH -u CLAUDE_EFFORT -u CLAUDE_CODE_PLUGIN_DIRS \
  CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
  claude -p --setting-sources project,local --plugin-dir "$here/solution" "$@" < /dev/null
