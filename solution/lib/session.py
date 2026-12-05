"""Session-local state in .twice/ (never committed).

- last-call.json: the session id our PreToolUse hook saw just before it let a
  `twice` command run. A fallback: top-level sessions give the Bash tool
  CLAUDE_CODE_SESSION_ID, which `last_session` prefers.
- session-<id>.json: per-session scratch (rules already shown, pending
  candidates and failures). Filled in from Step 4 on.

Everything written here goes through redact first.
"""

import json
import os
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
    """The session a `twice` call belongs to: the Bash tool's CLAUDE_CODE_SESSION_ID
    when Claude Code sets it, else what our PreToolUse hook noted just before."""
    env_sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if env_sid:
        return env_sid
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


# ---- usage, for decay: counted in sessions, not days (local to this clone) ----

def usage(root):
    # type: (Path) -> Dict[str, Any]
    u = _read_json(root, "usage.json")
    u.setdefault("sessions", 0)
    u.setdefault("last_session", None)
    u.setdefault("last_used", {})
    u.setdefault("first_seen", {})
    return u


def count_session(root, session_id, rule_ids):
    # type: (Path, Optional[str], Any) -> Dict[str, Any]
    """Called at SessionStart: one more session (if new), and start the clock for new rules."""
    u = usage(root)
    if session_id and session_id != u["last_session"]:
        u["sessions"] += 1
        u["last_session"] = session_id
    for rid in rule_ids:
        u["first_seen"].setdefault(rid, u["sessions"])
    _write_json(root, "usage.json", u)
    return u


def mark_used(root, rule_ids):
    # type: (Path, Any) -> None
    ids = list(rule_ids)
    if not ids or not paths.state_dir(root).is_dir():
        return
    u = usage(root)
    for rid in ids:
        u["last_used"][rid] = u["sessions"]
    _write_json(root, "usage.json", u)


def idle_sessions(u, rule_id):
    # type: (Dict[str, Any], str) -> int
    since = u["last_used"].get(rule_id, u["first_seen"].get(rule_id, u["sessions"]))
    return max(0, u["sessions"] - since)
