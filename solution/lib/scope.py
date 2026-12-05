"""Where a rule applies: path globs, tasks, prompt keywords, or always.

`matches(rule, ctx)` answers "should this rule be in front of Claude right
now?" and returns a short reason ("path src/payments/a.ts", "task commit"),
or None. It never decides blocking; that is `breaks.py`.

Globs: `**` crosses folders, `*` and `?` don't, `{a,b}` alternates, a pattern
without `/` matches a file name anywhere, and a plain folder (`src/legacy` or
`src/legacy/`) matches everything inside it.
"""

import re
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, List, Optional

_glob_cache = {}  # type: Dict[str, Any]


def _translate(pattern):
    # type: (str) -> str
    i, out = 0, []
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if c == "*":
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "{":
            end = pattern.find("}", i)
            if end == -1:
                out.append(re.escape(c))
            else:
                alts = pattern[i + 1:end].split(",")
                out.append("(?:" + "|".join(_translate(a) for a in alts) + ")")
                i = end + 1
                continue
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


def glob_match(path, pattern):
    # type: (str, str) -> bool
    path = (path or "").replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    pattern = (pattern or "").strip()
    if not pattern or not path:
        return False
    if pattern.startswith("./"):
        pattern = pattern[2:]
    if not any(ch in pattern for ch in "*?{"):
        folder = pattern.rstrip("/")
        return path == folder or path.startswith(folder + "/")
    target = path if "/" in pattern.rstrip("/") else PurePosixPath(path).name
    rx = _glob_cache.get(pattern)
    if rx is None:
        rx = re.compile("^" + _translate(pattern.rstrip("/")) + "$")
        _glob_cache[pattern] = rx
    return rx.match(target) is not None


def rel_path(root, p):
    # type: (Path, str) -> str
    """A tool's file path, relative to the project root, posix style."""
    if not p:
        return ""
    pp = Path(p)
    if pp.is_absolute():
        try:
            return pp.resolve().relative_to(Path(root).resolve()).as_posix()
        except (ValueError, OSError):
            return pp.as_posix()
    return PurePosixPath(p.replace("\\", "/")).as_posix()


def _keyword_hit(prompt, keywords):
    # type: (str, Iterable[str]) -> Optional[str]
    for kw in keywords or ():
        kw = (kw or "").strip()
        if kw and re.search(r"(?<![\w-])" + re.escape(kw) + r"(?:s|es)?(?![\w-])", prompt, re.I):
            return kw
    return None


def matches(rule, ctx):
    # type: (Dict[str, Any], Dict[str, Any]) -> Optional[str]
    """ctx: {"paths": [rel paths], "tasks": [task names], "prompt": str}"""
    if rule.get("always"):
        return "always"
    sc = rule.get("scope") or {}
    for p in ctx.get("paths") or ():
        for g in sc.get("paths") or ():
            if glob_match(p, g):
                return "path " + p
    tasks = set(ctx.get("tasks") or ())
    for t in sc.get("tasks") or ():
        if t in tasks:
            return "task " + t
    prompt = ctx.get("prompt") or ""
    if prompt:
        kw = _keyword_hit(prompt, sc.get("keywords") or ())
        if kw:
            return "keyword " + kw
    return None


def has_scope(rule):
    # type: (Dict[str, Any]) -> bool
    sc = rule.get("scope") or {}
    return bool(rule.get("always") or sc.get("paths") or sc.get("tasks") or sc.get("keywords"))


def matching(rules, ctx):
    # type: (Iterable[Dict[str, Any]], Dict[str, Any]) -> List[Dict[str, Any]]
    out = []
    for r in rules:
        why = matches(r, ctx)
        if why:
            out.append(dict(r, match_reason=why))
    return out
