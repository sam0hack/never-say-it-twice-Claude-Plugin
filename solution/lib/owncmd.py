r"""Is this Bash command exactly a call to our own `twice` command?

PreToolUse auto-allows only commands that pass this check, so it's strict.
Every line of the command must be a plain `twice <subcommand> ...` call:
- outside quotes, words use only plain characters: no ; & | ` $ > < ( ) * ? ~ ! # { } \;
- inside double quotes there is no $ ` \ (no expansion).
A line may also chain such calls with `;`, `&&` or `||`, with plain `echo` calls
between them, and a call may end in `2>&1` and one pipe into head, tail or grep
(`twice add --help 2>&1 | head -60; echo "exit=$?"`). Claude writes them that way
(seen in evals), and a refused call waits for an approval nobody may give.

A line may instead open one heredoc (`twice add <<'EOF'`, or
`cat <<'EOF' | twice add`), and its delimiter must be quoted, so the shell
never expands the body: it's plain data on stdin. The body ends at the first
line that is exactly the delimiter, as in bash. A line that is the delimiter
plus trailing spaces is refused as ambiguous. After the body, the next line is
checked the same way, so several rules can be added in one command, one
heredoc each (seen live: three rules said at once).

Anything else falls through to Claude Code's normal permission rules.
"""

import os
import re
from typing import List, Optional

SUBCOMMANDS = frozenset(("add", "confirm", "skip", "learn", "retire", "revive", "list", "why",
                         "review", "status", "enforce", "--version", "--help", "-h"))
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


_OWN_BIN = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "bin", "twice"))


def _exe_len(words):
    # type: (List[str]) -> int
    """How many leading words name our command: `twice`, our own bin/twice by full path
    (for shells where the plugin's bin/ isn't on PATH), or `python3 <that path>`. 0 if neither."""
    if not words:
        return 0
    if words[0] == "twice" or (words[0].endswith("/twice") and os.path.realpath(words[0]) == _OWN_BIN):
        return 1
    if words[0] in ("python3", "python") and len(words) > 1 and os.path.realpath(words[1]) == _OWN_BIN:
        return 2
    return 0


def _plain_twice(line):
    # type: (str) -> bool
    words = _words(line.strip())
    n = _exe_len(words or [])
    return n > 0 and (len(words) == n or words[n] in SUBCOMMANDS)


def _split(line, ops):
    # type: (str, tuple) -> List[str]
    """Split a line at any of `ops` outside quotes (longest first). Other operators stay in
    place, so `_words` refuses them."""
    segs, cur, quote, i = [], [], None, 0
    while i < len(line):
        ch = line[i]
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        else:
            op = next((o for o in ops if line.startswith(o, i)), None)
            if op:
                segs.append("".join(cur))
                cur = []
                i += len(op)
                continue
        cur.append(ch)
        i += 1
    segs.append("".join(cur))
    return segs


_STDERR = re.compile(r"\s+2>&1\s*\Z")
FILTERS = ("head", "tail", "grep")  # read stdin, write stdout, nothing else


def _plain_echo(seg):
    # type: (str) -> bool
    words = _words(seg.strip().replace("$?", "0"))  # `echo "exit=$?"`: the status, nothing runs
    return bool(words) and words[0] == "echo"


def _own_call(seg):
    # type: (str) -> bool
    """`twice ...`, optionally `2>&1`, optionally piped into head, tail or grep."""
    parts = _split(seg, ("|",))
    if len(parts) > 2:
        return False
    if len(parts) == 2:
        words = _words(parts[1].strip())
        if not words or words[0] not in FILTERS:
            return False
    return _plain_twice(_STDERR.sub("", parts[0]))


def _plain_line(line):
    # type: (str) -> bool
    """One own call, or several chained with `;`, `&&` or `||`, with plain echoes between."""
    segs = _split(line, ("&&", "||", ";"))
    if len(segs) == 1:
        return _own_call(line)
    return (all(s.strip() and (_own_call(s) or _plain_echo(s)) for s in segs)
            and any(_own_call(s) for s in segs))


def is_own_command(command):
    # type: (object) -> bool
    if not isinstance(command, str) or not command.strip():
        return False
    if "<<" not in command and "\n" in command.strip() and _plain_twice(command):
        return True  # one call whose single-quoted JSON argument spans lines
    lines = command.strip().split("\n")
    own, i = False, 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip():
            continue
        m = _CAT_START.match(line) or _START.match(line)
        if m:
            if not _plain_twice(m.group("head")):
                return False
            delim, dash = m.group("delim"), bool(m.group("dash"))
            end = None
            for j in range(i, len(lines)):
                candidate = lines[j].lstrip("\t") if dash else lines[j]
                if candidate == delim:
                    end = j
                    break
                if candidate.rstrip(" \t") == delim:
                    return False
            if end is None:
                return False
            own, i = True, end + 1
        elif "<<" in line:
            return False
        elif _plain_line(line):
            own = True
        elif not (own and _plain_echo(line)):  # a plain echo only after an own call
            return False
    return own


def is_malformed_write(command):
    # type: (object) -> bool
    """A twice write call in a shape we won't auto-allow (so we can say how to fix it).
    `--help` only reads, so `twice learn --help | head` is left to the normal permission rules."""
    if not isinstance(command, str) or re.search(r"\stwice\s+\w+\s+(--help|-h)\b|^twice\s+\w+\s+(--help|-h)\b", command):
        return False
    return not is_own_command(command) and bool(_TWICE_WRITE.search(command))
