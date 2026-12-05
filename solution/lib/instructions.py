"""The project's own instruction files: find lines that went stale because the code moved.

Scanned: CLAUDE.md, CLAUDE.local.md, .claude/CLAUDE.md, AGENTS.md, nested
CLAUDE.md files (depth 3, at most 20), and .claude/rules/**/*.md except
twice's own rendered folder. Nothing here writes: findings go to Claude, which
proposes an in-place edit for the person to accept.

A line is stale when it names something that no longer exists:
- a path (backticked, or bare with a folder in it). To avoid false alarms on
  examples, a path counts only if git history shows it once existed: "it
  existed, now it doesn't" is what "the code moved" means. Outside git, a
  path counts only if its first folder exists.
- an npm/pnpm/yarn/bun script missing from the nearest package.json
- a make target missing from the Makefile
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from lib import paths, referents

MAX_FILES_NESTED = 20
MAX_RULE_FILES = 30
MAX_FINDINGS = 8
MAX_GIT_LOOKUPS = 40
_SKIP_DIRS = frozenset(("node_modules", ".git", "vendor", "dist", "build", ".venv", "venv", "__pycache__",
                        ".next", "target", ".twice", ".cache", "coverage"))
_TOP_FILES = ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md", "AGENTS.md")
_PKG = re.compile(r"(?<![\w/-])(npm|pnpm|yarn|bun)\s+(?:run(?:-script)?\s+)?([A-Za-z][\w:.-]*)")
_NPM_SCRIPT_VERBS = frozenset(("test", "t", "tst", "start", "stop", "restart"))
_PM_BUILTINS = frozenset(
    "install i add remove rm uninstall ci init exec dlx x publish link unlink update up upgrade outdated audit "
    "why list ls create view info login logout config cache version pack prune dedupe rebuild doctor help "
    "whoami env bin root prefix store patch import global set get workspace workspaces node run run-script "
    "fund search owner team token access deprecate dist-tag explain".split())
_MAKE = re.compile(r"(?<![\w/-])make\s+([A-Za-z][\w.-]*)(?![\w=])")
_BARE_PATH = re.compile(r"(?<![\w./@-])((?:\./)?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.@-]+)+/?)")


def instruction_files(root):
    # type: (Path) -> List[Path]
    root = Path(root)
    out = [root / f for f in _TOP_FILES if (root / f).is_file()]
    nested = []  # type: List[Path]
    for dirpath, dirnames, filenames in os.walk(str(root)):
        rel_depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not (rel_depth == 0 and d == ".claude")]
        if rel_depth >= 3:
            dirnames[:] = []
        if rel_depth >= 1 and "CLAUDE.md" in filenames:
            nested.append(Path(dirpath) / "CLAUDE.md")
            if len(nested) >= MAX_FILES_NESTED:
                break
    rules = []  # type: List[Path]
    rdir = root / ".claude" / "rules"
    if rdir.is_dir():
        for f in sorted(rdir.rglob("*.md")):
            if "twice" in f.relative_to(rdir).parts[:1]:
                continue
            rules.append(f)
            if len(rules) >= MAX_RULE_FILES:
                break
    return out + sorted(nested) + rules


class _Lookups(object):
    """Per-scan caches and a budget on git calls."""

    def __init__(self, root):
        self.root = Path(root)
        self.is_git = paths.git(self.root, "rev-parse", "--git-dir") is not None
        self.budget = MAX_GIT_LOOKUPS
        self.files = None  # type: Optional[List[str]]

    def existed(self, rel):
        # type: (str) -> bool
        if not self.is_git:
            return (self.root / rel.split("/", 1)[0]).exists()
        if self.budget <= 0:
            return False
        self.budget -= 1
        out = paths.git(self.root, "log", "--all", "-1", "--format=%h", "--", rel.rstrip("/"))
        return bool(out)

    def moved_to(self, rel):
        # type: (str) -> List[str]
        if not self.is_git:
            return []
        if self.files is None:
            self.files = (paths.git(self.root, "ls-files") or "").splitlines()
        base = rel.rstrip("/").rsplit("/", 1)[-1]
        return [f for f in self.files if f.rsplit("/", 1)[-1] == base][:3]


def _path_candidates(line):
    # type: (str) -> List[str]
    cands = []
    for m in referents._BACKTICK.finditer(line):
        cands.extend(m.group(1).split())
    stripped = referents._BACKTICK.sub(" ", line)
    cands.extend(m.group(1) for m in _BARE_PATH.finditer(stripped))
    out = []
    for c in cands:
        tok = referents._clean_token(c)
        if (not tok or "/" not in tok and "." not in tok) or tok in out:
            continue
        if (tok.startswith(("/", "~", "$", "<", "@", "-", "http")) or "://" in tok or ".env" in tok
                or any(ch in tok for ch in "*?{}[]<>$=|")):
            continue
        if "/" not in tok and not re.search(r"\.[A-Za-z0-9]{1,5}$", tok):
            continue
        out.append(tok)
    return out


def _nearest(base_dir, root, name):
    # type: (Path, Path, str) -> Path
    d = base_dir
    while True:
        if (d / name).is_file():
            return d
        if d == root or root not in d.parents:
            return root
        d = d.parent


def scan(root):
    # type: (Path) -> List[Dict[str, Any]]
    """Stale lines: [{file, line, text, ref, reason}] (at most MAX_FINDINGS)."""
    root = Path(root)
    look = _Lookups(root)
    findings = []  # type: List[Dict[str, Any]]
    for f in instruction_files(root):
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        rel_file = f.relative_to(root).as_posix()
        base_dir = f.parent if f.parent.name != ".claude" else root
        if ".claude/rules" in rel_file:
            base_dir = root
        for i, line in enumerate(lines, 1):
            if not line.strip() or line.lstrip().startswith(("http://", "https://")):
                continue
            seen = set()

            def found(ref, reason):
                if ref not in seen:
                    seen.add(ref)
                    findings.append({"file": rel_file, "line": i, "text": line.strip()[:200],
                                     "ref": ref, "reason": reason})

            for tok in _path_candidates(line):
                here = (base_dir / tok).exists() or (root / tok).exists()
                if here:
                    continue
                if (root / tok.split("/", 1)[0]).exists() or base_dir == root:
                    rel = tok
                else:
                    try:
                        rel = (base_dir / tok).resolve().relative_to(root.resolve()).as_posix()
                    except (ValueError, OSError):
                        continue
                if not look.existed(rel):
                    continue
                moved = [m for m in look.moved_to(rel) if m != rel]
                reason = "{} no longer exists".format(rel) + (" (now at {}?)".format(", ".join(moved)) if moved else "")
                found(tok, reason)

            for m in _PKG.finditer(line):
                tool, verb = m.group(1), m.group(2).rstrip(".,")
                if tool == "npm" and "run" not in m.group(0).split() and verb not in _NPM_SCRIPT_VERBS:
                    continue
                if verb in _PM_BUILTINS and "run" not in m.group(0).split():
                    continue
                pkg_dir = _nearest(base_dir, root, "package.json")
                reason = referents.check(pkg_dir, "package.json#scripts." + verb)
                if reason and "is gone" not in reason:
                    found(m.group(0).rstrip(".,"), reason)

            for m in _MAKE.finditer(line):
                target = m.group(1).rstrip(".,")
                mk_dir = _nearest(base_dir, root, "Makefile")
                reason = referents.check(mk_dir, "Makefile#" + target)
                if reason and "is gone" not in reason:
                    found("make " + target, reason)
            if len(findings) >= MAX_FINDINGS:
                return findings
    return findings


def report_lines(findings):
    # type: (List[Dict[str, Any]]) -> List[str]
    return ["- {}:{} `{}`: {}".format(f["file"], f["line"], f["ref"], f["reason"]) for f in findings]
