"""Where things live: the project root, the store paths, and a safe git helper.

The hooks and the `twice` command must agree on the project root even though
they start from different places (hooks get CLAUDE_PROJECT_DIR; the Bash tool's
cwd may be a subfolder). `find_root` walks up to the nearest existing ledger,
then the git toplevel (or, when git can't run, the nearest `.git`), then falls
back to where it started.
"""

import os
import re
import subprocess
from pathlib import Path
from typing import List, Optional

LEDGER_REL = Path(".claude") / "memory" / "agreements.jsonl"
RULES_REL = Path(".claude") / "rules" / "twice"
STATE_REL = Path(".twice")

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
    top = git(base, "rev-parse", "--show-toplevel")
    if top:
        return Path(top)
    for d in _ancestors(base):  # no usable git binary (a sandboxed shell): find .git ourselves
        if (d / ".git").exists():
            return d
    return base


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
    for f in [root / ".git" / "config"] + globals_:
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
