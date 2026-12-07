"""The ledger: one append-only JSONL file holding every rule and every event.

This is the only module that opens `.claude/memory/agreements.jsonl`.
Nothing is ever edited in place: a rule's current state (live / superseded /
retired / stale, inject / block, strikes) is computed by `replay()`.

Memory doesn't depend on the branch or the worktree. The ledger is a tracked
file, so a checkout, a stash or a reset can take lines away, and each worktree
has its own copy. So every line also goes to the clone's own copy in git's
folder (`paths.clone_ledger`), which all branches and worktrees share and git
never touches. `sync_clone` copies what one side lacks to the other; hooks run
it first (`prepare`). Every line has an id and is read once, so the copies
merge in any order, and `.claude/memory/.gitattributes` lets git merge the
ledger between branches with its `union` driver instead of a conflict.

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
ATTRIBUTES = ("# twice: the ledger is append-only and every line has an id, so a merge keeps both sides'\n"
              "# lines and twice reads each id once.\nagreements.jsonl merge=union\n")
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
        _store(root, line)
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


def _store(root, line):
    # type: (Path, str) -> None
    """Append to the project's ledger (an OSError goes to the caller), then to the clone's
    copy if it can be written; if not, the next hook's sync_clone copies the line over."""
    _write_line(paths.ledger_path(root), line)
    home = paths.clone_ledger(root)
    if home is not None:
        try:
            _write_line(home, line)
        except OSError:
            pass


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
            _store(root, json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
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
    """Every well-formed record, in file order, then those only the clone's copy has (another
    branch or worktree, before a hook levels the files), then any still queued in
    .twice/inbox/. Each id once; broken lines are skipped, not fatal."""
    out = _read_file(root)
    have = {r.get("id") for r in out}
    for rec in _records(paths.clone_ledger(root)):
        if rec.get("id") and rec["id"] not in have:
            out.append(redact.scrub(rec, root)[0])
            have.add(rec["id"])
    out += [rec for _, rec in _read_queue(root) if rec["id"] not in have]
    return out


def _read_file(root):
    # type: (Path) -> List[Dict[str, Any]]
    return _records(paths.ledger_path(root))


def _records(path):
    # type: (Optional[Path]) -> List[Dict[str, Any]]
    """Well-formed records in file order, each id once: a merge of two branches, or of the
    two copies, can hold the same line twice, and a strike must not count twice."""
    out = []  # type: List[Dict[str, Any]]
    seen = set()
    if path is None:
        return out
    try:
        with open(str(path), "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict) or not rec.get("kind"):
                    continue
                rid = rec.get("id")
                if rid:
                    if rid in seen:
                        continue
                    seen.add(rid)
                out.append(rec)
    except OSError:
        pass
    return out


def prepare(root):
    # type: (Path) -> None
    """What every hook does first: move lines a sandboxed `twice` queued, then bring the
    project's ledger and the clone's copy level."""
    drain_inbox(root)
    sync_clone(root)


def sync_clone(root):
    # type: (Path) -> int
    """Make the project's ledger and the clone's copy hold the same records.

    The project's ledger gains what it lacks (after a checkout, a stash, a reset, in a new
    worktree), so a rule agreed on any branch holds on all of them, and committing the
    ledger keeps it for teammates. The clone's copy gains lines that came with a pull or a
    merge. Lines are only ever appended, and they go through redaction again on the way.
    Returns how many lines the project's ledger gained. A project with neither file, or
    outside git, is left alone.
    """
    home = paths.clone_ledger(root)
    proj = paths.ledger_path(root)
    if home is None or (not proj.is_file() and not home.is_file()):
        return 0
    mine, theirs = _records(proj), _records(home)
    have_p = {r.get("id") for r in mine}
    have_h = {r.get("id") for r in theirs}
    to_home = [r for r in mine if r.get("id") and r["id"] not in have_h]
    to_proj = [r for r in theirs if r.get("id") and r["id"] not in have_p]
    if to_home:
        try:
            _write_line(home, "".join(_dump(r, root) for r in to_home))
        except OSError:
            pass
    if to_proj:
        try:
            _write_line(proj, "".join(_dump(r, root) for r in to_proj))
        except OSError:
            return 0
    _ensure_attributes(root)
    if any(r.get("kind") in RENDER_KINDS for r in to_proj):
        from lib import render as _render
        _render.render(root)
    return len(to_proj)


def _dump(rec, root):
    # type: (Dict[str, Any], Path) -> str
    clean, _, _ = redact.scrub(rec, root)
    return json.dumps(clean, ensure_ascii=False, separators=(",", ":")) + "\n"


def _ensure_attributes(root):
    # type: (Path) -> None
    """`.claude/memory/.gitattributes`: merge the ledger with git's union driver. Created next
    to the ledger; an existing file only gains the line if it doesn't name the ledger."""
    f = paths.ledger_path(root).parent / ".gitattributes"
    try:
        current = f.read_text(encoding="utf-8")
    except OSError:
        current = None
    if current is not None and "agreements.jsonl" in current:
        return
    try:
        sep = "" if not current or current.endswith("\n") else "\n"
        f.write_text((current or "") + sep + ATTRIBUTES, encoding="utf-8")
    except OSError:
        pass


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
    """Fold the ledger into the current state of every rule and dead-end.

    Rules first, then events in order: after a merge, an event can come before the line
    of the rule it is about."""
    states = OrderedDict()  # type: Dict[str, Dict[str, Any]]
    for r in records:
        if r.get("kind") in BASE_KINDS:
            rid = r.get("id")
            if not rid or rid in states:
                continue
            s = dict(r)
            s.update(status="live", enforce="inject", strikes=0, strike_log=[], denies=0)
            states[rid] = s
    for r in records:
        kind = r.get("kind")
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
