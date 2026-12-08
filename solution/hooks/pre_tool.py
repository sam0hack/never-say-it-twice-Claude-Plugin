"""PreToolUse: our own command goes through; confirmed rules block.

Bash:
- A plain `twice` call is noted in .twice/last-call.json (the session-id
  fallback) and allowed without a prompt.
- A twice *write* call in an unsafe shape (chained, redirected, unquoted
  heredoc) is denied with the exact shape that works.
- `twice allow-once` (an exception to a confirmed rule) always asks the user,
  in every permission mode that asks at all: auto mode would otherwise approve
  it on Claude's word (seen live).
Bash / Edit / Write / MultiEdit / NotebookEdit:
- If the call matches a rule's `breaks` pattern, `lib/enforce.py` either denies
  it (confirmed rule, with full provenance), or lets it through and notes the
  break; PostToolUse records it as the rule's second signal once the call has
  really run, and tells Claude.
Anything else: no opinion, so Claude Code's normal permission rules apply.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import enforce, hookio, ledger, paths, session  # noqa: E402
from lib.owncmd import is_malformed_write, is_own_command  # noqa: E402

HOW_TO = ("twice: run `twice` as a Bash command of its own, nothing chained before it, with the JSON "
          "in a quoted heredoc:\ntwice add <<'EOF'\n{...}\nEOF\n"
          "Other plain twice commands may follow on their own lines, and more rules each with "
          "their own quoted heredoc.")
ASK_USER = re.compile(r"\btwice\s+allow-once\b")
ASK_REASON = ("twice: this makes an exception to a confirmed rule, for one call. "
              "Only you can allow it: approve it only if you asked for it.")
ENFORCED_TOOLS = ("Bash",) + enforce.FILE_TOOLS


def main(event):
    tool = event.get("tool_name")
    if tool not in ENFORCED_TOOLS:
        return None
    root = paths.find_root(event.get("cwd"))
    ledger.prepare(root)  # a checkout or a new worktree since the last hook: rules agreed elsewhere apply here too
    if tool == "Bash":
        command = (event.get("tool_input") or {}).get("command") or ""
        if ASK_USER.search(command):
            session.record_call(root, event.get("session_id"))  # so `twice allow-once` knows the session
            return hookio.answer("PreToolUse", permissionDecision="ask", permissionDecisionReason=ASK_REASON)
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
    return hookio.answer("PreToolUse", permissionDecision="deny", permissionDecisionReason=verdict["deny"])


if __name__ == "__main__":
    hookio.run(main)
