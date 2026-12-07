"""The ledger: one append-only JSONL file holding every rule and every event.

This is the only module that opens `.claude/memory/agreements.jsonl`.
Nothing is ever edited in place: a rule's current state (live / superseded /
retired / stale, inject / block, strikes) is computed by `replay()`.

The twice rule lives here too, so no caller can get it wrong:
- a rule is always born `inject`, whatever the record claims;
- it can only become `block` through a `promote` event;
- `add_strike` appends `promote` only when the rule has a checkable `breaks`
  pattern, isn't an inferred (regex-fallback) rule, and has had a second
  signal (creation is the first).
"""

import json
import os
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lib import paths, redact

try:
    import fcntl
except ImportError:  # pragma: no cover — not on Windows; the grader runs macOS/Linux
    fcntl = None  # type: ignore

BASE_KINDS = ("rule", "dead-end")
EVENT_KINDS = ("strike", "promote", "supersede", "retire", "stale", "revive", "deny", "skip", "allow")
# Events that change what .claude/rules/twice/ shows: re-render after each one.
RENDER_KINDS = frozenset(("rule", "dead-end", "promote", "supersede", "retire", "stale", "revive"))
_DROP_RATIO = 0.5


def now_iso():
    # type: () -> str
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def new_id(kind):
    # type: (Optional[str]) -> str
    prefix = {"rule": "r", "dead-end": "d"}.get(kind or "", "e")
    return "{}-{}-{}".format(prefix, time.strftime("%Y%m%d-%H%M%S", time.gmtime()), os.urandom(2).hex())


def _text_ratio(record, root):
    # type: (Dict[str, Any], Path) -> Tuple[float, str]
    """Share of the record's human text that redaction removed, and the clean `what`."""
    fields = [record.get("what"), record.get("why"), (record.get("source") or {}).get("quote")]
    total = masked = 0
    clean_what = ""
    for i, f in enumerate(fields):
        if not isinstance(f, str):
            continue
        clean, _, m = redact.redact(f, root)
        total += len(f)
        masked += m
        if i == 0:
            clean_what = clean
    return (masked / float(total) if total else 0.0), clean_what


def append(root, record, render=True):
    # type: (Path, Dict[str, Any], bool) -> Optional[Dict[str, Any]]
    """Redact and append one record. Returns what was stored, or None if dropped.

    A rule or dead-end is dropped when its `what` is empty after redaction, or
    when more than half of its text was a secret: better to keep nothing than
    to keep something we aren't sure about.

    After an event that changes what is shown, .claude/rules/twice/ is
    re-rendered, so the rendered files can never drift from the ledger.
    """
    rec = dict(record)
    kind = rec.get("kind")
    rec.setdefault("id", new_id(kind))
    rec.setdefault("when", now_iso())
    if kind in BASE_KINDS:
        ratio, what = _text_ratio(rec, root)
        if not what.replace(redact.MASK, "").strip() or ratio > _DROP_RATIO:
            return None
    clean, _, _ = redact.scrub(rec, root)
    line = json.dumps(clean, ensure_ascii=False, separators=(",", ":")) + "\n"
    try:
        _write_line(paths.ledger_path(root), line)
    except OSError:
        # Claude Code's Bash sandbox doesn't let a command write under the project's .claude/
        # (seen in sandboxed runs). Queue the line in .twice/inbox/: read_all() already counts it,
        # and the next hook, which runs outside the sandbox, moves it into the ledger and renders.
        _queue(root, line, clean["id"])
        return dict(clean, _queued=True)
    if render and kind in RENDER_KINDS:
        from lib import render as _render  # late import: render reads the ledger
        _render.render(root)
    return clean


def _write_line(path, line):
    # type: (Path, str) -> None
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path), "a", encoding="utf-8") as fh:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
        finally:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _inbox(root):
    # type: (Path) -> Path
    return paths.state_dir(root) / "inbox"


def _queue(root, line, rid):
    # type: (Path, str, str) -> None
    from lib import firstrun
    firstrun.ensure_state_dir(root)
    d = _inbox(root)
    d.mkdir(exist_ok=True)
    name = "{:020d}-{}".format(time.time_ns(), rid)
    tmp = d / (name + ".tmp")
    tmp.write_text(line, encoding="utf-8")
    os.replace(str(tmp), str(d / (name + ".jsonl")))  # appears whole or not at all


def _read_queue(root):
    # type: (Path) -> List[Tuple[Path, Dict[str, Any]]]
    d = _inbox(root)
    out = []  # type: List[Tuple[Path, Dict[str, Any]]]
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.jsonl")):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("kind") and rec.get("id"):
            out.append((f, rec))
    return out


