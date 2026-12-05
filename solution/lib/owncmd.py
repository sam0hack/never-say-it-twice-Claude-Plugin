r"""Is this Bash command exactly a call to our own `twice` command?

PreToolUse auto-allows only commands that pass this check, so it's strict.
Every line of the command must be a plain `twice <subcommand> ...` call:
- outside quotes, words use only plain characters: no ; & | ` $ > < ( ) * ? ~ ! # { } \;
- inside double quotes there is no $ ` \ (no expansion).

The first line may open one heredoc (`twice add <<'EOF'`, or
`cat <<'EOF' | twice add`), and its delimiter must be quoted, so the shell
never expands the body: it's plain data on stdin. The body ends at the first
line that is exactly the delimiter, as in bash. A line that is the delimiter
plus trailing spaces is refused as ambiguous. Lines after the heredoc must
again be plain `twice` calls.

Anything else falls through to Claude Code's normal permission rules.
"""

import re
from typing import List, Optional

SUBCOMMANDS = frozenset(("add", "confirm", "skip", "learn", "retire", "revive", "list", "why",
                         "review", "status", "--version", "--help", "-h"))
WRITE_SUBCOMMANDS = ("add", "learn", "confirm", "skip", "retire", "revive")
_START = re.compile(
    r"\A(?P<head>[^\n]*?)<<(?P<dash>-?)[ \t]*(?P<q>['\"])(?P<delim>[A-Za-z_][A-Za-z0-9_]*)(?P=q)[ \t]*\Z")
_CAT_START = re.compile(
    r"\Acat[ \t]*<<(?P<dash>-?)[ \t]*(?P<q>['\"])(?P<delim>[A-Za-z_][A-Za-z0-9_]*)(?P=q)[ \t]*\|[ \t]*"
    r"(?P<head>[^\n]*)\Z")
_PLAIN = re.compile(r"[A-Za-z0-9_\-.,:/=@+%]")
# A twice write call that isn't in the safe shape (chained, redirected, unquoted heredoc...).
_TWICE_WRITE = re.compile(
    r"(?:\A|&&|\|\||;|\||\n)\s*twice\s+(?:" + "|".join(WRITE_SUBCOMMANDS) + r")\b")


def _words(s):
    # type: (str) -> Optional[List[str]]
    """Split like a shell would, or None if anything could expand or chain."""
    words, cur, quote, started = [], [], None, False
    for ch in s:
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                cur.append(ch)
            continue
        if quote == '"':
            if ch == '"':
                quote = None
            elif ch in "$`\\!":
                return None
            else:
                cur.append(ch)
            continue
        if ch in "'\"":
            quote, started = ch, True
        elif ch in " \t":
            if started:
                words.append("".join(cur))
                cur, started = [], False
        elif _PLAIN.match(ch):
            cur.append(ch)
            started = True
        else:
            return None
    if quote is not None:
        return None
    if started:
        words.append("".join(cur))
    return words


def _plain_twice(line):
    # type: (str) -> bool
    words = _words(line.strip())
    return bool(words) and words[0] == "twice" and (len(words) == 1 or words[1] in SUBCOMMANDS)


def is_own_command(command):
    # type: (object) -> bool
    if not isinstance(command, str) or not command.strip():
        return False
    lines = command.strip().split("\n")
    first, rest = lines[0], lines[1:]
    m = _CAT_START.match(first) or _START.match(first)
    if m:
        if not _plain_twice(m.group("head")):
            return False
        delim, dash = m.group("delim"), bool(m.group("dash"))
        end = None
        for i, line in enumerate(rest):
            candidate = line.lstrip("\t") if dash else line
            if candidate == delim:
                end = i
                break
            if candidate.rstrip(" \t") == delim:
                return False
        if end is None:
            return False
        rest = rest[end + 1:]
    elif "<<" in first or not _plain_twice(first):
        return False
    return all(not line.strip() or ("<<" not in line and _plain_twice(line)) for line in rest)


def is_malformed_write(command):
    # type: (object) -> bool
    """A twice write call in a shape we won't auto-allow (so we can say how to fix it).
    `--help` only reads, so `twice learn --help | head` is left to the normal permission rules."""
    if not isinstance(command, str) or re.search(r"\stwice\s+\w+\s+(--help|-h)\b|^twice\s+\w+\s+(--help|-h)\b", command):
        return False
    return not is_own_command(command) and bool(_TWICE_WRITE.search(command))
