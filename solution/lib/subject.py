"""Same subject? Word-level matching for Job 5 (dedupe, supersede, outdated lines).

Words are lowercased, stop words dropped, and lightly stemmed, so "installs"
and "installing" match. Two texts share a subject when they share at least two
words and those cover half of the shorter one, or when the shorter one is a
single distinctive word that the other contains.
"""

import re
from typing import Set, Tuple

_STOP = frozenset(
    "the and not use using for with from this that never always don dont please here there should must any "
    "all our you your are was when then into only also just like let lets now make sure will can cannot "
    "instead rather than file files code way new old run runs running get set its it's their them they "
    "what which who how why each every some more most very really project repo repository codebase".split())


def _stem(w):
    # type: (str) -> str
    for suf in ("ing", "ies", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:-len(suf)] + ("y" if suf == "ies" else "")
    return w


def words(text):
    # type: (str) -> Set[str]
    return {_stem(w) for w in re.findall(r"[a-z0-9][a-z0-9_.:-]*[a-z0-9]|[a-z0-9]", (text or "").lower())
            if len(w) >= 3 and w not in _STOP}


def score(a, b):
    # type: (str, str) -> Tuple[int, float, float]
    """(shared words, overlap of the shorter, jaccard)"""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0, 0.0, 0.0
    shared = len(wa & wb)
    return shared, shared / float(min(len(wa), len(wb))), shared / float(len(wa | wb))


def same_subject(a, b):
    # type: (str, str) -> bool
    shared, overlap, _ = score(a, b)
    if shared >= 2 and overlap >= 0.5:
        return True
    shorter = min(words(a), words(b), key=len)
    return len(shorter) == 1 and shared == 1 and len(next(iter(shorter))) >= 4


_NEGATION = re.compile(r"\b(never|not|no|don'?t|do\s+not|avoid|without|stop|nor|mustn'?t|shouldn'?t|isn'?t)\b",
                       re.I)


_TOKEN = re.compile(r"don'?t|mustn'?t|shouldn'?t|isn'?t|[a-z0-9][a-z0-9_.:-]*[a-z0-9]|[a-z0-9]")
_NEG_WORDS = frozenset(("never", "not", "no", "don't", "dont", "avoid", "without", "stop", "nor", "mustn't",
                        "shouldn't", "isn't"))


_CLAUSE = re.compile(r"[,;:()\[\]—–]|\s-\s|\.(?:\s|$)")


def _polar_sequence(text, keep):
    # type: (str, Set[str]) -> list
    """Shared words in order, each with whether a negation sits in the 2 words before it,
    within the same clause ("use pnpm, not yarn, for installs": only yarn is negated)."""
    seq, seen = [], set()
    for clause in _CLAUSE.split((text or "").lower()):
        toks = _TOKEN.findall(clause)
        for i, t in enumerate(toks):
            s = _stem(t)
            if s in keep and s not in seen:
                seen.add(s)
                seq.append((s, any(p in _NEG_WORDS for p in toks[max(0, i - 2):i])))
    return seq


def says_the_same(a, b):
    # type: (str, str) -> bool
    """Close enough that keeping both would be a duplicate, with the same stance.

    Word overlap alone isn't enough: "Use yarn for installs" shares every word
    with "Use pnpm, not yarn, for installing dependencies" but says the opposite.
    So the shared words must come in the same order, each with the same polarity
    ("not yarn" vs "yarn"; "never commit" vs "always commit"). A "not" on a word
    the other line doesn't mention doesn't count: "Use pnpm for installs" says
    the same as "Use pnpm, not yarn, for installing dependencies"."""
    shared, overlap, jaccard = score(a, b)
    if shared < 2 or (jaccard < 0.6 and overlap < 0.8):
        return False
    common = words(a) & words(b)
    return _polar_sequence(a, common) == _polar_sequence(b, common)
