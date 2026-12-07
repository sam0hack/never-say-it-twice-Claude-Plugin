"""PreToolUse: our own command goes through; confirmed rules block.

Bash:
- A plain `twice` call is noted in .twice/last-call.json (the session-id
  fallback) and allowed without a prompt.
- A twice *write* call in an unsafe shape (chained, redirected, unquoted
  heredoc) is denied with the exact shape that works.
Bash / Edit / Write / MultiEdit / NotebookEdit:
- If the call matches a rule's `breaks` pattern, `lib/enforce.py` either denies
  it (confirmed rule, with full provenance), or lets it through, records the
  break as the rule's second signal, and tells Claude.
Anything else: no opinion, so Claude Code's normal permission rules apply.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import enforce, hookio, ledger, paths, session  # noqa: E402
from lib.owncmd import is_malformed_write, is_own_command  # noqa: E402

HOW_TO = ("twice: run `twice` as a Bash command of its own, nothing chained before it, with the JSON "
          "in a quoted heredoc:\ntwice add <<'EOF'\n{...}\nEOF\n"
          "Other plain twice commands may follow on their own lines.")
ENFORCED_TOOLS = ("Bash",) + enforce.FILE_TOOLS


def main(event):
    tool = event.get("tool_name")
    if tool not in ENFORCED_TOOLS:
        return None
    root = paths.find_root(event.get("cwd"))
    ledger.prepare(root)  # a checkout or a new worktree since the last hook: rules agreed elsewhere apply here too
    if tool == "Bash":
        command = (event.get("tool_input") or {}).get("command") or ""
        if is_own_command(command):
            session.record_call(root, event.get("session_id"))
            return hookio.answer(
                "PreToolUse",
                permissionDecision="allow",
                permissionDecisionReason="twice: its own command; it only reads and writes this project's memory",
            )
        if is_malformed_write(command):
            return hookio.answer("PreToolUse", permissionDecision="deny", permissionDecisionReason=HOW_TO)
    if not paths.ledger_path(root).is_file():
        return None
    verdict = enforce.check(root, event)
    if not verdict:
        return None
    if "deny" in verdict:
        return hookio.answer("PreToolUse", permissionDecision="deny", permissionDecisionReason=verdict["deny"])
    return hookio.answer("PreToolUse", context=verdict["warn"], user_message=verdict["notice"])


if __name__ == "__main__":
    hookio.run(main)
