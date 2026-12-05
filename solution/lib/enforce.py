"""Job 6: stop a rule being broken again.

For a Bash / Edit / Write / MultiEdit / NotebookEdit call, every live rule
whose `breaks` pattern matches is either:
- confirmed (enforce "block"): the call is denied, with full provenance;
- not yet confirmed (enforce "inject"): the call goes through, the break is
  recorded as a strike (the second signal), and the rule is promoted, so the
  next attempt is blocked. Claude is told to tell the user.
Dead-ends are only ever denied once confirmed: re-running a command that
failed isn't "breaking a rule" (failures are counted in Step 8).

A user-granted exception (`twice allow-once`, which needs the user's
approval) lifts one rule for the rest of the session.
"""

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from lib import breaks, expiry, ledger, session
from lib.cli import describe_breaks, describe_scope
from lib.scope import rel_path

FILE_TOOLS = breaks.FILE_TOOLS


def call_from_event(root, event, need_branch):
    # type: (Path, Dict[str, Any], bool) -> Dict[str, Any]
    tool = event.get("tool_name") or ""
    ti = event.get("tool_input") or {}
    files = [ti.get(k) for k in ("file_path", "notebook_path") if isinstance(ti.get(k), str)]
    return {"tool": tool, "command": ti.get("command") if tool == "Bash" else None,
            "paths": [rel_path(root, f) for f in files],
            "branch": expiry.current_branch(root) if need_branch else None}


def _quote(text, n=120):
    # type: (Optional[str], int) -> str
    t = " ".join((text or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def deny_reason(r, how):
    # type: (Dict[str, Any], str) -> str
    src = r.get("source") or {}
    said = ' ("{}")'.format(_quote(src.get("quote"))) if src.get("quote") else ""
    where = " in {}:{}".format(src["file"], src.get("line")) if src.get("file") else ""
    breaks_before = [s for s in r.get("strike_log") or [] if s.get("signal") == "violation"]
    if r.get("kind") == "dead-end":
        origin = "Learned: {}, when `{}` failed in this project".format(
            (r.get("when") or "")[:10], src.get("command") or r.get("stem"))
    else:
        origin = "Agreed: {} by {}{}{}".format((r.get("when") or "")[:10], r.get("who"), where, said)
    lines = [
        "twice: blocked by {} ({})".format(r["id"], how),
        "Rule:   {}".format(r.get("what")),
        "Why:    {}".format(r.get("why")),
        origin,
    ]
    if breaks_before:
        lines.append("Broken: {} time(s) before (last {})".format(
            len(breaks_before), (breaks_before[-1].get("when") or "")[:10]))
    lines.append("Until:  {} · Scope: {}".format(r.get("until") or "never", describe_scope(r)))
    if r.get("kind") == "dead-end" and (r.get("source") or {}).get("fix"):
        lines.append("Instead: {}".format(r["source"]["fix"]))
    lines.append("Do it another way that keeps the rule. Only the user can make an exception: "
                 "`twice allow-once {} \"<their reason>\"` (it asks them).".format(r["id"]))
    return "\n".join(lines)


def check(root, event):
    # type: (Path, Dict[str, Any]) -> Optional[Dict[str, Any]]
    """{"deny": reason} | {"warn": context, "notice": user line} | None"""
    states = ledger.state(root)
    candidates = [r for r in ledger.live(states) if ledger.can_block(r)]
    if not candidates:
        return None
    need_branch = any((r.get("breaks") or {}).get("branch") for r in candidates)
    call = call_from_event(root, event, need_branch)
    sid = event.get("session_id")
    exceptions = set((session.load(root, sid).get("exceptions") or {}).keys())
    denies, warns, notices = [], [], []
    for r in candidates:
        if r["id"] in exceptions:
            continue
        how = breaks.broken_by(r, call)
        if not how:
            continue
        if r["enforce"] == "block":
            digest = hashlib.sha256((call.get("command") or " ".join(call["paths"])).encode()).hexdigest()[:16]
            ledger.append(root, {"kind": "deny", "ref": r["id"], "tool": call["tool"], "input_hash": digest})
            denies.append(deny_reason(r, how))
        elif r.get("kind") == "rule":
            s, promoted = ledger.add_strike(root, r["id"], "violation", who="agent", detail=how)
            later = ("it is now confirmed: the next attempt will be blocked" if promoted
                     else "it reminds only (no confirmed block yet)")
            warns.append("twice: this call breaks {} \"{}\" (why: {}; agreed {} by {}). It went through because "
                         "the rule wasn't confirmed yet; {}. Tell the user what you did and offer to undo it."
                         .format(r["id"], r.get("what"), r.get("why"), (r.get("when") or "")[:10],
                                 r.get("who"), later))
            notices.append("Claude broke \"{}\" ({}); {}".format(_quote(r.get("what"), 60), r["id"], later))
        session.mark_used(root, [r["id"]])
    if denies:
        return {"deny": "\n\n".join(denies)}
    if warns:
        return {"warn": "\n".join(warns), "notice": "twice: " + "; ".join(notices)}
    return None
