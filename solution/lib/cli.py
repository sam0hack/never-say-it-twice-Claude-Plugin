"""The `twice` command: how Claude (or you) reads and writes a project's agreements.

Claude runs it when a hook asks it to record something. Our own PreToolUse
hook lets these calls through without a permission prompt. Every record is
checked here: it must say why, quote the user, say where it applies, and
carry a `breaks` pattern that is narrow enough to block safely.

Exit codes: 0 ok · 1 no check fits (enforce) · 2 invalid input · 3 looks like an existing rule ·
4 dropped (secret)
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lib import VERSION, expiry, ledger, paths, referents, scope, session
from lib.breaks import FILE_TOOLS

KNOWN_TASKS = ("edit", "commit", "push", "test", "build", "install", "deploy", "migrate",
               "release", "run", "review", "docs", "lint", "format")
KNOWN_TOOLS = ("Bash",) + FILE_TOOLS
ORIGINS = ("user", "correction", "instruction-file")
SIGNALS = ("restated", "correction")
ADD_FIELDS = ("what", "why", "quote", "scope", "always", "breaks", "until", "supersedes", "distinct",
              "origin", "source_file", "source_line")
SIMILARITY = 0.5
DECAY_SESSIONS = 10
_TOO_BROAD_PATHS = frozenset(("*", "**", "**/*", "/**", ".", "./", "/", "*/**"))
_INNOCUOUS_COMMANDS = ("ls", "pwd", "echo hi", "git status", "cat README.md", "git diff")
_STOP = frozenset(
    "the and not use for with from this that never always don dont please here there should must any "
    "all our you your are was when then into only also just like let lets from now on make sure will "
    "can cannot instead rather than file files code way".split())

SCHEMA = r"""twice add: record a lasting project rule. Pass JSON on stdin:

twice add <<'EOF'
{"what": "Never commit straight to main; open a PR",
 "why": "CI has to run before anything lands",
 "quote": "let's never commit straight to main, CI has to run first",
 "scope": {"tasks": ["commit", "push"]},
 "breaks": {"tools": ["Bash"], "command": "\\bgit\\s+(commit|push)\\b", "branch": "main"},
 "until": "never"}
EOF

Fields
  what       required  the rule, one imperative line
  why        required  the user's reason; if none was given, the evident one, ending "(inferred)"
  quote      required  the user's own words, as they said them
  scope      required unless always=true. Where it matters:
               paths    globs, e.g. ["src/payments/**"]   (look at the repo: use real folders)
               tasks    any of: edit commit push test build install deploy migrate release run
                        review docs lint format
               keywords words that, in a request, mean the rule is relevant
  always     true only for a rule with no natural place (e.g. commit message style)
  breaks     the concrete action that breaks the rule, or null if no single action does:
               {"tools": ["Edit","Write"], "paths": ["src/legacy/**"]}
               {"tools": ["Bash"], "command": "<regex>", "branch": "main"}   (branch optional)
             Only rules with breaks can ever block, and only after a second signal.
  until      never | tag:<name> | merge:<branch> | date:YYYY-MM-DD |
             file:<path>:missing | file:<path>:exists
             ("until the redesign is merged" -> look up the branch: git branch -a)
  supersedes optional: id of the live rule this one replaces (see `twice list`)
  distinct   optional: true if a similar-looking rule exists but this one is different
  origin     optional: user (default) | correction | instruction-file
  source_file, source_line   optional: for a rule written in CLAUDE.md

Never put a secret value (password, key, token) in any field; say where it lives instead.

If the shell can't make the heredoc ("can't create temp file"), pass the same JSON as one
single-quoted argument instead, writing any ' inside it as \u0027:
  twice add '{"what": "...", ...}'
"""

LEARN_SCHEMA = r"""twice learn: keep a lesson from something that failed. Pass JSON on stdin:

twice learn <<'EOF'
{"lesson": "Run tests with npm test; pnpm is not set up here",
 "why": "pnpm test failed: no pnpm-lock.yaml; npm test passed",
 "stem": "pnpm test", "fix": "npm test", "task": "test"}
