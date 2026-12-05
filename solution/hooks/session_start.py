"""SessionStart: tell Claude twice is here, and what this project's memory holds.

Step 1: a standing line only. The expiry, staleness and decay sweeps arrive in
Step 6 (see docs/BUILD_GUIDE.md). Reads only; writes nothing to the project.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import VERSION, hookio, paths  # noqa: E402


def count_records(ledger):
    # type: (Path) -> int
    try:
        with open(str(ledger), "r", encoding="utf-8") as fh:
            return sum(1 for line in fh if line.strip())
    except OSError:
        return 0


def main(event):
    root = paths.find_root(event.get("cwd"))
    n = count_records(paths.ledger_path(root))
    if n:
        memory = "{} record(s) in .claude/memory/agreements.jsonl".format(n)
    else:
        memory = "no agreements kept for this project yet"
    context = (
        "twice {} (project memory) is active: {}. When the user agrees a lasting rule for this "
        "project, restates one, or corrects you, record it with the `twice` command, run as its own "
        "Bash command (the twice skill shows how; `twice add --help` lists the fields). "
        "`twice list` shows what is kept."
    ).format(VERSION, memory)
    return hookio.answer("SessionStart", context=context)


if __name__ == "__main__":
    hookio.run(main)
