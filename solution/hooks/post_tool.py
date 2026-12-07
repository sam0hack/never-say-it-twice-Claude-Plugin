"""PostToolUse (Bash, file tools): react to a call that just succeeded.

- Job 6: a call that PreToolUse saw break a rule not yet confirmed has really
  run: record the break, which confirms the rule, and tell Claude and the user.

- Job 4: a command for the same task as an earlier failure worked, so a
  lesson is kept. A command whose lesson said it fails worked, so the lesson
  retires. A "success" whose exit code a pipe hid, or whose printed code says
  otherwise, is handled as the failure it was. See lib/failures.py.
- Job 2: a git event that can end a rule (tag, merge, pull, checkout, rm/mv…)
  re-runs the sweep at once, so `git tag v1.2.0` retires its rule in the same
  session.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import enforce, failures, hookio, ledger, paths, render, sweep, written  # noqa: E402
from lib.breaks import FILE_TOOLS, command_segments  # noqa: E402
from lib.scope import rel_path  # noqa: E402

_INSTRUCTION_FILE = re.compile(r"(^|/)(CLAUDE\.md|CLAUDE\.local\.md|AGENTS\.md)$|^\.claude/rules/(?!twice/).+\.md$")

_GIT_EVENT = re.compile(
    r"^(git\s+(tag|merge|pull|checkout|switch|branch|commit|rebase|reset|mv|rm|cherry-pick|am|revert|fetch|"
    r"stash)\b|(rm|mv|unlink)\s)")


def is_git_event(command):
    # type: (str) -> bool
    return any(_GIT_EVENT.search(seg) for seg in command_segments(command or ""))


def on_instruction_edit(root, event):
    """Claude edited CLAUDE.md (or a rules file): keep written rules and rendered files in step now,
    so a line rewritten in place never coexists with a duplicate in .claude/rules/twice/."""
    fp = (event.get("tool_input") or {}).get("file_path") or ""
    if not _INSTRUCTION_FILE.search(rel_path(root, fp)):
        return None
    written.sync(root)
    render.render(root)
    return None


def main(event):
    tool = event.get("tool_name")
    root = paths.find_root(event.get("cwd"))
    ledger.prepare(root)  # queued lines from a sandboxed `twice`; the clone's copy (other branches, worktrees)
    if tool in FILE_TOOLS:
        on_instruction_edit(root, event)
        broke = enforce.settle(root, event, ran=True)
        return hookio.answer("PostToolUse", context=broke["warn"], user_message=broke["notice"]) if broke else None
    if tool != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command") or ""
    contexts, notices = [], []

    # A pipe or a printed exit code can hide a failure from Claude Code: read the output again.
    state, error = failures.outcome(command, event.get("tool_response"))
    broke = enforce.settle(root, event, ran=(state != "failed"))  # a failed `git commit` committed nothing
    if broke:
        contexts.append(broke["warn"])
        notices.append(broke["notice"])
    if state == "failed":
        learned = failures.on_failure(root, event.get("session_id"), command, error)
    else:
        learned = failures.on_success(root, event.get("session_id"), command, proven=(state == "ok"))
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