EOF

lesson and why are required. stem is the command (first words) that failed, fix the one that worked.

If the shell can't make the heredoc ("can't create temp file"), pass the same JSON as one
single-quoted argument instead, writing any ' inside it as \u0027:
  twice learn '{"lesson": "...", ...}'
"""


class Invalid(Exception):
    pass


def _days_until(day):
    # type: (str) -> int
    import datetime
    try:
        return (datetime.date(*(int(x) for x in day.split("-"))) - datetime.date.today()).days
    except (ValueError, TypeError):
        return 99


# ---------- helpers ----------

def _tokens(text):
    # type: (str) -> set
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) >= 3 and w not in _STOP}


def similarity(a, b):
    # type: (str, str) -> float
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))


def _rule_text(r):
    # type: (Dict[str, Any]) -> str
    return " ".join([r.get("what") or ""] + list((r.get("scope") or {}).get("keywords") or []))


def resolve_id(states, ident):
    # type: (Dict[str, Dict[str, Any]], str) -> str
    if ident in states:
        return ident
    hits = [k for k in states if k.startswith(ident)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise Invalid("no rule with id {} (see `twice list --all`)".format(ident))
    raise Invalid("{} matches several rules: {}".format(ident, ", ".join(hits[:5])))


def describe_scope(r):
    # type: (Dict[str, Any]) -> str
    if r.get("always"):
        return "always"
    sc = r.get("scope") or {}
    parts = []
    if sc.get("paths"):
        parts.append(", ".join(sc["paths"]))
    if sc.get("tasks"):
        parts.append("task " + "/".join(sc["tasks"]))
    if sc.get("keywords"):
        parts.append("when asked about " + "/".join(sc["keywords"]))
    return " · ".join(parts) or "nowhere"


def describe_breaks(b):
    # type: (Optional[Dict[str, Any]]) -> Optional[str]
    if not isinstance(b, dict) or not (b.get("paths") or b.get("command")):
        return None
    tools = "/".join(b.get("tools") or (["Bash"] if b.get("command") else ["Edit", "Write"]))
    what = "`{}`".format(b["command"]) if b.get("command") else ", ".join(b.get("paths") or [])
    branch = " on branch {}".format(b["branch"]) if b.get("branch") else ""
    return "{} {}{}".format(tools, what, branch)


def _str(data, key, required=True, max_len=500):
    # type: (Dict[str, Any], str, bool, int) -> Optional[str]
    v = data.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise Invalid("`{}` is required (see `twice add --help`)".format(key))
        return None
    if not isinstance(v, str):
        raise Invalid("`{}` must be a string".format(key))
    v = " ".join(v.split())
    return v[:max_len]


def _list(value, key):
    # type: (Any, str) -> List[str]
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise Invalid("`{}` must be a list of strings".format(key))
    return [x.strip() for x in value if x.strip()]


def _norm_glob(g):
    # type: (str) -> str
    return g[2:] if g.startswith("./") else g


def _glob_base_exists(root, g):
    # type: (Path, str) -> bool
    base = re.split(r"[*?{]", g, maxsplit=1)[0].rstrip("/")
    return not base or "/" not in g or (root / base).exists() or (root / base).parent.exists()


# ---------- validation ----------

def build_rule(root, data):
    # type: (Path, Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]
    """Turn Claude's JSON into a ledger record. Raises Invalid with a fixable message."""
    if not isinstance(data, dict):
        raise Invalid("the input must be one JSON object (see `twice add --help`)")
    unknown_keys = sorted(set(data) - set(ADD_FIELDS))
    if unknown_keys:
        raise Invalid("unknown field(s) {}; the fields are: {}".format(
            ", ".join(unknown_keys), ", ".join(ADD_FIELDS)))
    warnings = []  # type: List[str]
    what = _str(data, "what", max_len=200)
    why = _str(data, "why")
    quote = _str(data, "quote", required=False, max_len=600)
    if not quote:
        spotted = session.pending(root, session.last_session(root)) or {}
        quote = spotted.get("prompt")
        if not quote:
            raise Invalid("`quote` is required: the user's own words (see `twice add --help`)")
    origin = data.get("origin") or "user"
    if origin not in ORIGINS:
        raise Invalid("`origin` must be one of: " + ", ".join(ORIGINS))

    raw_scope = data.get("scope") or {}
    if not isinstance(raw_scope, dict):
        raise Invalid("`scope` must be an object with paths / tasks / keywords")
    sc = {"paths": [_norm_glob(g) for g in _list(raw_scope.get("paths"), "scope.paths")],
          "tasks": [t.lower() for t in _list(raw_scope.get("tasks"), "scope.tasks")],
          "keywords": _list(raw_scope.get("keywords"), "scope.keywords")}
    always = bool(data.get("always"))
    for g in sc["paths"]:
        if g in _TOO_BROAD_PATHS:
            raise Invalid("scope.paths {!r} is the whole repo; use always: true instead".format(g))
        if not _glob_base_exists(root, g):
            warnings.append("scope path {} does not exist yet".format(g))
    unknown = [t for t in sc["tasks"] if t not in KNOWN_TASKS]
    if unknown:
        warnings.append("unknown task(s) {}; known: {}".format(", ".join(unknown), " ".join(KNOWN_TASKS)))
    if not always and not (sc["paths"] or sc["tasks"] or sc["keywords"]):
        raise Invalid("say where the rule applies: scope.paths, scope.tasks or scope.keywords "
                      "(or always: true if it truly applies everywhere)")

    brk = data.get("breaks")
    if brk is not None:
        if not isinstance(brk, dict):
            raise Invalid("`breaks` must be an object or null")
        bpaths = [_norm_glob(g) for g in _list(brk.get("paths"), "breaks.paths")]
        command = brk.get("command")
        if command is not None and (not isinstance(command, str) or not command.strip()):
            raise Invalid("breaks.command must be a non-empty regex string")
        tools = _list(brk.get("tools"), "breaks.tools")
        bad_tools = [t for t in tools if t not in KNOWN_TOOLS]
        if bad_tools:
            raise Invalid("breaks.tools: unknown {} (use {})".format(", ".join(bad_tools), ", ".join(KNOWN_TOOLS)))
        if not bpaths and not command:
            brk = None
        else:
            for g in bpaths:
                if g in _TOO_BROAD_PATHS:
                    raise Invalid("breaks.paths {!r} would block every edit; be specific".format(g))
            if command:
                try:
                    rx = re.compile(command)
                except re.error as e:
                    raise Invalid("breaks.command is not a valid regex: {}".format(e))
                too_broad = [c for c in _INNOCUOUS_COMMANDS if rx.search(c)]
                if too_broad:
                    raise Invalid("breaks.command matches harmless commands ({}); make it narrower"
                                  .format(", ".join(too_broad)))
            branch = brk.get("branch")
            brk = {"tools": tools or None, "paths": bpaths or None, "command": command or None,
                   "branch": branch if isinstance(branch, str) and branch.strip() else None}
            brk = {k: v for k, v in brk.items() if v}

    until = data.get("until") or "never"
    if not isinstance(until, str):
        raise Invalid("`until` must be a string like never, tag:v1.2.0, merge:<branch>")
    until = until.strip()
    until_meta = None
    parsed = expiry.parse(until)
    if parsed:
        kind, arg = parsed
        if kind == "invalid":
            raise Invalid("until {!r} is not understood; use never | tag:<name> | merge:<branch> | "
                          "date:YYYY-MM-DD | file:<path>:missing | file:<path>:exists".format(until))
        if kind == "merge":
            until_meta = expiry.merge_meta(root, arg)
            if not until_meta.get("found"):
                branches = (paths.git(root, "branch", "-a", "--format=%(refname:short)") or "").split()
                warnings.append("branch {!r} not found (have: {}); the rule waits until it exists and is merged"
                                .format(arg, ", ".join(branches[:10]) or "none"))
        else:
            verdict = expiry.check(root, {"until": until})
            if verdict:
                raise Invalid("until {!r} is already true ({}): the rule would end at once".format(until, verdict[1]))
            if kind == "date" and _days_until(arg) <= 1:
                raise Invalid("until {!r} ends within a day: that's about the current task, not a lasting rule. "
                              "Don't keep it; run `twice skip \"<why>\"` instead".format(until))

    rec = {
        "kind": "rule", "what": what, "why": why, "who": paths.user_name(root), "origin": origin,
        "source": {"quote": quote, "session": session.last_session(root)},
        "scope": {k: v for k, v in sc.items() if v}, "always": always, "breaks": brk, "until": until,
    }
    if until_meta:
        rec["until_meta"] = until_meta
    if data.get("source_file"):
        rec["source"]["file"] = str(data.get("source_file"))
        rec["source"]["line"] = data.get("source_line")
    refs = referents.extract(root, [what, why, quote])
    if refs:
        rec["referents"] = refs
    return rec, warnings


