"""PreToolUse: let our own `twice` command run without a permission prompt.

Step 3: auto-allow only. Blocking confirmed rules arrives in Step 7.
- A plain `twice` call: noted in .twice/last-call.json (the Bash tool gives
  commands no session variable, and `twice add` needs it for
  `source.session`), then allowed.
- A twice *write* call in an unsafe shape (chained, redirected, unquoted
  heredoc): denied with the exact shape that works, so Claude can retry at
  once. Without this it would hit a permission refusal with no hint.
- Anything else: no opinion; Claude Code's normal permission rules apply.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import hookio, paths, session  # noqa: E402
from lib.owncmd import is_malformed_write, is_own_command  # noqa: E402

HOW_TO = ("twice: run `twice` as a Bash command of its own, nothing chained before it, with the JSON "
          "in a quoted heredoc:\ntwice add <<'EOF'\n{...}\nEOF\n"
          "Other plain twice commands may follow on their own lines.")


def main(event):
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command") or ""
    if is_own_command(command):
        root = paths.find_root(event.get("cwd"))
        session.record_call(root, event.get("session_id"))
        return hookio.answer(
            "PreToolUse",
            permissionDecision="allow",
            permissionDecisionReason="twice: its own command; it only reads and writes this project's memory",
        )
    if is_malformed_write(command):
        return hookio.answer("PreToolUse", permissionDecision="deny", permissionDecisionReason=HOW_TO)
    return None


if __name__ == "__main__":
    hookio.run(main)
