"""Job 4: learn from what went wrong.

PostToolUseFailure (a failing Bash command) and PostToolUse (a succeeding one)
feed this module:

- failure, then a different command for the same task works in the same session
    -> a lesson (kind "dead-end"): "use `npm test`, not `pnpm test`, for tests",
       why = the error. Rendered into always.md ("How this project really
       works"), so the next session reads it before it acts.
- a command that has a lesson fails again
    -> strike "repeat-failure" -> confirmed -> the next attempt is blocked with
       the command that works (only when a fix is known).
- a command that has a lesson succeeds
    -> the lesson retires: the project changed.
- the same command fails in 2+ sessions with no fix found
    -> a "keeps failing here" lesson (never blocks; no fix known).

Only learnable tasks count (test, build, install, run, lint, format, migrate,
deploy), and exploring commands (ls, grep, git status...) never do. Everything
written goes through redact.
"""

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lib import detect, firstrun, ledger, paths, redact, session
from lib.breaks import command_segments
from lib.cli import stem_regex

LEARNABLE = ("test", "build", "install", "run", "lint", "format", "migrate", "deploy")
TASK_WORDS = {"test": "tests", "build": "builds", "install": "installing dependencies", "run": "running it",
              "lint": "linting", "format": "formatting", "migrate": "migrations", "deploy": "deploys"}
SESSIONS_TO_KEEP_FAILING = 2
_EXPLORE = re.compile(
    r"^(ls|ll|cat|bat|head|tail|less|more|grep|rg|ag|find|fd|wc|echo|printf|which|type|file|stat|pwd|cd|test|"
    r"\[|true|false|sleep|tree|du|df|env|printenv|diff|git\s+(status|log|diff|show|branch|rev-parse|ls-files|"
    r"blame|grep|remote|config)|twice)\b")
_CONNECTORS = ("-m", "run", "run-script", "exec", "x", "dlx")
_ERR_HINT = re.compile(r"(error|err!|not found|no such|failed|cannot|can't|unable|denied|missing|unknown|"
                       r"not supported|invalid|exception|traceback)", re.I)


Context = Optional[Tuple[str, Optional[str]]]  # (additionalContext, systemMessage)


def main_segment(command):
    # type: (str) -> Optional[str]
    """The part of a compound command that matters: the last one doing a learnable task."""
    segs = command_segments(command or "")
    for seg in reversed(segs):
        if set(detect.tasks_of_command(seg)) & set(LEARNABLE):
            return seg
    for seg in reversed(segs):
        if not _EXPLORE.match(seg):
            return seg
    return None


def stem(segment):
    # type: (str) -> str
    """`pnpm test -- --watch` -> `pnpm test`; `python3 -m pytest -q` -> `python3 -m pytest`;
    `pytest tests/a.py` -> `pytest` (paths and flags are not part of the stem)."""
    words = (segment or "").split()
    if not words:
        return ""
    out = [words[0]]
    i = 1
    while i < len(words):
        w = words[i]
        if w in _CONNECTORS and i + 1 < len(words):
            out += [w, words[i + 1]]
            break
        if w.startswith("-") or w == "--":
            i += 1
            continue
        if "/" not in w and not re.search(r"\.\w{1,5}$", w):
            out.append(w)
        break
    return " ".join(out)


def learnable_task(segment):
    # type: (str) -> Optional[str]
    tasks = [t for t in detect.tasks_of_command(segment) if t in LEARNABLE]
    return tasks[0] if tasks else None


_EXIT_MEANING = {127: "`{cmd}` isn't installed or isn't on PATH (exit 127)", 126: "`{cmd}` isn't executable (exit 126)",
                 130: "interrupted (exit 130)", 137: "killed, probably out of memory (exit 137)"}


def summarize_error(error, root, command=""):
    # type: (str, Path, str) -> str
    lines = [l.strip() for l in (error or "").splitlines() if l.strip()]
    code = None
    if lines and lines[0].lower().startswith("exit code"):
        m = re.search(r"(\d+)", lines[0])
        code = int(m.group(1)) if m else None
        lines = lines[1:]
    if not lines and code in _EXIT_MEANING:
        # Seen live: a missing command arrives as just "Exit code 127", with no stderr.
        return _EXIT_MEANING[code].format(cmd=(command.split() or ["the command"])[0])
    lines = [l for l in lines if not l.lower().startswith(("npm err! a complete log", "npm error a complete log"))]
    hinted = [l for l in lines if _ERR_HINT.search(l)]
    text = (hinted or lines or ["exited with an error"])[0]
    return redact.redact(text[:200], root)[0]


def _live_lesson(root, st):
    # type: (Path, str) -> Optional[Dict[str, Any]]
    if not paths.ledger_path(root).is_file():
        return None
    return next((s for s in ledger.live(ledger.state(root)) if s.get("kind") == "dead-end" and s.get("stem") == st),
                None)


def _count_failure(root, st, sid, err, task):
    # type: (Path, str, Optional[str], str, Optional[str]) -> int
    """Distinct sessions this stem has failed in (local to this clone)."""
    d = firstrun.ensure_state_dir(root)
    data = session._read_json(root, "failures.json")
    entry = data.get(st) or {"sessions": []}
    if sid and sid not in entry["sessions"]:
        entry["sessions"] = (entry["sessions"] + [sid])[-10:]
    entry.update(error=err, task=task, at=time.time())
    data[st] = entry
    session._write_json(root, "failures.json", data)
    return len(entry["sessions"])