def similar_live(states, rec, exclude=None):
    # type: (Dict[str, Dict[str, Any]], Dict[str, Any], Optional[str]) -> List[Tuple[float, Dict[str, Any]]]
    out = []
    for s in ledger.live(states):
        if s.get("kind") != rec.get("kind") or s["id"] == exclude:
            continue
        sim = similarity(_rule_text(rec), _rule_text(s))
        if sim >= SIMILARITY:
            out.append((sim, s))
    return sorted(out, key=lambda t: -t[0])


# ---------- commands ----------

_JSON_ARG = []  # type: List[str]


def _read_stdin_json():
    # type: () -> Any
    """The record: one JSON argument (`twice add '{...}'`) or JSON on stdin (a heredoc).
    The argument form needs no temp file, for shells whose temp dir isn't writable."""
    if _JSON_ARG:
        raw, where = _JSON_ARG[0], "the argument"
    else:
        if sys.stdin is None or sys.stdin.isatty():
            raise Invalid("pass the JSON on stdin, e.g. twice add <<'EOF' {...} EOF, or as one argument: "
                          "twice add '{...}' (see --help)")
        raw, where = sys.stdin.read(), "stdin"
    try:
        return json.loads(raw)
    except ValueError as e:
        raise Invalid("{} is not valid JSON: {}".format(where, e))


