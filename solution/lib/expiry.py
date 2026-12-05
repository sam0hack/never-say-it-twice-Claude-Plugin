"""When a rule stops applying: the `until` evaluators.

until:
  tag:<name>             the tag exists                      -> retire
  merge:<branch>         the branch is merged into the default branch
                         (fast-forward merges count)           -> retire
                         the branch existed and is now gone    -> stale (ask)
                         the branch doesn't exist yet          -> wait
  date:YYYY-MM-DD        the day has passed (inclusive)        -> retire
  file:<path>:missing    the path is gone                      -> retire
  file:<path>:exists     the path has appeared                 -> retire
  never / empty          never

`check(root, rule)` returns ("retire" | "stale", reason) or None. Git calls
are time-boxed and a project that isn't a git repo simply never expires on
tag/merge. Network is never touched: no fetch, only local refs.
"""

import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lib import paths

Verdict = Optional[Tuple[str, str]]


def parse(until):
    # type: (Any) -> Optional[Tuple[str, str]]
    if not isinstance(until, str):
        return None
    u = until.strip()
    if not u or u == "never":
        return None
    kind, sep, arg = u.partition(":")
    if not sep or not arg:
        return ("invalid", u)
    kind = kind.lower()
    if kind in ("tag", "merge", "date", "file"):
        return (kind, arg.strip())
    return ("invalid", u)


def current_branch(root):
    # type: (Path) -> Optional[str]
    b = paths.git(root, "rev-parse", "--abbrev-ref", "HEAD")
    return b if b and b != "HEAD" else None


def _ref_exists(root, ref):
    # type: (Path, str) -> bool
    return paths.git(root, "rev-parse", "-q", "--verify", ref + "^{commit}") is not None


def default_targets(root):
    # type: (Path) -> List[str]
    """Refs that count as 'the main line': origin/HEAD's target and local main/master."""
    targets = []  # type: List[str]
    origin_head = paths.git(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    if origin_head:
        targets.append(origin_head)
        local = origin_head.split("/", 1)[-1]
        if _ref_exists(root, "refs/heads/" + local):
            targets.append(local)
    for name in ("main", "master", "trunk", "develop"):
        if name not in targets and _ref_exists(root, "refs/heads/" + name):
            targets.append(name)
            break
    return targets


def resolve_branch(root, branch):
    # type: (Path, str) -> Optional[str]
    for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch, branch):
        if _ref_exists(root, ref):
            return ref
    return None


def merge_meta(root, branch):
    # type: (Path, str) -> Dict[str, Any]
    """Taken when a merge: rule is created, so a branch with no commits of its
    own yet (already an ancestor of main) isn't mistaken for merged."""
    ref = resolve_branch(root, branch)
    if not ref:
        return {"branch": branch, "found": False}
    tip = paths.git(root, "rev-parse", ref)
    was_ancestor = any(
        paths.git(root, "merge-base", "--is-ancestor", ref, t) is not None
        for t in default_targets(root) if t != branch)
    return {"branch": branch, "found": True, "tip": tip, "was_ancestor": was_ancestor}


def _check_merge(root, branch, meta):
    # type: (Path, str, Dict[str, Any]) -> Verdict
    if paths.git(root, "rev-parse", "--git-dir") is None:
        return None
    ref = resolve_branch(root, branch)
    if not ref:
        if meta.get("found"):
            return ("stale", "branch {} is gone; was it merged?".format(branch))
        return None  # not created yet: wait for it (`twice review` lists these)
    targets = [t for t in default_targets(root) if t not in (branch, "origin/" + branch)]
    merged_into = next((t for t in targets
                        if paths.git(root, "merge-base", "--is-ancestor", ref, t) is not None), None)
    if not merged_into:
        return None
    if meta.get("was_ancestor") and paths.git(root, "rev-parse", ref) == meta.get("tip"):
        return None  # branch had nothing of its own when the rule was made, and still hasn't moved
    return ("retire", "branch {} is merged into {}".format(branch, merged_into))


def check(root, rule, today=None):
    # type: (Path, Dict[str, Any], Optional[datetime.date]) -> Verdict
    parsed = parse(rule.get("until"))
    if parsed is None:
        return None
    kind, arg = parsed
    if kind == "invalid":
        return ("stale", "until '{}' is not a condition twice understands".format(arg))
    if kind == "tag":
        if paths.git(root, "rev-parse", "-q", "--verify", "refs/tags/" + arg) is not None:
            return ("retire", "tag {} exists".format(arg))
        return None
    if kind == "merge":
        return _check_merge(root, arg, rule.get("until_meta") or {})
    if kind == "date":
        try:
            day = datetime.datetime.strptime(arg, "%Y-%m-%d").date()
        except ValueError:
            return ("stale", "until date '{}' is unreadable".format(arg))
        today = today or datetime.datetime.now(datetime.timezone.utc).date()
        if today > day:
            return ("retire", "date {} has passed".format(arg))
        return None
    if kind == "file":
        target, _, cond = arg.rpartition(":")
        if cond not in ("missing", "exists") or not target:
            return ("stale", "until 'file:{}' needs :missing or :exists".format(arg))
        exists = (Path(root) / target).exists()
        if cond == "missing" and not exists:
            return ("retire", "{} no longer exists".format(target))
        if cond == "exists" and exists:
            return ("retire", "{} now exists".format(target))
        return None
    return None
