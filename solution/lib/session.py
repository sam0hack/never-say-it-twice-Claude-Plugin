"""Session-local state in .twice/ (never committed).

- last-call.json: the session id our PreToolUse hook saw just before it let a
  `twice` command run. The Bash tool has no session variable, so this is how
  `twice add` knows which session a record came from.
- session-<id>.json: per-session scratch (rules already shown, pending
  candidates and failures). Filled in from Step 4 on.

Everything written here goes through redact first.
"""

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional

from lib import firstrun, paths, redact

LAST_CALL_MAX_AGE_S = 120
_SAFE_ID = re.compile(r"[^A-Za-z0-9_.-]")


def _write_json(root, name, data):
    # type: (Path, str, Dict[str, Any]) -> None
    d = firstrun.ensure_state_dir(root)
    clean, _, _ = redact.scrub(data, root)
    tmp = d / (name + ".tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False), encoding="utf-8")
    tmp.replace(d / name)


def _read_json(root, name):
    # type: (Path, str) -> Dict[str, Any]
    try:
        data = json.loads((paths.state_dir(root) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def record_call(root, session_id):
    # type: (Path, Optional[str]) -> None
    if session_id:
        _write_json(root, "last-call.json", {"session_id": str(session_id), "at": time.time()})


def last_session(root):
    # type: (Path) -> Optional[str]
    data = _read_json(root, "last-call.json")
    at = data.get("at")
    if isinstance(at, (int, float)) and time.time() - at <= LAST_CALL_MAX_AGE_S:
        sid = data.get("session_id")
        return str(sid) if sid else None
    return None


def _session_file(session_id):
    # type: (str) -> str
    return "session-{}.json".format(_SAFE_ID.sub("_", session_id)[:80])


def load(root, session_id):
    # type: (Path, Optional[str]) -> Dict[str, Any]
    if not session_id:
        return {}
    return _read_json(root, _session_file(session_id))


def save(root, session_id, data):
    # type: (Path, Optional[str], Dict[str, Any]) -> None
    if session_id:
        _write_json(root, _session_file(session_id), data)


def resolve_pending(root, session_id):
    # type: (Path, Optional[str]) -> Optional[Dict[str, Any]]
    """Claude acted on the spotted sentence (add / confirm / skip / learn): stop asking."""
    if not session_id:
        return None
    data = load(root, session_id)
    pending = data.pop("pending", None)
    if pending is not None:
        save(root, session_id, data)
    return pending


def pending(root, session_id):
    # type: (Path, Optional[str]) -> Optional[Dict[str, Any]]
    p = load(root, session_id).get("pending")
    return p if isinstance(p, dict) else None