def cmd_add(root, args):
    data = _read_stdin_json()
    rec, warnings = build_rule(root, data)
    states = ledger.state(root)
    old = data.get("supersedes")
    if old:
        old = resolve_id(states, str(old))
        if states[old]["status"] != "live":
            raise Invalid("{} is not live ({}); nothing to supersede".format(old, states[old]["status"]))
    elif not data.get("distinct"):
        sims = similar_live(states, rec)
        if sims:
            sim, s = sims[0]
            print("twice: this looks like {} ({:.0%} similar): \"{}\"".format(s["id"], sim, s["what"]))
            print("  - the user said it again        -> twice confirm {} --signal restated".format(s["id"]))
            print("  - it replaces that rule         -> add \"supersedes\": \"{}\" and run twice add again".format(s["id"]))
            print("  - it is a different rule        -> add \"distinct\": true and run twice add again")
            return 3
    stored = ledger.append(root, rec)
    if stored is None:
        print("twice: nothing kept; the record was mostly secret. Say where the secret lives, not its value.")
        return 4
    if old:
        ledger.append(root, {"kind": "supersede", "old": old, "new": stored["id"],
                             "reason": "replaced by a newer agreement"})
    session.resolve_pending(root, session.last_session(root))
    from lib import instructions  # late: instructions imports referents/paths only, but keep cli light
    clash = instructions.same_subject_lines(root, _rule_text(stored), limit=2)
    for l in clash:
        warnings.append(
            "{}:{} says \"{}\": same subject. If the new rule replaces it, edit that line in place to say the new "
            "rule (don't add a second line); if it already says the same, leave it.".format(
                l["file"], l["line"], l["text"][:120]))
    _print_kept(stored, old, warnings)
    return 0


