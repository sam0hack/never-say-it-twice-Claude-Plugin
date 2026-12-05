"""PostToolUse (Bash): react to what just happened.

Step 6: after a successful git event that can end a rule (tag, merge, pull,
checkout, rm/mv…), re-run the sweep at once, so `git tag v1.2.0` retires its
rule in the same session. Violations (Step 7) and fail->fix lessons (Step 8)
hook in here too.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import hookio, paths, sweep  # noqa: E402
from lib.breaks import command_segments  # noqa: E402

_GIT_EVENT = re.compile(
    r"^(git\s+(tag|merge|pull|checkout|switch|branch|commit|rebase|reset|mv|rm|cherry-pick|am|revert|fetch|"
    r"stash)\b|(rm|mv|unlink)\s)")


def is_git_event(command):
    # type: (str) -> bool
    return any(_GIT_EVENT.search(seg) for seg in command_segments(command or ""))


def main(event):
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command") or ""
    root = paths.find_root(event.get("cwd"))
    if not paths.ledger_path(root).is_file() or not is_git_event(command):
        return None
    report = sweep.run(root)
    lines = sweep.describe(report)
    if not lines:
        return None
    return hookio.answer(
        "PostToolUse",
        context="twice: that command changed which rules apply:\n" + "\n".join(lines)
                + "\nTell the user in one line.",
        user_message="twice: " + "; ".join("ended \"{}\" ({})".format(r["what"], r["reason"])
                                           for r in report["retired"])
        if report["retired"] else None)


if __name__ == "__main__":
    hookio.run(main)
