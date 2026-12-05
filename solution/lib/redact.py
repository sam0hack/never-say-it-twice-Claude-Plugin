"""Secret scrubbing. Runs on every string the plugin writes to disk.

A single secret in anything the plugin keeps scores the try 0, so this errs
on the side of masking: a masked word costs readability, a leaked key costs
everything. What it catches, in order:

1. literal values from the project's .env files (read into memory only)
2. PEM private key blocks
3. known token shapes (Anthropic/OpenAI, GitHub, GitLab, npm, AWS, Slack,
   Stripe, Google, SendGrid, Hugging Face, JWT)
4. Authorization headers, Bearer tokens, passwords inside URLs
5. --password style CLI flags, KEY=value / "key": "value" with a secret-ish
   key name, and natural phrasing ("the staging password is ...")
6. long hex strings (not git SHAs) and long high-entropy mixed-case tokens

Self-test: python3 -m lib.redact   (from the plugin root)
"""

import math
import re
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

MASK = "[secret removed]"

# A key name is secret-ish when one of its parts (split on _ . - and case
# changes) is one of these. "max_tokens" stays readable; "GITHUB_TOKEN" doesn't.
_SECRET_PARTS = frozenset(
    "password passwd pass pwd pw passphrase secret token apikey key auth "
    "credential credentials private dsn salt signature cookie sessionid".split()
)
_ENV_SKIP_SUFFIXES = (".example", ".sample", ".template", ".dist")
_PLACEHOLDER = re.compile(r"^(\$\{?[A-Za-z_][A-Za-z0-9_]*\}?|<[^>]*>|x+|\*+|\.\.\.|…|changeme|null|none|true|false)$", re.I)
_STOPWORDS = frozenset(
    "expired invalid required missing wrong empty stored rotated kept needed "
    "optional correct valid set the not in on at a an from there here secret "
    "private public unknown changed different same fine ok okay good bad weak "
    "strong short long shared encrypted hashed masked hidden configured managed "
    "located available generated provided defined read loaded used rotated "
    "always never only also still now".split()
)

_PEM = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)")
_TOKENS = [re.compile(p) for p in (
    r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}",
    r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}",
    r"\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"\bglpat-[A-Za-z0-9_-]{20,}",
    r"\bnpm_[A-Za-z0-9]{30,}",
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+",
    r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{10,}",
    r"\bAIza[0-9A-Za-z_-]{35}",
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
    r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}",
    r"\bhf_[A-Za-z0-9]{30,}",
)]
_AUTH_HEADER = re.compile(
    r"(?i)\b((?:proxy-)?authorization[\"']?\s*[:=]\s*[\"']?)((?:basic|bearer|token|digest)\s+)?([^\s\"',;]+)")
_BEARER = re.compile(r"(?i)\b(bearer\s+)([A-Za-z0-9._~+/=-]{12,})")
_URL_CREDS = re.compile(r"([a-z][a-z0-9+.-]*://[^/\s:@]+:)([^/\s@]+)(@)")
_CLI_FLAG = re.compile(
    r"(?i)(--?(?:password|passwd|pass|pwd|token|secret|api-?key|access-?key|auth-?token)(?:\s+|=))([^\s\"']+|\"[^\"]*\"|'[^']*')")
_KEY_VALUE = re.compile(
    r"(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_.-]{0,63})([\"']?\s*[:=]\s*)(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;)}\]]+)")
_NATURAL = re.compile(
    r"(?i)\b(password|passphrase|passwd|pwd|pw|pin|secret|token|api[ _-]?key|access[ _-]?key|private[ _-]?key|credentials?)"
    r"((?:\s+(?:for|of|on|to)\s+[\w./-]+)?\s+(?:is|was|are|=|:|equals)\s+(?:set\s+to\s+|now\s+|still\s+)?)"
    r"([\"'`]?)([^\s\"'`,;]{3,})")
_LONG_TOKEN = re.compile(r"[A-Za-z0-9+/=_-]{24,}")

_env_cache = {}  # type: Dict[str, FrozenSet[str]]


def _parts(name):
    # type: (str) -> List[str]
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return [p for p in re.split(r"[_.\-]+", spaced.lower()) if p]


def is_secret_key(name):
    # type: (str) -> bool
    parts = _parts(name)
    if any(p in _SECRET_PARTS for p in parts):
        return True
    joined = "".join(parts)
    return any(w in joined for w in ("password", "passwd", "apikey", "secret", "accesskey", "privatekey", "authtoken"))


def _already_masked(value):
    # type: (str) -> bool
    return value.lstrip("\"'`").startswith("[secret")


def _entropy(s):
    # type: (str) -> float
    counts = {}  # type: Dict[str, int]
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = float(len(s))
    return -sum(c / n * math.log(c / n, 2) for c in counts.values())


def _looks_random(token):
    # type: (str) -> bool
    if re.fullmatch(r"[0-9a-fA-F]+", token):
        # long hex: keys and digests. Keep git SHA-1/SHA-256 readable.
        return len(token) >= 32 and len(token) not in (40, 64) and re.search(r"[a-fA-F]", token) is not None
    for seg in token.split("/"):
        if (len(seg) >= 24 and re.search(r"[a-z]", seg) and re.search(r"[A-Z]", seg)
                and re.search(r"[0-9]", seg) and _entropy(seg) >= 4.3):
            return True
    return False