def _print_kept(s, superseded, warnings):
    print("twice kept {}: {}".format(s["id"], s["what"]))
    if s.get("_queued"):
        print("  (this shell can't write .claude/, so it's queued in .twice/inbox/; twice's hook moves it into "
              "the ledger when this command finishes: nothing more to do)")
    print("  why: {} · who: {} · applies: {} · until: {}".format(
        s["why"], s["who"], describe_scope(s), s.get("until") or "never"))
    b = describe_breaks(s.get("breaks"))
    if b:
        print("  reminds now; after a second signal (said again, a correction, or a break) it blocks {}".format(b))
    else:
        print("  reminds where it applies; it has no breaks pattern, so it never blocks")
    if superseded:
        print("  replaces {} (kept in the ledger as superseded)".format(superseded))
    for w in warnings:
        print("  note: " + w)
    print("Tell the user in one line what was kept and where it applies.")


def cmd_confirm(root, args):
    states = ledger.state(root)
    rid = resolve_id(states, args.id)
    if states[rid]["status"] != "live":
        raise Invalid("{} is {}; revive it first (twice revive {} \"why\")".format(rid, states[rid]["status"], rid))
    s, promoted = ledger.add_strike(root, rid, args.signal, who=paths.user_name(root),
                                    detail=" ".join(args.note) if args.note else None)
    session.resolve_pending(root, session.last_session(root))
    print("twice: {} signal on {} (\"{}\"), {} so far".format(args.signal, rid, s["what"], s["strikes"]))
    b = describe_breaks(s.get("breaks"))
    if promoted:
        print("  confirmed: from now on it blocks {}".format(b))
    elif s["enforce"] == "block":
        print("  already confirmed: it blocks {}".format(b))
    elif not b:
        print("  it has no breaks pattern, so it reminds but never blocks")
    return 0


def cmd_skip(root, args):
    sid = session.last_session(root)
    spotted = session.resolve_pending(root, sid) or {}
    ledger.append(root, {"kind": "skip", "reason": " ".join(args.reason), "session": sid,
                         "candidate": spotted.get("prompt")})
    print("twice: noted, nothing kept.")
    return 0


def stem_regex(stem):
    # type: (str) -> str
    words = stem.split()
    return r"(?<![\w./-])" + r"\s+".join(re.escape(w) for w in words) + r"(?![\w-])"


def cmd_learn(root, args):
    data = _read_stdin_json()
    if not isinstance(data, dict):
        raise Invalid("the input must be one JSON object (see `twice learn --help`)")
    lesson = _str(data, "lesson", max_len=200)
    why = _str(data, "why")
    stem = _str(data, "stem", required=False, max_len=80)
    fix = _str(data, "fix", required=False, max_len=200)
    task = (_str(data, "task", required=False, max_len=20) or "").lower() or None
    rec = {"kind": "dead-end", "what": lesson, "why": why, "who": "twice (from a failed command)",
           "origin": "failure", "always": True, "until": "never",
           "source": {"command": stem, "fix": fix, "session": session.last_session(root)},
           "scope": {"tasks": [task]} if task else {}}
    if stem:
        rec["stem"] = stem
        rec["breaks"] = {"tools": ["Bash"], "command": stem_regex(stem)}
    refs = referents.extract(root, [lesson, why, fix])
    if refs:
        rec["referents"] = refs
    states = ledger.state(root)
    previous = next((s for s in ledger.live(states)
                     if s.get("kind") == "dead-end" and stem and s.get("stem") == stem), None)
    stored = ledger.append(root, rec)
    if stored is None:
        print("twice: nothing kept; the lesson was mostly secret.")
        return 4
    if previous:
        ledger.append(root, {"kind": "supersede", "old": previous["id"], "new": stored["id"],
                             "reason": "lesson updated"})
    session.resolve_pending(root, session.last_session(root))
    print("twice learned {}: {}".format(stored["id"], lesson))
    print("  why: {}{}".format(why, " · instead: " + fix if fix else ""))
    if stem:
        print("  if `{}` fails here again, the next attempt is blocked with this lesson".format(stem))
    return 0


