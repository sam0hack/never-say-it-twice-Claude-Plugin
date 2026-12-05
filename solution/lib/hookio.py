"""Hook plumbing: read the event, answer in the current hook API, never crash.

Every hook script is `hookio.run(main)`. `main(event)` returns a dict built with
`answer(...)`, or None for "nothing to say". Any exception is swallowed: the
hook exits 0 with no output and a note goes to `.twice/debug.log`. A hook
error on someone's screen is worse than a missed reminder.

API facts (checked 2026-12-05, Claude Code v2.1.332):
- `additionalContext` inside `hookSpecificOutput` reaches Claude.
- `systemMessage` is shown to the user only.
- PreToolUse decides with `permissionDecision` ("allow" | "deny" | "ask").
"""

import json
import os
import sys
import time
import traceback
from typing import Any, Callable, Dict, Optional

from lib import firstrun, paths

DISABLE_ENV = "TWICE_DISABLE"


def read_event():
    # type: () -> Dict[str, Any]
    try:
        raw = sys.stdin.read()
    except (OSError, ValueError):
        return {}
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def answer(event_name, context=None, user_message=None, **specific):
    # type: (str, Optional[str], Optional[str], Any) -> Dict[str, Any]
    """Build a hook answer.

    context       -> hookSpecificOutput.additionalContext (Claude sees it)
    user_message  -> systemMessage (only the user sees it)
    specific      -> other hookSpecificOutput fields, e.g. permissionDecision
    """
    out = {}  # type: Dict[str, Any]
    hso = {"hookEventName": event_name}  # type: Dict[str, Any]
    if context:
        hso["additionalContext"] = context
    for k, v in specific.items():
        if v is not None:
            hso[k] = v
    if len(hso) > 1:
        out["hookSpecificOutput"] = hso
    if user_message:
        out["systemMessage"] = user_message
    return out


def _log_error(event):
    # type: (Dict[str, Any]) -> None
    """Write where the error happened, never the exception message or the
    event payload: either could carry a secret from the user's session."""
    try:
        root = paths.find_root(event.get("cwd"))
        d = firstrun.ensure_state_dir(root)
        etype, _, tb = sys.exc_info()
        frames = traceback.extract_tb(tb)
        where = " <- ".join(
            "{}:{}".format(os.path.basename(f.filename), f.lineno) for f in reversed(frames)
        )
        line = "{} {} {} at {}\n".format(
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            event.get("hook_event_name", "?"),
            etype.__name__ if etype else "?",
            where,
        )
        with open(str(d / "debug.log"), "a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:  # noqa: BLE001 — logging must never raise either
        pass


def run(main):
    # type: (Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]) -> None
    if os.environ.get(DISABLE_ENV) == "1":
        sys.exit(0)
    event = {}  # type: Dict[str, Any]
    try:
        event = read_event()
        result = main(event)
        if result:
            sys.stdout.write(json.dumps(result, ensure_ascii=False))
            sys.stdout.flush()
    except Exception:  # noqa: BLE001 — a hook must never crash the session
        _log_error(event)
    sys.exit(0)
