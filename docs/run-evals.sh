#!/usr/bin/env bash
# docs/run-evals.sh [claude plugin eval options]
#
# Builder tool (doesn't ship): run the plugin's eval suite (solution/evals/) with and
# without the plugin, as a top-level Claude Code process (see docs/live-test.sh for why
# a nested `claude` started from inside a session must drop the parent's variables).
# The scaffolds are our own scripts, so --scaffold and --trust-plugin are passed.
#
# Effort: set CLAUDE_CODE_EFFORT_LEVEL (low, medium, high...) in the environment; it reaches every
# run (a probe case printed it from inside a run, 7 Dec). Save results with --json <file>, then
# docs/eval-summary.py turns that file into the committed summary in solution/evals/results/.
# The tool's own raw output (aggregate-result.json, report.html) goes to $TMPDIR/results/<time>,
# not into the repo: it holds prompts and paths, and an editor that commits on save would commit it.
#
# TMPDIR: the runner puts each run in $TMPDIR/claude-eval-*, and its sandbox denies writes to
# all of /tmp, which wins over the run's own allowance. Under /tmp, Claude's Bash can't write
# the workspace and every command reports exit 1 (v2.1.332). So runs go outside /tmp.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
export TMPDIR="${TWICE_EVAL_TMP:-$(dirname "$here")/twice-sandbox/evaltmp}"
mkdir -p "$TMPDIR"
cd "$here"
exec env -u CLAUDECODE -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_ENTRYPOINT \
  -u CLAUDE_CODE_CHILD_NOTES_DIR -u CLAUDE_CODE_MESSAGING_SOCKET -u CLAUDE_CODE_MESSAGING_TOKEN \
  -u CLAUDE_CODE_SESSION_ATTENDED -u CLAUDE_PID -u CLAUDE_CODE_EXECPATH -u CLAUDE_EFFORT -u CLAUDE_CODE_PLUGIN_DIRS \
  CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false SHELL=/bin/bash \
  claude plugin eval solution --ablation with-without --scaffold --trust-plugin \
  --output-dir "$TMPDIR/results/$(date -u +%Y%m%dT%H%M%SZ)" \
  --allow-tools Bash Write Edit "$@" < /dev/null