def _status_event(root, args, kind):
    states = ledger.state(root)
    rid = resolve_id(states, args.id)
    reason = " ".join(args.reason).strip()
    if not reason:
        raise Invalid("say why")
    ledger.append(root, {"kind": kind, "ref": rid, "reason": reason, "who": paths.user_name(root)})
    print("twice: {} {} (\"{}\"): {}".format("retired" if kind == "retire" else "revived",
                                           rid, states[rid]["what"], reason))
    return 0


def cmd_allow_once(root, args):
    """A user-granted exception: the next call in this session that breaks the rule goes
    through, then it blocks again (enforce.settle). Our hook always asks the user to approve
    this command (hooks/pre_tool.py), even in auto mode."""
    states = ledger.state(root)
    rid = resolve_id(states, args.id)
    reason = " ".join(args.reason).strip()
    if not reason:
        raise Invalid("say the user's reason for the exception")
    sid = session.last_session(root)
    if not sid:
        raise Invalid("can't tell which session this is; run it from inside the Claude Code session")
    st = session.load(root, sid)
    exceptions = st.get("exceptions") or {}
    exceptions[rid] = reason
    st["exceptions"] = exceptions
    session.save(root, sid, st)
    ledger.append(root, {"kind": "allow", "ref": rid, "reason": reason, "who": paths.user_name(root),
                         "session": sid})
    print("twice: {} (\"{}\") won't block the next call that breaks it in this session; then it blocks "
          "again. Reason: {}".format(rid, states[rid]["what"], reason))
    return 0


def _line(s, with_status=False):
    flag = "BLOCKS" if s["enforce"] == "block" else "reminds"
    status = "{:<10} ".format(s["status"]) if with_status else ""
    return "{}  {}{:<7}  {}  [{}]{}".format(
        s["id"], status, flag, s["what"][:70], describe_scope(s),
        "" if (s.get("until") or "never") == "never" else " until " + s["until"])


def cmd_list(root, args):
    states = ledger.state(root)
    rows = list(states.values()) if args.all else ledger.live(states)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    if not rows:
        print("twice: no {}rules kept for this project.".format("" if args.all else "live "))
        return 0
    for s in rows:
        print(_line(s, with_status=args.all))
    return 0


def cmd_why(root, args):
    states = ledger.state(root)
    s = states[resolve_id(states, args.id)]
    src = s.get("source") or {}
    print("{}  {}".format(s["id"], s["what"]))
    print("  why:     {}".format(s.get("why")))
    print("  who:     {} ({}) on {}".format(s.get("who"), s.get("origin"), s.get("when")))
    if src.get("quote"):
        print("  said:    \"{}\"".format(src["quote"]))
    if src.get("file"):
        print("  written: {}:{}".format(src["file"], src.get("line")))
    if src.get("command"):
        print("  failed:  {}{}".format(src["command"], " · worked: " + src["fix"] if src.get("fix") else ""))
    print("  session: {}".format(src.get("session") or "unknown"))
    print("  applies: {}".format(describe_scope(s)))
    print("  breaks:  {}".format(describe_breaks(s.get("breaks")) or "nothing checkable (never blocks)"))
    from lib import checks
    fits = sorted({hook for hook, _ in checks.plan(s)[0]})
    if fits:
        print("  check:   `twice enforce {}` prints a git {} hook for it".format(s["id"], " and ".join(fits)))
    print("  until:   {}".format(s.get("until") or "never"))
    print("  state:   {} · {} · {} strike(s) · {} denial(s)".format(
        s["status"], "blocks" if s["enforce"] == "block" else "reminds", s["strikes"], s["denies"]))
    for st in s.get("strike_log") or []:
        print("    strike: {} {} by {}{}".format(st.get("when"), st.get("signal"), st.get("who"),
                                                 " — " + st["detail"] if st.get("detail") else ""))
    if s.get("status_reason"):
        print("  because: {}".format(s["status_reason"]))
    if s.get("superseded_by"):
        print("  replaced by: {}".format(s["superseded_by"]))
    if s.get("referents"):
        print("  points at: {}".format(", ".join(s["referents"])))
    return 0


