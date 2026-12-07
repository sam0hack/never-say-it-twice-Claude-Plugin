#!/usr/bin/env bash
# docs/demo/rehearse.sh <folder> [model]
#
# Builder tool (doesn't ship): run the demo video's prompts headlessly, in order, from a freshly built
# demo repo (docs/demo/setup.sh), and print what twice did after each one: the notices the user sees,
# the commands Claude ran, the end of Claude's answer, and the ledger. Use it before recording, and after
# any change to the plugin.
#
# The prompts come from the ```prompt blocks in docs/demo/SCRIPT.md (new | continue | worktree), so the
# script and the rehearsal can't drift apart. Runs go through docs/live-test.sh: a top-level session with
# only the plugin loaded. A headless run can't answer a permission prompt, so it allows Edit, Write, Read
# and git/npm/pnpm/node/ls/cat commands. Everything else is refused, `twice allow-once` included, as when
# you choose No in the video. Effort: CLAUDE_CODE_EFFORT_LEVEL, low unless you set it.
set -uo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
[ $# -ge 1 ] || { echo "usage: docs/demo/rehearse.sh <folder> [model]   e.g. docs/demo/rehearse.sh ~/twice-demo sonnet"; exit 2; }
model="${2:-sonnet}"
export CLAUDE_CODE_EFFORT_LEVEL="${CLAUDE_CODE_EFFORT_LEVEL:-low}"
"$here/docs/demo/setup.sh" "$1" >/dev/null || exit 1
repo="$(cd "$1" && pwd)"
tools="Edit Write Read Bash(git:*) Bash(npm:*) Bash(pnpm:*) Bash(node:*) Bash(ls:*) Bash(cat:*)"
transcripts="$HOME/.claude/projects"
enc() { printf %s "$1" | sed 's/[^A-Za-z0-9]/-/g'; }  # how Claude Code names a project's transcript folder

report() {  # $1 = the folder the session ran in
  local f
  f=$(ls -t "$transcripts/$(enc "$1")"/*.jsonl 2>/dev/null | head -1)
  [ -n "$f" ] || { echo "   (no transcript found)"; return; }
  python3 - "$f" <<'EOF'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
start = max(i for i, r in enumerate(rows)
            if r.get("type") == "user" and isinstance((r.get("message") or {}).get("content"), str))
said = []
for r in rows[start:]:
    content = (r.get("message") or {}).get("content")
    if r.get("type") == "assistant" and isinstance(content, list):
        for b in content:
            if b.get("type") == "tool_use" and b.get("name") in ("Bash", "Edit", "Write"):
                arg = b["input"].get("command") or b["input"].get("file_path") or ""
                print("    {}: {}".format(b["name"], arg[:110].replace("\n", " / ")))
            elif b.get("type") == "text":
                said.append(b["text"])
    a = r.get("attachment") or {}
    if a.get("type") == "hook_system_message":
        print("   NOTICE: " + str(a.get("content"))[:170])
    if r.get("type") == "user" and isinstance(content, list):
        for b in content:
            if b.get("type") == "tool_result" and "twice: blocked by" in str(b.get("content")):
                print("   BLOCKED: " + str(b.get("content")).split("\n")[0][:150])
if said:
    print("   SAYS: " + said[-1][:400].replace("\n", " / "))
EOF
  echo "   ledger: $(python3 -c "
import json, sys
print(' '.join(json.loads(l)['kind'] for l in open(sys.argv[1], encoding='utf-8')))" "$1/.claude/memory/agreements.jsonl" 2>/dev/null)"
}

n=0
while IFS=$'\t' read -r kind prompt; do
  n=$((n + 1))
  case "$kind" in
    new) args=(); dir="$repo" ;;
    continue) args=(--continue); dir="$repo" ;;
    worktree) args=(--worktree demo); dir="$repo/.claude/worktrees/demo" ;;
    *) echo "unknown prompt block kind: $kind"; exit 2 ;;
  esac
  echo "== $n ($kind): $prompt"
  t0=$SECONDS
  "$here/docs/live-test.sh" "$repo" --model "$model" "${args[@]}" --allowedTools $tools -- "$prompt" >/dev/null 2>&1
  echo "   ($((SECONDS - t0)) s)"
  report "$dir"
done < <(python3 - "$here/docs/demo/SCRIPT.md" <<'EOF'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
for kind, body in re.findall(r"^```prompt (\w+)\n(.*?)\n```", text, re.S | re.M):
    print("{}\t{}".format(kind, " ".join(body.split())))
EOF
)
echo "== CLAUDE.md in the demo repo:"
git -C "$repo" diff -- CLAUDE.md | grep '^[-+]-' || echo "   unchanged"
