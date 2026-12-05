"""Things a rule or an instruction line points at: files, folders, npm scripts,
make targets. If one disappears, the line has gone stale because the code moved.

extract(root, texts) -> referents that exist *now* (so "missing later" means moved)
check(root, ref)     -> reason string if the referent is gone, else None

Referent forms:  "db/migrations/"   "scripts/deploy.sh"
                 "package.json#scripts.test:unit"   "Makefile#release"
"""

import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional

_EXTS = ("js", "jsx", "ts", "tsx", "mjs", "cjs", "py", "rb", "go", "rs", "java", "kt", "php", "cs",
         "md", "json", "yml", "yaml", "toml", "ini", "cfg", "sh", "sql", "css", "scss", "html",
         "vue", "svelte", "swift", "lock", "txt", "xml", "gradle", "prisma", "graphql", "proto")
_BACKTICK = re.compile(r"`([^`\n]{1,200})`")
_PATHLIKE = re.compile(r"(?<![\w./-])((?:\.{0,2}/)?[\w.@-]+(?:/[\w.@-]+)+/?|[\w.-]+\.(?:" + "|".join(_EXTS) + r"))(?![\w/-])")
_NPM_SCRIPT = re.compile(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run(?:-script)?\s+)?([\w:.-]+)")
_MAKE_TARGET = re.compile(r"\bmake\s+([\w.-]+)")
_NPM_BUILTINS = frozenset("install i add remove rm ci init exec dlx x publish link update up outdated "
                          "audit why list ls create view info login logout config cache".split())
MAX_REFERENTS = 10


def _package_scripts(root):
    # type: (Path) -> Optional[Dict[str, str]]
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return scripts if isinstance(scripts, dict) else {}


def _make_targets(root):
    # type: (Path) -> Optional[List[str]]
    for name in ("Makefile", "makefile", "GNUmakefile"):
        try:
            text = (root / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        return re.findall(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", text, re.M)
    return None


def _clean_token(tok):
    # type: (str) -> str
    tok = tok.strip().strip("'\"()[]{}<>,;")
    while tok.endswith((".", ":", ",")) and not tok.endswith(".."):
        tok = tok[:-1]
    if tok.startswith("./"):
        tok = tok[2:]
    return tok


def _safe_rel(root, tok):
    # type: (Path, str) -> Optional[str]
    if not tok or any(ch in tok for ch in "*?{}$~") or tok.startswith(("/", "..", "http")) or ".env" in tok:
        return None
    try:
        p = (root / tok)
        p.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    return tok if p.exists() else None


def extract(root, texts):
    # type: (Path, Iterable[Optional[str]]) -> List[str]
    root = Path(root)
    found = []  # type: List[str]

    def add(ref):
        if ref and ref not in found and len(found) < MAX_REFERENTS:
            found.append(ref)

    scripts = _package_scripts(root)
    targets = _make_targets(root)
    for text in texts:
        if not text:
            continue
        candidates = [m.group(1) for m in _BACKTICK.finditer(text)]
        candidates += [m.group(1) for m in _PATHLIKE.finditer(text)]
        for c in candidates:
            for tok in c.split():
                add(_safe_rel(root, _clean_token(tok)))
        if scripts:
            for m in _NPM_SCRIPT.finditer(text):
                name = m.group(1).rstrip(".,")
                if name in scripts and name not in _NPM_BUILTINS:
                    add("package.json#scripts." + name)
        if targets:
            for m in _MAKE_TARGET.finditer(text):
                name = m.group(1).rstrip(".,")
                if name in targets:
                    add("Makefile#" + name)
    return found


def check(root, ref):
    # type: (Path, str) -> Optional[str]
    root = Path(root)
    if ref.startswith("package.json#scripts."):
        name = ref[len("package.json#scripts."):]
        scripts = _package_scripts(root)
        if scripts is None:
            return "package.json is gone"
        if name not in scripts:
            have = ", ".join(sorted(scripts)[:8]) or "none"
            return 'package.json has no script "{}" (has: {})'.format(name, have)
        return None
    if ref.startswith("Makefile#"):
        name = ref[len("Makefile#"):]
        targets = _make_targets(root)
        if targets is None:
            return "Makefile is gone"
        if name not in targets:
            return 'Makefile has no target "{}"'.format(name)
        return None
    if not (root / ref).exists():
        return "{} no longer exists".format(ref)
    return None