def cmd_review(root, args):
    states = ledger.state(root)
    usage = session.usage(root)
    todo = []
    for s in states.values():
        if s["status"] == "stale":
            todo.append((s, "stale: {}".format(s.get("status_reason"))))
        elif s["status"] == "live" and s.get("origin") == "inferred":
            todo.append((s, "guessed from wording, never confirmed"))
        elif s["status"] == "live" and (s.get("until_meta") or {}).get("found") is False:
            todo.append((s, "waits for branch {} which doesn't exist yet".format(s["until_meta"].get("branch"))))
        elif (s["status"] == "live" and s.get("kind") == "rule" and not s.get("always")
              and s.get("enforce") != "block" and session.idle_sessions(usage, s["id"]) >= DECAY_SESSIONS):
            todo.append((s, "hasn't come up in {} sessions; still needed?".format(
                session.idle_sessions(usage, s["id"]))))
    if not todo:
        print("twice: nothing to review.")
        return 0
    for s, why in todo:
        print("{}  {}\n  {}\n  keep: twice revive {} \"<why>\"  ·  drop: twice retire {} \"<why>\"".format(
            s["id"], s["what"], why, s["id"], s["id"]))
    return 0


def cmd_status(root, args):
    states = ledger.state(root)
    counts = {}  # type: Dict[str, int]
    for s in states.values():
        key = s["status"] if s["status"] != "live" else ("live, blocks" if s["enforce"] == "block" else "live")
        counts[key] = counts.get(key, 0) + 1
    print("twice {}".format(VERSION))
    print("project: {}".format(root))
    print("ledger:  {} ({} rule{})".format(paths.LEDGER_REL, len(states), "" if len(states) == 1 else "s"))
    home = paths.clone_ledger(root)
    if home is not None:
        print("shared:  {} (this clone's copy for every branch and worktree; not committed)".format(home))
    for k in sorted(counts):
        print("  {:<14} {}".format(k, counts[k]))
    return 0


