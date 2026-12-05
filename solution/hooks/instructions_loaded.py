"""InstructionsLoaded: notice when Claude Code loads one of twice's rule files.

Path-scoped rules in .claude/rules/twice/ load natively when Claude works
with matching files, so no other hook sees that moment. This one records it
in the session file:
- the rule ids count as shown this session, so prompt-time recall doesn't
  repeat them;
- `loaded` keeps which file loaded and which file triggered it (evidence for
  Job 3, and usage data for decay).
No output: this event can't change anything, it only observes.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import hookio, paths, render, session  # noqa: E402


def main(event):
    fp = event.get("file_path")
    if not isinstance(fp, str):
        return None
    root = paths.find_root(event.get("cwd"))
    rules_dir = paths.rules_dir(root).resolve()
    try:
        f = Path(fp).resolve()
        f.relative_to(rules_dir)
    except (ValueError, OSError):
        return None
    try:
        ids = render.ids_in(f.read_text(encoding="utf-8"))
    except OSError:
        return None
    sid = event.get("session_id")
    st = session.load(root, sid)
    st["shown"] = sorted(set(st.get("shown") or []) | set(ids))
    loaded = st.get("loaded") or []
    loaded.append({"file": f.name, "reason": event.get("load_reason"),
                   "trigger": event.get("trigger_file_path"), "rules": ids, "at": time.time()})
    st["loaded"] = loaded[-50:]
    session.save(root, sid, st)
    if event.get("load_reason") != "session_start":
        session.mark_used(root, ids)  # always.md loads every session; that isn't "came up"
    return None


if __name__ == "__main__":
    hookio.run(main)
