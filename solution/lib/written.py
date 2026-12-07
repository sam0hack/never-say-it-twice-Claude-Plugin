"""Written rules: checkable lines in the project's own instruction files.

"When a written rule keeps getting broken, block the action." A line such as
  - Never edit files in `src/generated/`; they come from `npm run codegen`.
  - Don't commit directly to main.
  - Never run `npm publish` by hand.
is imported as a twice rule with origin "instruction-file". Being written down
counts as the first signal, so the first observed break confirms it and the
next attempt is blocked.

The ledger is shared by every branch (lib/ledger.py), but the instruction
files aren't: a line can be on one branch and not on another. So an import
retired because its line went away comes back to life when the line is back.

These rules exist only to enforce. They're never rendered or recalled, because
the file already says them (no duplicates). The import is idempotent, keyed by
file plus line text; when the line is edited or removed, the imported rule
retires. Who and when come from `git blame` when available.
"""

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from lib import instructions, ledger, paths
from lib.cli import _INNOCUOUS_COMMANDS

_NEG = r"(?:never|don'?t|do\s+not|must\s+not|mustn'?t|should\s+not|shouldn'?t|avoid)"
_EDIT = r"(?:edit|modify|change|touch|hand[- ]?edit|write\s+to|rewrite|update)"
_PATH_TICK = re.compile(_NEG + r"\s+(?:ever\s+)?" + _EDIT + r"\b[^.\n`]{0,40}?`([^`\s]+)`", re.I)
_PATH_BARE = re.compile(_NEG + r"\s+(?:ever\s+)?" + _EDIT + r"\s+(?:anything\s+|any\s+files?\s+|files?\s+|the\s+)?"
                        r"(?:in|under|inside)?\s*((?:[\w.-]+/)+[\w.*-]*)", re.I)
_CMD = re.compile(_NEG + r"\s+(?:ever\s+)?(?:run|use|call|execute)\s+`([^`]+)`", re.I)
_BRANCH = re.compile(_NEG + r"\s+(?:ever\s+)?(commit|push)\w*(?:\s+\w+){0,3}?\s+(?:to|on|into)\s+`?"
                     r"(main|master|develop|trunk|production|release)`?\b", re.I)
_REASON = re.compile(r"(?:\b(?:because|since|so\s+that)\b|[;—–]|--)\s*(.{3,200})", re.I)
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
LINE_GONE = "the line was edited or removed in "


def _stem_regex(command):
    # type: (str) -> Optional[str]
    words = command.split()[:3]
    if len(words) < 2:
        return None
    return r"(?<![\w./-])" + r"\s+".join(re.escape(w) for w in words) + r"(?![\w-])"


def _blame(root, rel_file, line_no):
    # type: (Path, str, int) -> Dict[str, Optional[str]]
    out = paths.git(root, "blame", "-L", "{0},{0}".format(line_no), "--porcelain", "--", rel_file) or ""
    author = re.search(r"^author (.+)$", out, re.M)
    t = re.search(r"^author-time (\d+)$", out, re.M)
    name = author.group(1).strip() if author else None
    if name == "Not Committed Yet":
        name = None
    when = None
    if t:
        import time
        when = time.strftime("%Y-%m-%d", time.gmtime(int(t.group(1))))
    return {"who": name, "written": when}


def parse_line(root, line):
    # type: (Path, str) -> Optional[Dict[str, Any]]
    """scope + breaks for a checkable line, or None."""
    m = _BRANCH.search(line)
    if m:
        branch = m.group(2).lower()
        return {"scope": {"tasks": ["commit", "push"]},
                "breaks": {"tools": ["Bash"], "command": r"\bgit\s+(commit|push)\b", "branch": branch}}
    m = _CMD.search(line)
    if m:
        rx = _stem_regex(m.group(1))
        if rx and not any(re.search(rx, c) for c in _INNOCUOUS_COMMANDS):
            first = m.group(1).split()[0]
            return {"scope": {"keywords": [first]}, "breaks": {"tools": ["Bash"], "command": rx}}
    m = _PATH_TICK.search(line) or _PATH_BARE.search(line)
    if m:
        p = m.group(1).strip().rstrip(".,;:")
        if p.startswith(("../", "/", "~")):
            return None
        if p.startswith("./"):
            p = p[2:]
        if not p:
            return None
        if any(ch in p for ch in "*?{"):
            glob = p
        elif (Path(root) / p).is_dir():
            glob = p.rstrip("/") + "/**"
        elif (Path(root) / p).is_file():
            glob = p
        else:
            return None
        return {"scope": {"paths": [glob]}, "breaks": {"tools": ["Edit", "Write", "MultiEdit", "NotebookEdit"],
                                                       "paths": [glob]}}
    return None


def _key(rel_file, text):
    # type: (str, str) -> str
    norm = " ".join(text.lower().split())
    return hashlib.sha256((rel_file + "\n" + norm).encode()).hexdigest()[:16]


def candidates(root):
    # type: (Path) -> List[Dict[str, Any]]
    out = []
    for f in instructions.instruction_files(root):
        rel = f.relative_to(root).as_posix()
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        in_code = False
        for i, raw in enumerate(lines, 1):
            if raw.lstrip().startswith("```"):
                in_code = not in_code
                continue
            if in_code or not re.search(_NEG, raw, re.I):
                continue
            shape = parse_line(root, raw)
            if not shape:
                continue
            text = _BULLET.sub("", raw).strip()
            reason = _REASON.search(text)
            out.append({"file": rel, "line": i, "text": text, "key": _key(rel, text), "shape": shape,
                        "why": reason.group(1).strip().rstrip(".") if reason else None})
    return out


def sync(root):
    # type: (Path) -> Dict[str, List[str]]
    """Import new checkable lines, retire imports whose line is gone, revive those whose line
    is back (another branch). Returns {added, retired, revived} ids."""
    root = Path(root)
    found = candidates(root)
    has_ledger = paths.ledger_path(root).is_file()
    if not found and not has_ledger:
        return {"added": [], "retired": [], "revived": []}
    states = ledger.state(root) if has_ledger else {}
    imported = {(s.get("source") or {}).get("key"): s for s in states.values()
                if s.get("origin") == "instruction-file" and (s.get("source") or {}).get("key")}
    added, retired, revived = [], [], []
    keys_now = {c["key"] for c in found}
    for c in found:
        s = imported.get(c["key"])
        if s is not None:
            if s["status"] == "retired" and (s.get("status_reason") or "").startswith(LINE_GONE):
                ledger.append(root, {"kind": "revive", "ref": s["id"], "who": "twice",
                                     "reason": "the line is back in {}".format(c["file"])}, render=False)
                revived.append(s["id"])
            continue
        blame = _blame(root, c["file"], c["line"])
        rec = {"kind": "rule", "what": c["text"][:200],
               "why": c["why"] or "written in {} (no reason given there)".format(c["file"]),
               "who": blame["who"] or c["file"], "origin": "instruction-file",
               "source": {"quote": c["text"][:600], "file": c["file"], "line": c["line"], "key": c["key"],
                          "written": blame["written"]},
               "scope": c["shape"]["scope"], "always": False, "breaks": c["shape"]["breaks"], "until": "never"}
        stored = ledger.append(root, rec, render=False)
        if stored:
            added.append(stored["id"])
    for key, s in imported.items():
        if key not in keys_now and s["status"] == "live":
            ledger.append(root, {"kind": "retire", "ref": s["id"], "who": "twice",
                                 "reason": LINE_GONE + str((s.get("source") or {}).get("file"))},
                          render=False)
            retired.append(s["id"])
    return {"added": added, "retired": retired, "revived": revived}
