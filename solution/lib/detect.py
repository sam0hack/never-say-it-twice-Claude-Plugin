"""Spotting moments in what the user types, and naming the task of a command.

Hooks only *spot*; Claude decides. So agreement detection is broad, split by
confidence:
- strong: wording that is almost always a lasting rule ("from now on",
  "let's never", "we decided", "leave X alone until …"). The Stop backstop
  insists on these.
- weak: wording that often is ("don't touch X", "use X, not Y"). Claude gets a
  nudge, nothing more.
Obviously temporary wording ("just this once", "for this PR") is never flagged.

`fallback_rule` is the last resort when Claude didn't record a strong
candidate: a regex-built record, origin "inferred", which can never block.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from lib import expiry, paths, referents

_I = re.I
STRONG = [re.compile(p, _I) for p in (
    r"\b(from now on|going forward|moving forward|from here on|henceforth|in (the )?future)\b",
    r"\blet'?s\s+(always|never|not\s+ever|stick\s+to|standardi[sz]e|agree|keep\s+using|stop\s+using)\b",
    r"\b(we|i)\s+(have\s+)?(decided|agreed)\b",
    r"\b(always|never)\s+(ever\s+)?(use|run|commit|push|edit|touch|deploy|call|import|write|add|delete|"
    r"merge|put|skip|mock|rely|hand-?edit|modify|change|update|rename|bump|publish|install|store|log|"
    r"hardcode|disable|force|squash|rebase|create|go|do|make|start|ship|release|test|check|ask|leave)\b",
    r"\bleave\s+[^.?!\n]{1,80}?\s+alone\b",
    r"\b(don'?t|do\s+not|never)\s+[^.?!\n]{1,60}?\buntil\b",
    r"\bremember\s+(that|to)\b",
    r"\bkeep\s+in\s+mind\b",
    r"\b(our|the)\s+(convention|rule|policy|standard)\s+(is|here|for)\b",
    r"\b(in|for|across)\s+this\s+(project|repo|repository|codebase)\b[^.?!\n]{0,80}\b(always|never|use|don'?t|must)\b",
    r"\b(always|never|must)\b[^.?!\n]{0,80}\b(in|for|across)\s+this\s+(project|repo|repository|codebase)\b",
    r"\bwe\s+(always|never|don'?t\s+ever|only)\s+\w+",
    r"\bi'?d\s+(rather|prefer)\s+(we|you)\b",
)]
WEAK = [re.compile(p, _I) for p in (
    r"\b(please\s+)?(don'?t|do\s+not)\s+(ever\s+)?(touch|edit|modify|change|commit|push|deploy|use|run|"
    r"delete|remove|hand-?edit|mock|rename|move|upgrade|bump|publish|install)\b",
    r"\b(use|prefer)\s+[\w.@/+-]+\s*,?\s+(not|instead\s+of|rather\s+than|over)\s+[\w.@/+-]+",
    r"\bwe\s+(use|prefer|don'?t\s+use)\b",
    r"\b(note\s+that|fyi|for\s+the\s+record|heads\s+up)\b",
    r"\bshould\s+(always|never)\b",
    r"\b(avoid|stop)\s+(using|touching|editing|calling|committing)\b",
)]
CORRECTION = [re.compile(p, _I) for p in (
    r"\bi\s+(already\s+)?(told|asked)\s+you\b",
    r"\b(didn'?t|did\s+not)\s+i\s+(say|tell|ask)\b",
    r"\bhow\s+many\s+times\b",
    r"\b(you|we)\s+(shouldn'?t|should\s+not)\s+have\b",
    r"\bthat'?s\s+not\s+how\s+we\b",
    r"\bwe\s+don'?t\s+do\s+that\b",
    r"\b(again|once\s+more)\s*[?!]",
    r"\bnot\s+again\b",
    r"\byou\s+(broke|ignored|forgot)\s+(the|our|my)\s+(rule|convention|agreement|instruction)",
    r"\bstop\s+(doing|using|touching|committing|editing|pushing)\b",
    r"\bwhy\s+did\s+you\b[^.?!\n]{0,80}\b(again|even\s+though|when\s+i)\b",
    r"^\s*no[,.!]\s+(use|don'?t|we|it'?s|not|never|always)\b",
)]
TEMPORARY = re.compile(
    r"\b(just\s+(this|for\s+now)\s*(once|time)?|only\s+this\s+(time|once)|for\s+this\s+(pr|task|commit|change|fix|"
    r"ticket|issue|run|session|one)|this\s+time\s+only|for\s+the\s+moment|temporarily|"
    r"(just\s+)?for\s+today|today\s+only|until\s+tomorrow|for\s+(the\s+)?rest\s+of\s+(the\s+|to)?day|"
    r"(just\s+)?for\s+tonight)\b", _I)

_TASK_OF_PROMPT = [(t, re.compile(p, _I)) for t, p in (
    ("commit", r"\bcommit(s|ting|ted)?\b"),
    ("push", r"\bpush(es|ing|ed)?\b"),
    ("test", r"\b(tests?|testing|specs?|pytest|jest|vitest)\b"),
    ("build", r"\b(build|compile|bundle)\b"),
    ("install", r"\b(install|add\s+(a\s+)?(dep|dependency|package|library))\b"),
    ("deploy", r"\b(deploy(s|ing|ment)?|ship\s+(it\s+)?to\s+prod|production|staging)\b"),
    ("migrate", r"\bmigrat(e|es|ing|ion|ions)\b"),
    ("release", r"\b(release|cut\s+(a|the)\s+version|bump\s+(the\s+)?version|changelog)\b"),
    ("review", r"\b(review|pull\s+request|\bPR\b)\b"),
    ("docs", r"\b(docs?|documentation|readme)\b"),
    ("lint", r"\b(lint|linter|eslint|ruff|flake8)\b"),
    ("format", r"\b(format|prettier|black|gofmt)\b"),
)]
_TASK_OF_COMMAND = [(t, re.compile(p)) for t, p in (
    ("commit", r"^git\s+commit\b"),
    ("push", r"^git\s+push\b"),
    ("release", r"^(git\s+tag\b|npm\s+version\b|cargo\s+release\b)"),
    ("migrate", r"\b(migrate|migration|alembic|db:migrate|prisma\s+migrate)\b"),
    ("test", r"^(npm|pnpm|yarn|bun)\s+(run\s+)?test\b|^(pytest|go\s+test|cargo\s+test|jest|vitest|mocha|rspec|"
             r"mix\s+test|phpunit|python3?\s+-m\s+(pytest|unittest)|make\s+test|node\s+--test|deno\s+test|"
             r"npx\s+(jest|vitest|mocha)|dotnet\s+test|(\./)?gradlew?\s+test|mvn\s+test|tox|"
             r"(uv|poetry|pipenv)\s+run\s+(pytest|python3?\s+-m\s+pytest))\b"),
    ("build", r"^(npm|pnpm|yarn|bun)\s+(run\s+)?build\b|^(go\s+build|cargo\s+build|make(\s+build)?$|tsc\b|"
              r"gradle\w*\s+build|mvn\s+package)"),
    ("install", r"^(npm\s+(i|install|ci|add)|pnpm\s+(i|install|add)|yarn(\s+(install|add))?$|"
                r"pip3?\s+install|poetry\s+(add|install)|uv\s+(add|pip|sync)|bundle(\s+install)?$|"
                r"go\s+get|cargo\s+add|composer\s+(install|require))\b"),
    ("deploy", r"\b(deploy|kubectl\s+apply|terraform\s+apply|fly\s+deploy|vercel|netlify\s+deploy)\b"),
    ("lint", r"\b(eslint|ruff|flake8|golangci-lint|rubocop|lint)\b"),
    ("format", r"\b(prettier|black|gofmt|rustfmt|format)\b"),
    ("run", r"^(npm|pnpm|yarn|bun)\s+(run\s+)?(dev|start|serve)\b|^(python3?|node|go\s+run|cargo\s+run)\b"),
)]

_SENTENCE = re.compile(r"(?:[^.!?\n]|\.(?=\w))+[.!?]?")  # "v2.0" and "src/a.ts" don't end a sentence
_REASON = re.compile(r"(?:\b(?:because|since|so\s+that|otherwise|or\s+else)\b|—|--)\s*(.{3,200})", _I)
_UNTIL = re.compile(r"\buntil\s+((?:[^.,;!?\n]|\.(?=\w)){2,80})", _I)  # keeps "v2.0" whole
_VERSION = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?(?:-[\w.]+)?\b")
_DATE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
_CONTENT_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{2,}")
_STOP = frozenset(
    "this that with from have will would should could never always please make sure lets let's going "
    "forward from now here there they them their what when where which while about into onto just only "
    "also still because since until rather prefer project repo repository codebase rule convention "
    "remember keep mind don't dont does doing done want need like okay sure thing things stuff alone "
    "leave touch use using used before after every always never ever instead "
    "the and for you our not but all any can get got has had was are its let now off one out see set "
    "too try two way who why yes new old put".split())


_QUESTION_START = re.compile(
    r"^\s*(which|what|who|whom|whose|when|where|why|how|is|are|am|was|were|do|does|did|should|shall|can|could|"
    r"would|will|may|might|must|have|has)\b", _I)


def _is_question(text, pos):
    # type: (str, int) -> bool
    """Is the sentence around `pos` a question?"""
    start = max(text.rfind(c, 0, pos) for c in ".!?\n") + 1
    ends = [i for i in (text.find(c, pos) for c in ".!?\n") if i != -1]
    end = min(ends) if ends else len(text)
    sentence = text[start:end + 1]
    return sentence.rstrip().endswith("?") or bool(_QUESTION_START.match(sentence))


def classify(prompt):
    # type: (str) -> Optional[Dict[str, Any]]
    """{"kind": "candidate"|"correction", "strong": bool} or None."""
    if not isinstance(prompt, str):
        return None
    text = prompt.strip()
    if not text or text.startswith("/"):
        return None
    text = text[:4000]
    if any(p.search(text) for p in CORRECTION):
        return {"kind": "correction", "strong": True}
    if TEMPORARY.search(text):
        return None
    strong = [m for m in (p.search(text) for p in STRONG) if m]
    if strong:
        # A question ("which package manager must we use in this repo?") is never insisted on.
        asked = all(_is_question(text, m.start()) for m in strong)
        return {"kind": "candidate", "strong": not asked}
    if any(p.search(text) for p in WEAK):
        return {"kind": "candidate", "strong": False}
    return None


def tasks_of_prompt(prompt):
    # type: (str) -> List[str]
    return [t for t, rx in _TASK_OF_PROMPT if rx.search(prompt or "")]


def tasks_of_command(command):
    # type: (str) -> List[str]
    from lib.breaks import command_segments
    found = []  # type: List[str]
    for seg in command_segments(command or ""):
        seg_tasks = [t for t, rx in _TASK_OF_COMMAND if rx.search(seg)]
        if len(seg_tasks) > 1 and "run" in seg_tasks:
            seg_tasks.remove("run")  # `python3 -m pytest` is a test, not a generic run
        for t in seg_tasks:
            if t not in found:
                found.append(t)
    return found


def paths_in_text(text):
    # type: (str) -> List[str]
    out = []
    for m in referents._PATHLIKE.finditer(text or ""):
        tok = referents._clean_token(m.group(1))
        if tok and tok not in out:
            out.append(tok)
    return out[:10]


_CLAUSE_END = re.compile(r"[.!?;:](?=\s|$)|\n|\s[—–]\s|\s--\s")


def _trigger_clause(prompt):
    # type: (str) -> str
    """The clause the agreement is in: from the boundary before the first
    strong match to the boundary after it. "Don't run tools, just answer:
    from now on use pnpm" -> "from now on use pnpm"."""
    hits = [m for m in (p.search(prompt) for p in STRONG) if m]
    if not hits:
        sentences = [s.strip() for s in _SENTENCE.findall(prompt) if s.strip()]
        return sentences[0] if sentences else prompt.strip()
    first = min(hits, key=lambda m: m.start())
    start = 0
    for b in _CLAUSE_END.finditer(prompt, 0, first.start()):
        start = b.end()
    end_m = _CLAUSE_END.search(prompt, first.end())
    end = end_m.start() if end_m else len(prompt)
    return prompt[start:end].strip()


