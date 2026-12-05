"""PreToolUse: let our own `twice` command run without a permission prompt.

Step 3: auto-allow only. Blocking confirmed rules arrives in Step 7.
Before allowing, it notes this session's id in .twice/last-call.json, because
the Bash tool gives commands no session variable and `twice add` needs it
for `source.session`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import hookio, paths, session  # noqa: E402
from lib.owncmd import is_own_command  # noqa: E402


def main(event):
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command") or ""
    if not is_own_command(command):
        return None
    root = paths.find_root(event.get("cwd"))
    session.record_call(root, event.get("session_id"))
    return hookio.answer(
        "PreToolUse",
        permissionDecision="allow",
        permissionDecisionReason="twice: its own command; it only reads and writes this project's memory",
    )


if __name__ == "__main__":
    hookio.run(main)