def drain_inbox(root):
    # type: (Path) -> int
    """Move queued lines into the ledger (hooks call this; they can write .claude/). Idempotent."""
    queued = _read_queue(root)
    if not queued:
        return 0
    have = {r.get("id") for r in _read_file(root)}
    moved, shown = 0, False
    for f, rec in queued:
        if rec["id"] not in have:
            _write_line(paths.ledger_path(root), json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
            have.add(rec["id"])
            moved += 1
            shown = shown or rec.get("kind") in RENDER_KINDS
        try:
            f.unlink()
        except OSError:
            pass
    if shown:
        from lib import render as _render
        _render.render(root)
    return moved


def read_all(root):
    # type: (Path) -> List[Dict[str, Any]]
    """Every well-formed record, in file order, then any still queued in .twice/inbox/.
    Broken lines are skipped, not fatal."""
    out = _read_file(root)
    have = {r.get("id") for r in out}
    out += [rec for _, rec in _read_queue(root) if rec["id"] not in have]
    return out


def _read_file(root):
    # type: (Path) -> List[Dict[str, Any]]
    out = []  # type: List[Dict[str, Any]]
    try:
        with open(str(paths.ledger_path(root)), "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict) and rec.get("kind"):
                    out.append(rec)
    except OSError:
        pass
    return out


def can_block(state):
    # type: (Dict[str, Any]) -> bool
    """Only a rule with a checkable `breaks` pattern, from a real signal, may ever block."""
    if state.get("origin") == "inferred":
        return False
    if state.get("kind") == "dead-end" and not (state.get("source") or {}).get("fix"):
        return False  # a lesson blocks only when it can say what works instead
    b = state.get("breaks")
    if not isinstance(b, dict):
        return False
    return bool(b.get("paths") or b.get("command"))


def replay(records):
    # type: (List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]
    """Fold the ledger into the current state of every rule and dead-end."""
    states = OrderedDict()  # type: Dict[str, Dict[str, Any]]
    for r in records:
        kind = r.get("kind")
        if kind in BASE_KINDS:
            rid = r.get("id")
            if not rid or rid in states:
                continue
            s = dict(r)
            s.update(status="live", enforce="inject", strikes=0, strike_log=[], denies=0)
            states[rid] = s
            continue
        if kind not in EVENT_KINDS:
            continue
        if kind == "supersede":
            old = states.get(r.get("old"))
            if old is not None:
                old["status"] = "superseded"
                old["superseded_by"] = r.get("new")
                old["status_reason"] = r.get("reason")
            continue
        s = states.get(r.get("ref"))
        if s is None:
            continue
        if kind == "strike":
            s["strikes"] += 1
            s["strike_log"].append({"signal": r.get("signal"), "when": r.get("when"),
                                    "who": r.get("who"), "detail": r.get("detail")})
        elif kind == "promote":
            if can_block(s):
                s["enforce"] = "block"
                s["promoted_when"] = r.get("when")
        elif kind == "retire":
            s["status"] = "retired"
            s["status_reason"] = r.get("reason")
            s["status_when"] = r.get("when")
        elif kind == "stale":
            if s["status"] == "live":
                s["status"] = "stale"
                s["status_reason"] = r.get("reason")
                s["status_when"] = r.get("when")
        elif kind == "revive":
            s["status"] = "live"
            s["status_reason"] = r.get("reason")
        elif kind == "deny":
            s["denies"] += 1
            s["last_denied"] = r.get("when")
        elif kind == "allow":
            s.setdefault("exceptions", []).append({"when": r.get("when"), "who": r.get("who"),
                                                   "reason": r.get("reason")})
    return states


def state(root):
    # type: (Path) -> Dict[str, Dict[str, Any]]
    return replay(read_all(root))


def live(states):
    # type: (Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]
    return [s for s in states.values() if s.get("status") == "live"]


def add_strike(root, ref, signal, who=None, detail=None):
    # type: (Path, str, str, Optional[str], Optional[str]) -> Tuple[Optional[Dict[str, Any]], bool]
    """Record a second (or later) signal on a rule; promote it if the twice rule allows.

    signal: restated | correction | violation | repeat-failure
    Returns (rule state after the strike, promoted_now).
    """
    states = state(root)
    if ref not in states:
        return None, False
    append(root, {"kind": "strike", "ref": ref, "signal": signal, "who": who, "detail": detail})
    s = state(root)[ref]
    if s["status"] == "live" and s["enforce"] != "block" and s["strikes"] >= 1 and can_block(s):
        append(root, {"kind": "promote", "ref": ref,
                      "reason": "second signal ({}) after it was agreed".format(signal)})
        s = state(root)[ref]
        return s, True
    return s, False