def _guess_until(root, text):
    # type: (Path, str) -> Dict[str, Any]
    m = _UNTIL.search(text)
    if not m:
        return {"until": "never"}
    clause = m.group(1)
    d = _DATE.search(clause)
    if d:
        return {"until": "date:" + d.group(1)}
    v = _VERSION.search(clause)
    if v and re.search(r"\b(ship|release|tag|out|launch|land)", clause, _I):
        tag = v.group(0)
        if not tag.startswith("v") and paths.git(root, "tag", "--list", "v*"):
            tag = "v" + tag
        return {"until": "tag:" + tag}
    if re.search(r"\bmerged?\b", clause, _I):
        branches = (paths.git(root, "branch", "-a", "--format=%(refname:short)") or "").split()
        words = [w.lower() for w in re.findall(r"[\w/-]{3,}", clause)]
        for b in branches:
            short = b.split("/", 1)[-1] if b.startswith("origin/") else b
            if any(w == short.lower() or w in short.lower().split("/") for w in words):
                return {"until": "merge:" + short, "until_meta": expiry.merge_meta(root, short)}
    return {"until": "never"}


# "We've agreed that X" / "we decided to X": the rule is X.
_LEAD_IN = re.compile(r"^(?:ok(?:ay)?,?\s+|so,?\s+|quick context[^:]*:\s*)?(?:we|i)(?:'ve|\s+have)?\s+"
                      r"(?:decided|agreed)(?:\s+(?:that|to|on))?\s+", _I)
