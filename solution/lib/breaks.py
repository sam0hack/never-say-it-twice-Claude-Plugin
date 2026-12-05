"""Does this tool call break a rule? Separate from scope on purpose.

`scope` says where a rule is worth mentioning; `breaks` says which concrete
action violates it. "Use Money in src/payments" is relevant to every edit
there but no single edit provably breaks it, so it has no `breaks` and can
never block. "Never commit straight to main" is broken by `git commit` while
on main, and only then.

breaks = {
  "tools":   ["Edit", "Write", ...]   # optional; inferred from paths/command when absent
  "paths":   ["src/legacy/**"]        # file tools: any touched path matches
  "command": "\\bgit\\s+(commit|push)\\b"   # Bash: regex, checked per command segment
  "branch":  "main"                   # optional glob on the current git branch
}
"""

import fnmatch
import re
from typing import Any, Dict, List, Optional

from lib.scope import glob_match

FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
_SEGMENT_SPLIT = re.compile(r"\s*(?:&&|\|\||;|\||\n)\s*")
_ENV_PREFIX = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:\"[^\"]*\"|'[^']*'|\S*)\s+)+")


def command_segments(command):
    # type: (str) -> List[str]
    """`cd x && FOO=1 git commit -m y` -> ['cd x', 'git commit -m y'] (env prefixes dropped)."""
    segs = []
    for seg in _SEGMENT_SPLIT.split(command or ""):
        seg = _ENV_PREFIX.sub("", seg.strip())
        if seg:
            segs.append(seg)
    return segs


def _command_regex(pattern):
    # type: (str) -> Any
    try:
        return re.compile(pattern)
    except re.error:
        return re.compile(re.escape(pattern))


def broken_by(rule, call):
    # type: (Dict[str, Any], Dict[str, Any]) -> Optional[str]
    """call: {"tool": str, "paths": [rel paths], "command": str|None, "branch": str|None}

    Returns a short description of how the call breaks the rule, or None.
    """
    b = rule.get("breaks")
    if not isinstance(b, dict):
        return None
    paths = b.get("paths") or []
    command = b.get("command")
    if not paths and not command:
        return None
    tool = call.get("tool") or ""
    tools = b.get("tools") or []
    if tools:
        if tool not in tools:
            return None
    elif not ((command and tool == "Bash") or (paths and tool in FILE_TOOLS)):
        return None

    branch_glob = b.get("branch")
    if branch_glob:
        current = call.get("branch")
        if not current or not fnmatch.fnmatchcase(current, branch_glob):
            return None

    where = " on branch {}".format(call.get("branch")) if branch_glob else ""
    if tool == "Bash":
        if not command:
            return None
        rx = _command_regex(command)
        full = call.get("command") or ""
        for seg in [full] + command_segments(full):
            if rx.search(seg):
                return "Bash `{}`{}".format(seg[:120], where)
        return None
    if paths:
        for p in call.get("paths") or ():
            for g in paths:
                if glob_match(p, g):
                    return "{} {}{}".format(tool, p, where)
    return None
