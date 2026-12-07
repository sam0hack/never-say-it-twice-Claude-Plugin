"""PostToolUseFailure (Bash): a command failed. Remember it, so a later fix becomes a lesson.
A break that PreToolUse noted for this command didn't happen: it's dropped, not recorded.

Verified 2026-12-05: a Bash command that exits non-zero fires this event (with
`error: "Exit code N\n<stderr>"`), not PostToolUse. See lib/failures.py.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import enforce, failures, hookio, ledger, paths  # noqa: E402


def main(event):
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command") or ""
    root = paths.find_root(event.get("cwd"))
    ledger.prepare(root)  # queued lines from a sandboxed `twice`; the clone's copy (other branches, worktrees)
    enforce.settle(root, event, ran=False)
    out = failures.on_failure(root, event.get("session_id"), command, str(event.get("error") or ""),
                              bool(event.get("is_interrupt")))
    if not out:
        return None
    context, notice = out
    return hookio.answer("PostToolUseFailure", context=context, user_message=notice)


if __name__ == "__main__":
    hookio.run(main)
