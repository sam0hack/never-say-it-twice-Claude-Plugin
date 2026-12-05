"""Create the session-local state folder the first time something needs it.

`.twice/` carries its own `.gitignore` containing `*`, so git ignores the whole
folder (that file included) without the plugin ever touching the user's own
`.gitignore`. Idempotent: a second call changes nothing.
"""

from pathlib import Path

from lib import paths

GITIGNORE_BODY = "# twice: session-local state, never committed\n*\n"


def ensure_state_dir(root):
    # type: (Path) -> Path
    d = paths.state_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    try:
        current = gi.read_text(encoding="utf-8")
    except OSError:
        current = None
    if current != GITIGNORE_BODY:
        gi.write_text(GITIGNORE_BODY, encoding="utf-8")
    return d
