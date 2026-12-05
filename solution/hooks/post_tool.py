"""PostToolUse (Bash): react to a command that just succeeded.

- Job 4: a command for the same task as an earlier failure worked, so a
  lesson is kept. A command whose lesson said it fails worked, so the lesson
  retires. See lib/failures.py.
- Job 2: a git event that can end a rule (tag, merge, pull, checkout, rm/mv…)
  re-runs the sweep at once, so `git tag v1.2.0` retires its rule in the same
  session.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import failures, hookio, paths, sweep  # noqa: E402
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
    contexts, notices = [], []

    learned = failures.on_success(root, event.get("session_id"), command)
    if learned:
        contexts.append(learned[0])
        if learned[1]:
            notices.append(learned[1])

    if paths.ledger_path(root).is_file() and is_git_event(command):
        report = sweep.run(root)
        lines = sweep.describe(report)
        if lines:
            contexts.append("twice: that command changed which rules apply:\n" + "\n".join(lines)
                            + "\nTell the user in one line.")
            notices += ["twice: ended \"{}\" ({})".format(r["what"], r["reason"]) for r in report["retired"]]

    if not contexts:
        return None
    return hookio.answer("PostToolUse", context="\n\n".join(contexts),
                         user_message="; ".join(notices) if notices else None)


if __name__ == "__main__":
    hookio.run(main)