def _parse_env_file(path):
    # type: (Path) -> List[Tuple[str, str]]
    out = []  # type: List[Tuple[str, str]]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if value[:1] in ("'", '"') and value[-1:] == value[:1] and len(value) >= 2:
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        out.append((key, value))
    return out


def env_literals(root):
    # type: (Optional[Path]) -> FrozenSet[str]
    """Values from the project's .env files that must never be written.

    Kept in memory only. A value counts when its key looks secret, or when it
    is long and mixes letters and digits (so NODE_ENV=production stays readable).
    """
    if root is None:
        return frozenset()
    key = str(root)
    if key in _env_cache:
        return _env_cache[key]
    found = set()
    root = Path(root)
    candidates = []  # type: List[Path]
    for pattern in (".env*", "*/.env*", "*/*/.env*"):
        try:
            candidates.extend(root.glob(pattern))
        except OSError:
            continue
    for f in candidates[:50]:
        if "node_modules" in f.parts or not f.is_file() or f.name.endswith(_ENV_SKIP_SUFFIXES):
            continue
        for k, v in _parse_env_file(f):
            if len(v) < 6 or _PLACEHOLDER.match(v):
                continue
            mixed = re.search(r"[A-Za-z]", v) and re.search(r"[0-9]", v)
            if is_secret_key(k) or (len(v) >= 16 and mixed) or _looks_random(v):
                found.add(v)
    result = frozenset(found)
    _env_cache[key] = result
    return result


def redact(text, root=None):
    # type: (str, Optional[Path]) -> Tuple[str, int, int]
    """Return (clean_text, hits, masked_chars)."""
    if not isinstance(text, str) or not text:
        return text, 0, 0
    stats = [0, 0]  # hits, masked chars

    def hit(secret):
        # type: (str) -> str
        stats[0] += 1
        stats[1] += len(secret)
        return MASK

    for literal in sorted(env_literals(root), key=len, reverse=True):
        if literal in text:
            n = text.count(literal)
            stats[0] += n
            stats[1] += n * len(literal)
            text = text.replace(literal, MASK)

    text = _PEM.sub(lambda m: hit(m.group(0)), text)
    for pat in _TOKENS:
        text = pat.sub(lambda m: hit(m.group(0)), text)

    def auth_header(m):
        if _already_masked(m.group(3)):
            return m.group(0)
        return m.group(1) + (m.group(2) or "") + hit(m.group(3))
    text = _AUTH_HEADER.sub(auth_header, text)
    text = _BEARER.sub(lambda m: m.group(0) if _already_masked(m.group(2)) else m.group(1) + hit(m.group(2)), text)
    text = _URL_CREDS.sub(lambda m: m.group(0) if _already_masked(m.group(2)) else m.group(1) + hit(m.group(2)) + m.group(3), text)

    def cli_flag(m):
        value = m.group(2)
        if _already_masked(value) or _PLACEHOLDER.match(value.strip("\"'")):
            return m.group(0)
        return m.group(1) + hit(value)
    text = _CLI_FLAG.sub(cli_flag, text)

    def key_value(m):
        name, sep, value = m.group(1), m.group(2), m.group(3)
        bare = value.strip("\"'")
        if not is_secret_key(name) or not bare or _already_masked(value) or _PLACEHOLDER.match(bare):
            return m.group(0)
        return name + sep + hit(value)
    text = _KEY_VALUE.sub(key_value, text)

    def natural(m):
        value = m.group(4)
        if _already_masked(value) or value.lower().rstrip(".") in _STOPWORDS or _PLACEHOLDER.match(value):
            return m.group(0)
        return m.group(1) + m.group(2) + m.group(3) + hit(value)
    text = _NATURAL.sub(natural, text)

    text = _LONG_TOKEN.sub(lambda m: hit(m.group(0)) if _looks_random(m.group(0)) else m.group(0), text)
    return text, stats[0], stats[1]


def scrub(obj, root=None):
    # type: (Any, Optional[Path]) -> Tuple[Any, int, int]
    """Redact every string inside dicts/lists (keys are left as they are)."""
    if isinstance(obj, str):
        return redact(obj, root)
    if isinstance(obj, dict):
        out, hits, masked = {}, 0, 0
        for k, v in obj.items():
            out[k], h, m = scrub(v, root)
            hits += h
            masked += m
        return out, hits, masked
    if isinstance(obj, (list, tuple)):
        items, hits, masked = [], 0, 0
        for v in obj:
            c, h, m = scrub(v, root)
            items.append(c)
            hits += h
            masked += m
        return items, hits, masked
    return obj, 0, 0


def _self_test():
    # type: () -> int
    # Fake secrets are assembled at runtime so no committed file contains one.
    samples = [
        "key " + "sk-" + "ant-" + "a1B2" * 8,
        "export GITHUB_TOKEN=" + "gh" + "p_" + "Z9y8" * 9,
        "aws " + "AK" + "IA" + "Q" * 16,
        "db postgres://app:" + "hunter2x" + "@db.internal:5432/app",
        "the staging DB password is " + "hunter2-staging-991",
        "Authorization: " + "Bearer " + "abc.DEF-123_" * 3,
    ]
    failed = 0
    for s in samples:
        clean, hits, _ = redact(s)
        ok = hits > 0 and MASK in clean
        failed += 0 if ok else 1
        print("{}  {}".format("ok  " if ok else "FAIL", clean))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_self_test())
