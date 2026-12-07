"""Where things live: the project root, the store paths, and a safe git helper.

The hooks and the `twice` command must agree on the project root even though
they start from different places (hooks get CLAUDE_PROJECT_DIR; the Bash tool's
cwd may be a subfolder). `find_root` walks up to the nearest existing ledger,
but never past the top of a checkout (a folder holding `.git`), so a worktree
inside the project, such as `.claude/worktrees/<name>`, is its own root. Then
it tries the git toplevel, then falls back to where it started.

`clone_ledger` is the second copy of the ledger that every branch and worktree
of one clone shares, kept in git's own folder: see lib/ledger.py `sync_clone`.
"""

import os
import re
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

LEDGER_REL = Path(".claude") / "memory" / "agreements.jsonl"
RULES_REL = Path(".claude") / "rules" / "twice"
STATE_REL = Path(".twice")
CLONE_REL = Path("twice")  # inside the git common dir

GIT_TIMEOUT_S = 2.0


def git(root, *args, timeout=GIT_TIMEOUT_S):
    # type: (Path, str, float) -> Optional[str]
    """Run `git -C root <args>`. Returns stripped stdout, or None on any failure.

    Never raises, never prompts, never takes optional locks.
    """
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        out = subprocess.run(
            ["git", "-C", str(root)] + list(args),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", "replace").strip()


def _ancestors(start):
    # type: (Path) -> List[Path]
    return [start] + list(start.parents)


def find_root(start=None):
    # type: (Optional[str]) -> Path
    """The project root for a hook or a `twice` call that starts in `start`."""
    if not isinstance(start, str) or not start:
        start = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    base = Path(start).expanduser()
    try:
        base = base.resolve()
    except OSError:
        pass
    for d in _ancestors(base):
        if (d / LEDGER_REL).is_file():
            return d
        if (d / ".git").exists():
            return d  # the top of this checkout: a ledger further up belongs to another one
    top = git(base, "rev-parse", "--show-toplevel")
    if top:
        return Path(top)
    return base


def git_dirs(root):
    # type: (Path) -> Tuple[Optional[Path], Optional[Path]]
    """(top, common): the checkout's top folder, and the git folder that all of the clone's
    worktrees share. (None, None) outside git. Read from the files themselves, as git
    does, so it also works where git can't run (Claude Code's sandboxed shell).

    A main checkout has a `.git` folder: that is the common dir. A linked worktree or a
    submodule has a `.git` file saying `gitdir: <path>`; a worktree's git dir then names
    the common dir in its `commondir` file, a submodule's git dir is its own.
    """
    for d in _ancestors(Path(root)):
        g = d / ".git"
        try:
            if g.is_dir():
                return d, g
            if not g.is_file():
                continue
            text = g.read_text(encoding="utf-8", errors="replace").strip()
            if not text.startswith("gitdir:"):
                return None, None
            gd = Path(text[len("gitdir:"):].strip())
            gd = gd if gd.is_absolute() else d / gd
            common = gd
            cf = gd / "commondir"
            if cf.is_file():
                c = Path(cf.read_text(encoding="utf-8", errors="replace").strip())
                common = c if c.is_absolute() else gd / c
            return d, Path(os.path.normpath(str(common)))
        except OSError:
            return None, None
    return None, None


def clone_ledger(root):
    # type: (Path) -> Optional[Path]
    """The clone's own copy of the ledger, in the git common dir: one file for every branch
    and every worktree, which checkout, stash, reset and clean never touch. A project in a
    subfolder of the repo gets its own file. None outside git."""
    top, common = git_dirs(root)
    if common is None or top is None:
        return None
    base = common / CLONE_REL
    try:
        rel = Path(root).resolve().relative_to(top.resolve())
    except (ValueError, OSError):
        rel = Path(".")
    if str(rel) not in ("", "."):
        base = base / "projects" / rel
    return base / "agreements.jsonl"


def user_name(root):
    # type: (Path) -> str
    """Who said it: the project's git user.name, else "you"."""
    name = git(root, "config", "user.name")
    if name is None and git(root, "--version") is None:
        name = _config_name(root)  # git itself can't run here, not merely unset
    return name if name else "you"


_NAME_LINE = re.compile(r"^\s*name\s*=\s*(.+?)\s*$")


def _config_name(root):
    # type: (Path) -> str
    """user.name read from the config files themselves, for shells that can't run git
    (Claude Code's sandbox denies it). Repo config first, then the global ones."""
    home = Path(os.path.expanduser("~"))
    xdg = Path(os.environ.get("XDG_CONFIG_HOME") or str(home / ".config"))
    globals_ = [Path(os.environ["GIT_CONFIG_GLOBAL"])] if os.environ.get("GIT_CONFIG_GLOBAL") else [
        home / ".gitconfig", xdg / "git" / "config"]
    _, common = git_dirs(root)
    repo_config = [common / "config"] if common is not None else []
    for f in repo_config + globals_:
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        section = ""
        for line in lines:
            t = line.strip()
            if t.startswith("["):
                section = t.strip("[]").strip().lower()
                continue
            m = _NAME_LINE.match(line)
            if section == "user" and m:
                return m.group(1).strip('"')
    return ""


def ledger_path(root):
    # type: (Path) -> Path
    return root / LEDGER_REL


def rules_dir(root):
    # type: (Path) -> Path
    return root / RULES_REL


def state_dir(root):
    # type: (Path) -> Path
    return root / STATE_REL