def cmd_enforce(root, args):
    """Print a git hook that backs confirmed rules (lib/checks.py). Installs nothing."""
    from lib import checks
    states = ledger.state(root)
    rules = [states[resolve_id(states, args.id)]] if args.id else ledger.live(states)
    by_hook = {h: [] for h in checks.HOOKS}  # type: Dict[str, List[Any]]
    left_out = []
    for r in rules:
        fits, why_not = checks.plan(r)
        for hook, kind in fits:
            by_hook[hook].append((r, kind))
        if why_not:
            left_out.append((r, why_not))
    hook = args.hook or next((h for h in checks.HOOKS if by_hook[h]), None)
    if not hook or not by_hook[hook]:
        if args.id and left_out:
            sys.stderr.write("twice: no check for {} (\"{}\"): {}.\n".format(rules[0]["id"], rules[0]["what"],
                                                                         left_out[0][1]))
        else:
            sys.stderr.write("twice: no confirmed rule fits a {}.\n".format("git " + hook + " hook" if hook
                                                                           else "git hook"))
            for r, why in left_out:
                sys.stderr.write("  {} (\"{}\"): {}\n".format(r["id"], r["what"][:60], why))
        return 1
    sys.stdout.write(checks.script(hook, by_hook[hook], time.strftime("%Y-%m-%d", time.gmtime())))
    note = ["", "twice: that is a git {} hook for {} confirmed rule{}. Nothing was installed.".format(
        hook, len(by_hook[hook]), "" if len(by_hook[hook]) == 1 else "s"),
        "  To use it, save it as .git/hooks/{} and make it executable (chmod +x), or add it to the hook tool "
        "the project uses.".format(hook)]
    other = [h for h in checks.HOOKS if h != hook and by_hook[h]]
    for h in other:
        note.append("  {} also fit{} a {} hook: twice enforce{} --hook {}".format(
            ", ".join(r["id"] for r, _ in by_hook[h]), "s" if len(by_hook[h]) == 1 else "",
            h, " " + args.id if args.id else "", h))
    if not args.id:
        for r, why in left_out:
            if r.get("status") == "live" and r.get("enforce") == "block":
                note.append("  left out {} (\"{}\"): {}".format(r["id"], r["what"][:60], why))
    sys.stderr.write("\n".join(note) + "\n")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="twice", description="Read and write this project's agreements.")
    p.add_argument("--version", action="version", version="twice " + VERSION)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("add", help="record a rule (JSON on stdin; twice add --help)", add_help=False)
    c = sub.add_parser("confirm", help="the user said a rule again, or corrected a break")
    c.add_argument("id")
    c.add_argument("--signal", choices=SIGNALS, default="restated")
    c.add_argument("note", nargs="*")
    s = sub.add_parser("skip", help="a spotted sentence was not a lasting rule")
    s.add_argument("reason", nargs="*")
    sub.add_parser("learn", help="keep a lesson from a failure (JSON on stdin)", add_help=False)
    for name, helptext in (("retire", "end a rule"), ("revive", "keep a stale or retired rule")):
        r = sub.add_parser(name, help=helptext)
        r.add_argument("id")
        r.add_argument("reason", nargs="*")
    a = sub.add_parser("allow-once", help="the user lets one call that breaks a blocked rule through, in this session")
    a.add_argument("id")
    a.add_argument("reason", nargs="*")
    ls = sub.add_parser("list", help="live rules (--all for every state)")
    ls.add_argument("--all", action="store_true")
    ls.add_argument("--json", action="store_true")
    w = sub.add_parser("why", help="full provenance of one rule")
    w.add_argument("id")
    sub.add_parser("review", help="rules that need a human decision")
    sub.add_parser("status", help="where the memory lives and what it holds")
    e = sub.add_parser("enforce", help="print a git hook that backs confirmed rules (installs nothing)")
    e.add_argument("id", nargs="?")
    e.add_argument("--hook", choices=("pre-commit", "pre-push"))
    return p


COMMANDS = {"add": cmd_add, "confirm": cmd_confirm, "skip": cmd_skip, "learn": cmd_learn,
            "retire": lambda r, a: _status_event(r, a, "retire"),
            "revive": lambda r, a: _status_event(r, a, "revive"),
            "list": cmd_list, "why": cmd_why, "review": cmd_review, "status": cmd_status,
            "allow-once": cmd_allow_once, "enforce": cmd_enforce}


def main(argv, cwd=None):
    # type: (List[str], Optional[str]) -> int
    if argv[:1] in (["add"], ["learn"]) and any(a in ("-h", "--help") for a in argv[1:]):
        sys.stdout.write(SCHEMA if argv[0] == "add" else LEARN_SCHEMA)
        return 0
    p = parser()
    args, extra = p.parse_known_args(argv)
    if extra and args.cmd not in ("add", "learn"):
        p.error("unrecognized arguments: " + " ".join(extra))
    del _JSON_ARG[:]
    if args.cmd in ("add", "learn"):
        _JSON_ARG.extend(a for a in extra if a.lstrip().startswith("{"))
    if not args.cmd:
        p.print_help()
        return 0
    import os
    root = paths.find_root(cwd or os.getcwd())
    try:
        return COMMANDS[args.cmd](root, args)
    except Invalid as e:
        sys.stderr.write("twice: {}\n".format(e))
        return 2
