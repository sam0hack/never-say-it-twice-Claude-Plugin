"""Render the live ledger into .claude/rules/twice/ — files Claude Code loads natively.

- always.md      always-on rules, and lessons under "How this project really
                 works". No `paths:` frontmatter, so it loads every session.
- <slug>.md      rules scoped to paths, with `paths:` frontmatter, so Claude Code
                 loads them only when Claude works with matching files.
Task- and keyword-scoped rules aren't rendered (a file without `paths:` would
load everywhere); hooks bring those back at the right moment.

A pure function of the live ledger: a retired or superseded rule's line is
gone after the next render, while the ledger keeps the history. Files are
written only when their content changes; files left with no rules are deleted.
Everything here is ours: twice never writes outside .claude/rules/twice/.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lib import ledger, paths, redact
from lib.cli import describe_breaks

MAX_RULES_PER_FILE = 40
MAX_LESSONS = 10
GENERATED = ("<!-- Written by twice from .claude/memory/agreements.jsonl. Don't edit by hand: "
             "use `twice add`, `twice retire <id>`, `twice why <id>`. -->")
_ID_IN_LINE = re.compile(r"\[twice ([rde]-[0-9]{8}-[0-9]{6}-[0-9a-f]{4})\]")


def _rule_line(r):
    # type: (Dict[str, Any]) -> str
    bits = ["{}, {}".format(r.get("who") or "you", (r.get("when") or "")[:10])]
    if (r.get("until") or "never") != "never":
        bits.append("until " + r["until"])
    b = describe_breaks(r.get("breaks"))
    if r.get("enforce") == "block" and b:
        bits.append("enforced: blocks " + b)
    if r.get("origin") == "inferred":
        bits.append("guessed from wording, unconfirmed")
    return "- {} — why: {} ({}) [twice {}]".format(r.get("what"), r.get("why"), "; ".join(bits), r["id"])


def _lesson_line(r):
    # type: (Dict[str, Any]) -> str
    src = r.get("source") or {}
    extra = "; instead: {}".format(src["fix"]) if src.get("fix") else ""
    return "- {} — {} (learned {}{}) [twice {}]".format(
        r.get("what"), r.get("why"), (r.get("when") or "")[:10], extra, r["id"])


def _capped(lines):
    # type: (List[str]) -> List[str]
    if len(lines) <= MAX_RULES_PER_FILE:
        return lines
    return lines[-MAX_RULES_PER_FILE:] + ["- (+{} older; see `twice list`)".format(len(lines) - MAX_RULES_PER_FILE)]


def _render_glob(g):
    # type: (str) -> str
    """Claude Code's `paths:` wants globs; a bare folder becomes folder/**."""
    g = g.strip()
    if any(ch in g for ch in "*?{["):
        return g
    return g.rstrip("/") + "/**" if (g.endswith("/") or "." not in g.rsplit("/", 1)[-1]) else g


def slug(globs):
    # type: (List[str]) -> str
    s = re.sub(r"[*?{}\[\]]", "", globs[0] if globs else "")
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()[:50]
    return s or "paths"


def _yaml_str(s):
    # type: (str) -> str
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def files_for(states, covered=frozenset()):
    # type: (Dict[str, Dict[str, Any]], Any) -> Dict[str, str]
    """{file name: content} for the current live state.

    Not rendered (no duplicates): rules imported from the user's own instruction
    files, and rules one of those files already says (`covered`), e.g. after
    Claude rewrote a CLAUDE.md line in place. The ledger keeps their provenance."""
    live = [r for r in ledger.live(states) if r.get("origin") != "instruction-file" and r["id"] not in covered]
    always = [r for r in live if r.get("kind") == "rule" and r.get("always")]
    lessons = [r for r in live if r.get("kind") == "dead-end"][-MAX_LESSONS:][::-1]
    out = {}  # type: Dict[str, str]
    if always or lessons:
        body = [GENERATED, "# Project agreements (kept by twice)", "",
                "Agreed in earlier sessions. Each line says why, who agreed it and when.", ""]
        if always:
            body += ["## Rules"] + _capped([_rule_line(r) for r in always]) + [""]
        if lessons:
            body += ["## How this project really works"] + [_lesson_line(r) for r in lessons] + [""]
        out["always.md"] = "\n".join(body)

    groups = {}  # type: Dict[Tuple[str, ...], List[Dict[str, Any]]]
    for r in live:
        if r.get("kind") != "rule" or r.get("always"):
            continue
        globs = (r.get("scope") or {}).get("paths") or []
        if globs:
            key = tuple(sorted({_render_glob(g) for g in globs}))
            groups.setdefault(key, []).append(r)
    used = set()  # type: set
    for key in sorted(groups, key=lambda k: (slug(list(k)), k)):
        name = slug(list(key))
        n, candidate = 2, name
        while candidate in used:
            candidate = "{}-{}".format(name, n)
            n += 1
        used.add(candidate)
        body = ["---", "paths:"] + ["  - " + _yaml_str(g) for g in key] + ["---", GENERATED,
                "# Agreements for {} (kept by twice)".format(", ".join(key)), ""]
        body += _capped([_rule_line(r) for r in groups[key]]) + [""]
        out[candidate + ".md"] = "\n".join(body)
    return out


def covered_by_instructions(root, states):
    # type: (Path, Dict[str, Dict[str, Any]]) -> set
    """Ids of live rules that a line in the user's instruction files already says."""
    from lib import instructions, subject
    live = [r for r in ledger.live(states) if r.get("origin") != "instruction-file"]
    if not live:
        return set()
    pool = instructions.lines(root)
    return {r["id"] for r in live if any(subject.says_the_same(r.get("what") or "", l["text"]) for l in pool)}


def render(root, states=None):
    # type: (Path, Optional[Dict[str, Dict[str, Any]]]) -> List[str]
    """Bring .claude/rules/twice/ in line with the live ledger. Returns changed paths (relative)."""
    if states is None:
        if not paths.ledger_path(root).is_file():
            return []
        states = ledger.state(root)
    want = files_for(states, covered_by_instructions(root, states))
    d = paths.rules_dir(root)
    changed = []  # type: List[str]
    if want:
        d.mkdir(parents=True, exist_ok=True)
    for name, content in want.items():
        clean, _, _ = redact.redact(content, root)
        f = d / name
        try:
            current = f.read_text(encoding="utf-8")
        except OSError:
            current = None
        if current != clean:
            f.write_text(clean, encoding="utf-8")
            changed.append(str(paths.RULES_REL / name))
    if d.is_dir():
        for f in d.glob("*.md"):
            if f.name not in want:
                f.unlink()
                changed.append(str(paths.RULES_REL / f.name))
        try:
            d.rmdir()  # only succeeds when empty
        except OSError:
            pass
    return changed


def ids_in(text):
    # type: (str) -> List[str]
    return _ID_IN_LINE.findall(text or "")


def ids_on_disk(root):
    # type: (Path) -> set
    """Ids in the rendered files as they are now (what Claude Code loaded at startup)."""
    d = paths.rules_dir(root)
    out = set()  # type: set
    if d.is_dir():
        for f in d.glob("*.md"):
            try:
                out.update(ids_in(f.read_text(encoding="utf-8")))
            except OSError:
                pass
    return out
