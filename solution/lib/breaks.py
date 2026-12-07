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
  "branch":  "main"                   # optional glob on the git branch the action runs on
}

The branch is followed through the command: `git checkout -b fix && git commit` commits on
`fix`, and `git checkout main && git commit` commits on main, whatever branch it started on.
"""

import fnmatch
import re
import shlex
from typing import Any, Dict, List, Optional, Tuple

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


_UNKNOWN = object()  # a switch to a branch we can't name (`git checkout -`, a detached HEAD)
_GIT_GLOBAL_WITH_ARG = ("-C", "-c", "--git-dir", "--work-tree", "--namespace")


def branch_switch(segment, local_branches=None):
    # type: (str, Optional[Any]) -> Any
    """The branch a command segment switches to: a name, _UNKNOWN, or None if it doesn't switch.

    `git checkout <name>` also restores a file called <name>, so it counts as a switch only when
    <name> is a local branch (`local_branches`, when the caller knows them)."""
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    if len(words) < 2 or words[0] != "git":
        return None
    i = 1
    while i < len(words) and words[i].startswith("-"):  # git -C dir -c k=v checkout ...
        i += 2 if words[i] in _GIT_GLOBAL_WITH_ARG else 1
    if i >= len(words) or words[i] not in ("checkout", "switch"):
        return None
    verb, args = words[i], words[i + 1:]
    creates = ("-b", "-B", "--orphan") if verb == "checkout" else ("-c", "-C", "--create", "--force-create", "--orphan")
    for j, a in enumerate(args):
        if a in creates:
            return args[j + 1] if j + 1 < len(args) else _UNKNOWN
        for flag in creates:
            if flag.startswith("--") and a.startswith(flag + "="):
                return a.split("=", 1)[1]
    if "--" in args:
        return None  # `git checkout -- file` (or `git checkout HEAD -- file`) restores files
    if "-" in args or "--detach" in args or (verb == "switch" and "-d" in args):
        return _UNKNOWN  # back to the previous branch, or no branch at all
    names = [a for a in args if not a.startswith("-")]
    if len(names) != 1:
        return None if verb == "checkout" else (_UNKNOWN if names else None)
    name = names[0]
    if verb == "switch":
        return name
    return name if local_branches is not None and name in local_branches else None


def _on_branch(branch, glob):
    # type: (Any, str) -> bool
    return isinstance(branch, str) and bool(branch) and fnmatch.fnmatchcase(branch, glob)


def _command_breaks(rx, call, branch_glob):
    # type: (Any, Dict[str, Any], Optional[str]) -> Optional[Tuple[str, Any]]
    """(the segment that breaks the rule, the branch it runs on), following branch switches."""
    full = call.get("command") or ""
    segments = command_segments(full)
    if not branch_glob:
        for seg in [full] + segments:
            if rx.search(seg):
                return seg, None
        return None
    branch, switched = call.get("branch"), False
    local = call.get("local_branches")
    for seg in segments:
        to = branch_switch(seg, local)
        if to is not None:
            branch, switched = to, True
            continue
        if rx.search(seg) and _on_branch(branch, branch_glob):
            return seg, branch
    if not switched and rx.search(full) and _on_branch(branch, branch_glob):
        return full, branch  # a pattern that spans segments, on a command that never switches
    return None


def broken_by(rule, call):
    # type: (Dict[str, Any], Dict[str, Any]) -> Optional[str]
    """call: {"tool": str, "paths": [rel paths], "command": str|None, "branch": str|None,
              "local_branches": [names] (optional)}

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
    if tool == "Bash":
        if not command:
            return None
        hit = _command_breaks(_command_regex(command), call, branch_glob)
        if not hit:
            return None
        seg, branch = hit
        return "Bash `{}`{}".format(seg[:120], " on branch {}".format(branch) if branch_glob else "")
    if branch_glob and not _on_branch(call.get("branch"), branch_glob):
        return None
    where = " on branch {}".format(call.get("branch")) if branch_glob else ""
    if paths:
        for p in call.get("paths") or ():
            for g in paths:
                if glob_match(p, g):
                    return "{} {}{}".format(tool, p, where)
    return None
