"""The sweep: end rules whose condition is met, and mark rules whose referents vanished.

The ledger is shared by every branch (lib/ledger.py), so a rule about a folder
that only exists on another branch goes stale here; when what it points at is
back (that branch, or the file restored), the sweep revives it.

Run at SessionStart and right after git events (PostToolUse). Every change is
an appended event (`retire` or `stale`), so the ledger keeps the history;
rendering happens once at the end. Idempotent: an unchanged repo adds nothing.
"""

from pathlib import Path
from typing import Any, Dict, List

from lib import expiry, ledger, referents, render

MOVED = "it points at something that moved: "


def run(root):
    # type: (Path) -> Dict[str, List[Dict[str, Any]]]
    report = {"retired": [], "stale": [], "revived": []}  # type: Dict[str, List[Dict[str, Any]]]
    if not (Path(root) / ".claude" / "memory" / "agreements.jsonl").is_file():
        return report
    states = ledger.state(root)
    for r in states.values():
        refs = r.get("referents") or []
        if (r.get("status") == "stale" and (r.get("status_reason") or "").startswith(MOVED) and refs
                and not any(referents.check(root, ref) for ref in refs)):
            ledger.append(root, {"kind": "revive", "ref": r["id"], "who": "twice",
                                 "reason": "what it points at is back"}, render=False)
            report["revived"].append({"id": r["id"], "what": r.get("what"), "reason": "what it points at is back"})
    if report["revived"]:
        states = ledger.state(root)
    for r in ledger.live(states):
        verdict = expiry.check(root, r)
        if verdict is None:
            for ref in r.get("referents") or []:
                why = referents.check(root, ref)
                if why:
                    verdict = ("stale", MOVED + why)
                    break
        if verdict is None:
            continue
        kind, reason = verdict
        ledger.append(root, {"kind": kind, "ref": r["id"], "reason": reason, "who": "twice"}, render=False)
        report["retired" if kind == "retire" else "stale"].append(
            {"id": r["id"], "what": r.get("what"), "reason": reason})
    if report["retired"] or report["stale"] or report["revived"]:
        render.render(root)
    return report


def describe(report):
    # type: (Dict[str, List[Dict[str, Any]]]) -> List[str]
    lines = []
    for r in report["retired"]:
        lines.append("- ended {}: \"{}\" ({})".format(r["id"], r["what"], r["reason"]))
    for r in report["stale"]:
        lines.append("- stale {}: \"{}\" ({}); it no longer applies until the user revives it "
                     "(`twice review`)".format(r["id"], r["what"], r["reason"]))
    for r in report.get("revived") or []:
        lines.append("- applies again {}: \"{}\" ({})".format(r["id"], r["what"], r["reason"]))
    return lines
