"""How kept rules are put in front of Claude: one line each, with provenance.

Shared by the hooks that surface rules (UserPromptSubmit now; PostToolUse
and SessionStart later) so every reminder reads the same way.
"""

import re
from typing import Any, Dict, Iterable, List

from lib.cli import _tokens, describe_breaks


def line(r):
    # type: (Dict[str, Any]) -> str
    when = (r.get("when") or "")[:10]
    extra = []
    if (r.get("until") or "never") != "never":
        extra.append("until " + r["until"])
    b = describe_breaks(r.get("breaks"))
    if r.get("enforce") == "block" and b:
        extra.append("confirmed: twice blocks " + b)
    elif b:
        extra.append("breaking it again makes it blocking")
    if r.get("kind") == "dead-end" and (r.get("source") or {}).get("fix"):
        extra.append("what works: " + r["source"]["fix"])
    return "- [{}] {} (why: {}; {}, {}{})".format(
        r["id"], r.get("what"), r.get("why"), r.get("who"), when, "; " + "; ".join(extra) if extra else "")


def block(rules, header):
    # type: (Iterable[Dict[str, Any]], str) -> str
    return "\n".join([header] + [line(r) for r in rules])


def related(rules, text, limit=3):
    # type: (Iterable[Dict[str, Any]], str, int) -> List[Dict[str, Any]]
    """Rules that share most of their words with `text` (overlap, not Jaccard:
    a long prompt shouldn't dilute a short rule)."""
    words = _tokens(text)
    scored = []
    for r in rules:
        rt = _tokens(" ".join([r.get("what") or ""] + list((r.get("scope") or {}).get("keywords") or [])))
        if not rt or not words:
            continue
        shared = len(rt & words)
        if shared >= min(2, len(rt)) and shared / float(min(len(rt), len(words))) >= 0.5:
            scored.append((shared / float(len(rt)), r))
    scored.sort(key=lambda t: -t[0])
    return [r for _, r in scored[:limit]]


def quote_snippet(text, n=160):
    # type: (str, int) -> str
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[:n - 1] + "…"
