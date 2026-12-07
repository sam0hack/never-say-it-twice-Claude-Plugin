"""`twice enforce`: back a confirmed rule with a git hook, the brief's "back an instruction
with a check". twice prints the hook; it installs nothing.

Only rules a git hook can check truly, and without stopping the person for no reason:
- commits on a branch ("never commit straight to main")      -> pre-commit, on that branch
- pushes to a branch, or force-pushes                         -> pre-push, on the branch pushed to
- files that must not be changed ("don't touch src/legacy")   -> pre-commit, on staged changes
Rules about which commands Claude runs (`pnpm test`, `git commit` at all) are left out: twice
already blocks those in Claude sessions, a git hook can't see shell commands, and a hook on every
commit would stop the person too. Only confirmed rules: a check for a rule said once could block
real work ("Only a confirmed rule blocks").

The script is plain sh and needs only git, so it works for a teammate without the plugin.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from lib import VERSION
from lib.breaks import FILE_TOOLS

HOOKS = ("pre-commit", "pre-push")
_COMMITS = ("git commit", "git commit -m x", "git commit -am x")
_PUSHES = ("git push", "git push origin main", "git push origin HEAD", "git push -u origin feature")
_FORCE_PUSHES = ("git push --force", "git push -f", "git push --force origin main", "git push origin main --force",
                 "git push --force-with-lease")


def _matches(pattern, samples):
    # type: (str, Tuple[str, ...]) -> bool
    try:
        rx = re.compile(pattern)
    except re.error:
        return False
    return any(rx.search(s) for s in samples)


def plan(rule):
    # type: (Dict[str, Any]) -> Tuple[List[Tuple[str, str]], Optional[str]]
    """([(hook, kind)], None) for the checks that fit the rule, or ([], why none fits).
    kind: "commit-branch", "push-branch", "force-push" or "paths"."""
    if rule.get("status") != "live":
        return [], "it isn't live ({})".format(rule.get("status"))
    b = rule.get("breaks") if isinstance(rule.get("breaks"), dict) else {}
    if not (b.get("paths") or b.get("command")):
        return [], "it says nothing concrete that breaks it, so there is nothing to check"
    if rule.get("enforce") != "block":
        return [], ("it isn't confirmed yet. A check for a rule said once could block real work; it confirms "
                    "when you say it again or correct a break (`twice confirm {}`)".format(rule.get("id")))
    tools = b.get("tools") or []
    if b.get("paths") and (not tools or any(t in FILE_TOOLS for t in tools)):
        return [("pre-commit", "paths")], None
    command, branch = b.get("command") or "", b.get("branch")
    out = []  # type: List[Tuple[str, str]]
    commits, pushes = _matches(command, _COMMITS), _matches(command, _PUSHES)
    if branch and commits:
        out.append(("pre-commit", "commit-branch"))
    if branch and pushes:
        out.append(("pre-push", "push-branch"))
    if not pushes and _matches(command, _FORCE_PUSHES):
        out.append(("pre-push", "force-push"))
    if out:
        return out, None
    if commits or pushes:
        return [], ("it's about Claude running git itself, on any branch: a git hook would stop you too. "
                    "twice already blocks it in Claude sessions")
    return [], ("it's about a command run in a shell, which no git hook can see. twice already blocks it "
                "in Claude sessions")


def _sq(text):
    # type: (str) -> str
    """Single-quoted for sh: nothing inside is expanded."""
    return "'" + str(text).replace("'", "'\\''") + "'"


_ERE_SPECIAL = set(".[]()+?{}|^$\\*")


def _ere(text):
    # type: (str) -> str
    return "".join("\\" + c if c in _ERE_SPECIAL else c for c in text)


def glob_ere(pattern):
    # type: (str) -> str
    """A twice glob (lib/scope.glob_match) as a POSIX extended regex over repo-relative paths."""
    p = (pattern or "").strip()
    if p.startswith("./"):
        p = p[2:]
    p = p.rstrip("/")
    if not any(ch in p for ch in "*?{"):
        return "^" + _ere(p) + "(/.*)?$"
    out, i = [], 0
    while i < len(p):
        c = p[i]
        if p.startswith("**/", i):
            out.append("(.*/)?")
            i += 3
            continue
        if p.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if c == "*":
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "{" and p.find("}", i) != -1:
            end = p.find("}", i)
            out.append("(" + "|".join(_alt(a) for a in p[i + 1:end].split(",")) + ")")
            i = end + 1
            continue
        else:
            out.append(_ere(c))
        i += 1
    body = "".join(out)
    return ("^" if "/" in p else "(^|/)") + body + "$"


def _alt(text):
    # type: (str) -> str
    return "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else _ere(c) for c in text)


def _case_glob(branch):
    # type: (str) -> str
    """A branch glob (fnmatch) as an sh `case` pattern: the same syntax, quoted apart from * ? [ ]."""
    out = []
    for c in branch:
        out.append(c if c in "*?[]" or c.isalnum() or c in "-_./" else "\\" + c)
    return "".join(out)


def _fail_args(rule, extra=""):
    # type: (Dict[str, Any], str) -> str
    lines = ["twice: blocked by {}: {}".format(rule["id"], rule.get("what") or ""),
             "  why: {}".format(rule.get("why") or "not given")]
    return " ".join(_sq(l) for l in lines) + extra


_HEAD = """#!/bin/sh
# {hook}: checks that back confirmed twice rules. Generated by `twice enforce` ({version}) on {day}.
# Each check backs one rule in .claude/memory/agreements.jsonl; `twice why <id>` shows where it came from.
# twice printed this and installed nothing. It needs only sh and git.
# Skip it once with: git {verb} --no-verify
status=0
fail() {{ printf '%s\\n' "$@" >&2; status=1; }}
"""


def script(hook, items, day):
    # type: (str, List[Tuple[Dict[str, Any], str]], str) -> str
    """The hook script for `items`: (rule, kind) pairs, all for this hook."""
    out = [_HEAD.format(hook=hook, version=VERSION, day=day, verb="commit" if hook == "pre-commit" else "push")]
    if hook == "pre-commit":
        out.append("branch=$(git symbolic-ref --short -q HEAD)\n"
                   "staged=$(git diff --cached --name-only --diff-filter=ACDMR)\n")
        for rule, kind in items:
            b = rule["breaks"]
            out.append("\n# {}: {}\n".format(rule["id"], _one_line(rule.get("what"))))
            if kind == "commit-branch":
                out.append('case "$branch" in\n  {}) fail {} \'  (this commit is on branch \'"$branch"\')\' ;;\n'
                           "esac\n".format(_case_glob(b["branch"]), _fail_args(rule)))
            else:
                ere = "|".join(glob_ere(g) for g in b.get("paths") or [])
                body = ('hits=$(printf \'%s\\n\' "$staged" | grep -E {})\n'
                        'if [ -n "$hits" ]; then\n'
                        '  fail {} "  changed: $(printf \'%s\' "$hits" | tr \'\\n\' \' \')"\n'
                        "fi\n").format(_sq(ere), _fail_args(rule))
                if b.get("branch"):
                    body = 'case "$branch" in\n  {})\n{}  ;;\nesac\n'.format(
                        _case_glob(b["branch"]), "".join("    " + l + "\n" for l in body.splitlines()))
                out.append(body)
    else:
        out.append("is_zero() { case \"$1\" in *[!0]*) return 1 ;; esac; return 0; }\n"
                   "while read -r local_ref local_sha remote_ref remote_sha; do\n"
                   "  branch=${remote_ref#refs/heads/}\n")
        for rule, kind in items:
            b = rule["breaks"]
            out.append("\n  # {}: {}\n".format(rule["id"], _one_line(rule.get("what"))))
            target = _case_glob(b["branch"]) if b.get("branch") else "*"
            if kind == "push-branch":
                out.append('  case "$branch" in\n    {}) fail {} \'  (this push goes to \'"$branch"\')\' ;;\n'
                           "  esac\n".format(target, _fail_args(rule)))
            else:  # force-push: the remote commit isn't in what is pushed. Unknown locally: can't tell.
                out.append('  if ! is_zero "$local_sha" && ! is_zero "$remote_sha" \\\n'
                           '     && git cat-file -e "$remote_sha" 2>/dev/null \\\n'
                           '     && ! git merge-base --is-ancestor "$remote_sha" "$local_sha"; then\n'
                           '    case "$branch" in\n      {}) fail {} \'  (a force-push to \'"$branch"\')\' ;;\n'
                           "    esac\n  fi\n".format(target, _fail_args(rule)))
        out.append("done\n")
    out.append("\nexit $status\n")
    return "".join(out)


def _one_line(text):
    # type: (Any) -> str
    return re.sub(r"\s+", " ", str(text or ""))[:100]