def on_failure(root, sid, command, error, interrupted=False):
    # type: (Path, Optional[str], str, str, bool) -> Context
    if interrupted:
        return None
    seg = main_segment(command)
    if not seg or _EXPLORE.match(seg):
        return None
    st = stem(seg)
    task = learnable_task(seg)
    err = summarize_error(error, root, seg)
    lesson = _live_lesson(root, st)
    if lesson:
        s, promoted = ledger.add_strike(root, lesson["id"], "repeat-failure", who="agent", detail=err)
        fix = (lesson.get("source") or {}).get("fix")
        ctx = "twice: `{}` failed here before too (lesson {}: {}).".format(st, lesson["id"], lesson.get("what"))
        if fix:
            ctx += " What works: `{}`.".format(fix)
            if promoted:
                ctx += " The lesson is now confirmed: the next `{}` will be blocked.".format(st)
            return ctx, ("twice: `{}` failed again; next time it's blocked (use `{}`)".format(st, fix)
                         if promoted else None)
        # A lesson with no fix yet: still remember this failure, so a fix found now can be paired.
    if not task:
        return None
    data = session.load(root, sid)
    fails = [f for f in (data.get("failures") or []) if f.get("stem") != st]
    fails.append({"stem": st, "segment": seg[:200], "task": task, "error": err, "at": time.time()})
    data["failures"] = fails[-5:]
    session.save(root, sid, data)
    count = _count_failure(root, st, sid, err, task)
    if lesson:
        return ("twice: `{}` failed here before too (lesson {}: {}). If you find what works, it will be kept."
                .format(st, lesson["id"], lesson.get("what")), None)
    if count >= SESSIONS_TO_KEEP_FAILING:
        rec = {"kind": "dead-end", "what": "`{}` keeps failing in this project".format(st),
               "why": "failed in {} sessions: {}".format(count, err), "who": "twice (from failed commands)",
               "origin": "failure", "always": True, "until": "never", "stem": st,
               "source": {"command": seg[:200], "fix": None, "session": sid},
               "scope": {"tasks": [task]}, "breaks": {"tools": ["Bash"], "command": stem_regex(st)}}
        stored = ledger.append(root, rec)
        if stored:
            return ("twice: `{}` has now failed in {} sessions ({}). Kept as lesson {} in always.md. When you find "
                    "what works, record it: `twice learn` with \"stem\": \"{}\" and the \"fix\".".format(
                        st, count, err, stored["id"], st), None)
    return None


def on_success(root, sid, command):
    # type: (Path, Optional[str], str) -> Context
    if not paths.state_dir(root).is_dir() and not paths.ledger_path(root).is_file():
        return None
    seg = main_segment(command)
    if not seg:
        return None
    st = stem(seg)
    parts, notices = [], []
    lesson = _live_lesson(root, st)
    if lesson and lesson.get("enforce") != "block":
        ledger.append(root, {"kind": "retire", "ref": lesson["id"], "who": "twice",
                             "reason": "`{}` works now".format(st)})
        parts.append("twice: `{}` works now, so lesson {} (\"{}\") no longer applies; retired.".format(
            st, lesson["id"], lesson.get("what")))
    data = session.load(root, sid)
    fails = data.get("failures") or []
    if not fails:
        return ("\n".join(parts), None) if parts else None
    task = learnable_task(seg)
    remaining = [f for f in fails if f.get("stem") != st]  # the same command working again: just a retry
    match = next((f for f in reversed(remaining) if task and f.get("task") == task), None)
    if match:
        remaining = [f for f in remaining if f is not match]
        fix = seg[:120]
        rec = {"kind": "dead-end",
               "what": "Use `{}`, not `{}`, for {}".format(stem(seg), match["stem"],
                                                          TASK_WORDS.get(task, task)),
               "why": "`{}` failed: {}".format(match["stem"], match["error"]),
               "who": "twice (from a failed command)", "origin": "failure", "always": True, "until": "never",
               "stem": match["stem"], "source": {"command": match["segment"], "fix": fix, "session": sid},
               "scope": {"tasks": [task]}, "breaks": {"tools": ["Bash"], "command": stem_regex(match["stem"])}}
        older = _live_lesson(root, match["stem"])
        stored = ledger.append(root, rec)
        if stored and older:
            ledger.append(root, {"kind": "supersede", "old": older["id"], "new": stored["id"],
                                 "reason": "a fix was found"})
        if stored:
            parts.append(
                "twice: learned from the failure earlier: `{}` failed ({}), and `{}` worked. Kept as lesson {} in "
                ".claude/rules/twice/always.md (\"How this project really works\"). If you can say why in project "
                "terms, improve it with `twice learn` and \"stem\": \"{}\" (it replaces this one).".format(
                    match["stem"], match["error"], fix, stored["id"], match["stem"]))
            notices.append("twice learned: use `{}`, not `{}`, here".format(stem(seg), match["stem"]))
    if len(remaining) != len(fails):
        data["failures"] = remaining
        session.save(root, sid, data)
    if not parts:
        return None
    return "\n".join(parts), ("; ".join(notices) or None)
