"""Job 6: stop a rule being broken again.

For a Bash / Edit / Write / MultiEdit / NotebookEdit call, every live rule
whose `breaks` pattern matches is either:
- confirmed (enforce "block"): the call is denied, with full provenance;
- not yet confirmed (enforce "inject"): the call goes through. PreToolUse
  only notes it (`check`); once the call has run, PostToolUse records the break
  as a strike (the second signal) and promotes the rule, so the next attempt is
  blocked, and Claude is told to tell the user (`settle`). A call that is then
  refused (a permission prompt, a sandbox) or fails broke nothing, so it leaves
  no strike.
Dead-ends are only ever denied once confirmed: re-running a command that
failed isn't "breaking a rule" (failures are counted in Step 8).

A user-granted exception (`twice allow-once`, which always asks the user)
lets one call that breaks the rule through, in that session. It is used up
once that call has run (`settle`); a call that is refused or fails leaves it.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from lib import breaks, expiry, ledger, paths, session
from lib.cli import describe_breaks, describe_scope
from lib.scope import rel_path

FILE_TOOLS = breaks.FILE_TOOLS


def call_from_event(root, event, need_branch):
    # type: (Path, Dict[str, Any], bool) -> Dict[str, Any]
    tool = event.get("tool_name") or ""
    ti = event.get("tool_input") or {}
    files = [ti.get(k) for k in ("file_path", "notebook_path") if isinstance(ti.get(k), str)]
    command = ti.get("command") if tool == "Bash" else None
    return {"tool": tool, "command": command,
            "paths": [rel_path(root, f) for f in files],
            "branch": expiry.current_branch(root) if need_branch else None,
            "local_branches": _local_branches(root) if need_branch and "checkout" in (command or "") else None}


def _local_branches(root):
    # type: (Path) -> List[str]
    """So `git checkout main` reads as a switch to a branch, not a file restore."""
    out = paths.git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/")
    return out.split("\n") if out else []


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


PENDING_MAX_AGE_S = 3600


def call_key(event):
    # type: (Dict[str, Any]) -> str
    """The same key for a call's PreToolUse and its PostToolUse."""
    if event.get("tool_use_id"):
        return "id:" + str(event["tool_use_id"])[:80]
    raw = json.dumps([event.get("tool_name"), event.get("tool_input")], sort_keys=True, default=str)
    return "in:" + hashlib.sha256(raw.encode()).hexdigest()[:24]


def check(root, event):
    # type: (Path, Dict[str, Any]) -> Optional[Dict[str, Any]]
    """PreToolUse. {"deny": reason} for a confirmed rule, else None.

    A rule that isn't confirmed yet doesn't block: the break is noted for `settle`, which
    records it once the call has really run."""
    states = ledger.state(root)
    candidates = [r for r in ledger.live(states) if ledger.can_block(r)]
    if not candidates:
        return None
    need_branch = any((r.get("breaks") or {}).get("branch") for r in candidates)
    call = call_from_event(root, event, need_branch)
    sid = event.get("session_id")
    exceptions = set((session.load(root, sid).get("exceptions") or {}).keys())
    denies, noted, allowed = [], [], []
    for r in candidates:
        how = breaks.broken_by(r, call)
        if not how:
            continue
        if r["id"] in exceptions:
            allowed.append(r["id"])
            continue
        if r["enforce"] == "block":
            digest = hashlib.sha256((call.get("command") or " ".join(call["paths"])).encode()).hexdigest()[:16]
            ledger.append(root, {"kind": "deny", "ref": r["id"], "tool": call["tool"], "input_hash": digest})
            denies.append(deny_reason(r, how))
        elif r.get("kind") == "rule":
            noted.append([r["id"], how])
        session.mark_used(root, [r["id"]])
    if denies:
        return {"deny": "\n\n".join(denies)}
    if (noted or allowed) and sid:
        data = session.load(root, sid)
        now = time.time()
        pend = {k: v for k, v in (data.get("breaks") or {}).items()
                if isinstance(v, dict) and now - (v.get("at") or 0) <= PENDING_MAX_AGE_S}
        pend[call_key(event)] = {"at": now, "rules": noted, "allowed": allowed}
        data["breaks"] = pend
        session.save(root, sid, data)
    return None


def settle(root, event, ran):
    # type: (Path, Dict[str, Any], bool) -> Optional[Dict[str, str]]
    """PostToolUse (ran=True) / PostToolUseFailure (ran=False) for a call `check` noted.

    {"warn": context, "notice": user line} once a break is recorded, else None."""
    sid = event.get("session_id")
    data = session.load(root, sid)
    pend = data.get("breaks") or {}
    entry = pend.pop(call_key(event), None)
    if not isinstance(entry, dict):
        return None
    data["breaks"] = pend
    exceptions = data.get("exceptions") or {}
    used = [rid for rid in entry.get("allowed") or [] if rid in exceptions] if ran else []
    for rid in used:
        exceptions.pop(rid)
    session.save(root, sid, data)
    if not ran:
        return None
    states = ledger.state(root)
    warns, notices = [], []
    for rid in used:
        what = (states.get(rid) or {}).get("what")
        warns.append("twice: that call used the user's one-time exception to {} \"{}\". The rule blocks "
                     "again from now on.".format(rid, what))
        notices.append("used the one-time exception to \"{}\" ({}); it blocks again".format(_quote(what, 60), rid))
    for rid, how in entry.get("rules") or []:
        r = states.get(rid)
        if not r or r.get("status") != "live":
            continue
        s, promoted = ledger.add_strike(root, rid, "violation", who="agent", detail=how)
        later = ("it is now confirmed: the next attempt will be blocked"
                 if promoted or (s or {}).get("enforce") == "block"
                 else "it reminds only (no confirmed block yet)")
        warns.append("twice: that call broke {} \"{}\" (why: {}; agreed {} by {}): {}. It wasn't blocked because "
                     "the rule wasn't confirmed yet; {}. Tell the user what you did and offer to undo it."
                     .format(rid, r.get("what"), r.get("why"), (r.get("when") or "")[:10], r.get("who"), how, later))
        notices.append("Claude broke \"{}\" ({}); {}".format(_quote(r.get("what"), 60), rid, later))
    if not warns:
        return None
    return {"warn": "\n".join(warns), "notice": "twice: " + "; ".join(notices)}