# A sentence that explains rather than asks: "Float rounding put wrong totals on invoices last quarter."
_ASKS = re.compile(r"^(?:now|please|can|could|would|will|then|also|and|but|so|next|let'?s|add|make|fix|write|"
                   r"create|run|update|change|implement|help)\b", _I)


def _next_sentence_reason(prompt, clause):
    # type: (str, str) -> Optional[str]
    i = prompt.find(clause)
    if i < 0:
        return None
    rest = prompt[i + len(clause):].lstrip(" .!;:")
    m = _SENTENCE.match(rest)
    nxt = m.group(0).strip() if m else ""
    if 12 <= len(nxt) <= 200 and not _ASKS.match(nxt) and not nxt.endswith("?") and not any(
            pt.search(nxt) for pt in STRONG):
        return nxt.rstrip(".!")
    return None


def fallback_rule(root, prompt, who):
    # type: (Path, str, str) -> Dict[str, Any]
    """A regex-built record for a strong candidate Claude didn't record. Never blocks."""
    clause = _trigger_clause(prompt)
    reason = _REASON.search(clause) or _REASON.search(prompt)
    if reason:
        why = reason.group(1).strip().rstrip(".")
    else:
        why = _next_sentence_reason(prompt, clause) or "not stated; kept from the user's wording"
    sentence = re.split(r"\s*,?\s*\b(?:because|since|so\s+that)\b", clause, maxsplit=1, flags=_I)[0]
    sentence = sentence.strip(" ,")[:300] or clause[:300]
    bare = _LEAD_IN.sub("", sentence).strip(" ,")
    if bare != sentence and len(bare) >= 8:
        sentence = bare[0].upper() + bare[1:]
    scope = {}  # type: Dict[str, List[str]]
    folders = []
    for p in paths_in_text(sentence):
        target = (Path(root) / p.rstrip("/"))
        if target.is_dir():
            folders.append(p.rstrip("/") + "/**")
        elif target.exists():
            folders.append(p)
    if folders:
        scope["paths"] = folders
    tasks = tasks_of_prompt(sentence)
    if tasks:
        scope["tasks"] = tasks
    if not scope:
        words = [w.rstrip(".-_") for w in _CONTENT_WORD.findall(sentence)]
        words = [w for w in words if len(w) >= 3 and w.lower() not in _STOP]
        scope["keywords"] = sorted(set(words), key=words.index)[:3]
    rec = {"kind": "rule", "what": sentence, "why": why + " (inferred)", "who": who, "origin": "inferred",
           "source": {"quote": prompt.strip()[:600]}, "scope": scope, "always": not scope.get("keywords") and not
           scope.get("paths") and not scope.get("tasks"), "breaks": None}
    rec.update(_guess_until(root, prompt))
    return rec
