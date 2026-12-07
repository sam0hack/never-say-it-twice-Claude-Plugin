"""SessionStart: sweep, report what changed, and tell Claude how to record.

1. Sweep the ledger: rules whose `until` came true are retired; rules whose
   file, script or target vanished go stale. Re-render .claude/rules/twice/,
   writing only if something differs (e.g. after a teammate's merge).
2. Scan the project's own instruction files for lines that went stale because
   the code moved, and ask Claude to propose in-place fixes.
3. On `compact`, re-inject the task/keyword rules this session had shown,
   because compaction dropped them; rendered files reload on their own.
4. Count the session for decay.

A project with no ledger and no stale lines is left untouched.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import VERSION, hookio, instructions, ledger, paths, recall, render, session, sweep, written  # noqa: E402

DECAY_SESSIONS = 10


def main(event):
    root = paths.find_root(event.get("cwd"))
    # What Claude Code loaded from .claude/rules/ at startup, before anything here renders. `prepare`
    # renders too: a new worktree gets its rule files from the clone's copy just now.
    loaded = render.ids_on_disk(root)
    ledger.prepare(root)  # queued lines from a sandboxed `twice`; the clone's copy (other branches, worktrees)
    sid = event.get("session_id")
    imported = written.sync(root)
    has_ledger = paths.ledger_path(root).is_file()
    report = sweep.run(root) if has_ledger else {"retired": [], "stale": []}
    if has_ledger:
        render.render(root)
    states = ledger.state(root) if has_ledger else {}
    live = ledger.live(states)
    # Claude Code read .claude/rules/ before this hook ran: rules rendered just now (a new worktree,
    # a ledger that arrived without its rendered files, e.g. a merge) would only load next session.
    late = [r for r in live if r["id"] in render.ids_on_disk(root) - loaded]

    parts = []
    always_md = (paths.rules_dir(root) / "always.md").is_file()
    memory = "{} live rule(s){}".format(len(live), "; always-on ones are in .claude/rules/twice/always.md"
                                        if always_md else "") if live else "no agreements kept for this project yet"
    parts.append(
        "twice {} (project memory) is active: {}. When the user agrees a lasting rule for this project, "
        "restates one, or corrects you, record it with the `twice` command, run as its own Bash command (the "
        "twice skill shows how; `twice add --help` lists the fields). `twice list` shows what is kept. If the "
        "shell says `twice` isn't found, call it as `python3 {}`."
        .format(VERSION, memory, Path(__file__).resolve().parent.parent / "bin" / "twice"))

    if imported["added"]:
        new = [states[i] for i in imported["added"] if i in states]
        parts.append("twice now enforces these lines from the project's instruction files: breaking one once "
                     "confirms it, and the next attempt is blocked.\n" + "\n".join(
                         "- {}:{} {} [{}]".format(r["source"]["file"], r["source"]["line"], r["what"], r["id"])
                         for r in new))
    if late:
        parts.append("\n".join(
            ["twice: these kept rules were written to .claude/rules/twice/ after this session's instructions "
             "loaded, so they're repeated here (they apply now):"]
            + [recall.line(r) + ("; applies only to " + ", ".join((r.get("scope") or {})["paths"])
                                 if (r.get("scope") or {}).get("paths") and not r.get("always") else "")
               for r in late]))
    changed = sweep.describe(report)
    if imported["retired"]:
        changed.append("- {} written rule(s) stopped being enforced: their line was edited or removed".format(
            len(imported["retired"])))
    if changed:
        parts.append("twice: since the last session\n" + "\n".join(changed))

    hygiene = []
    pool = instructions.lines(root)
    for o in instructions.outdated_by(root, live, all_lines=pool):
        l, r = o["line"], o["rule"]
        hygiene.append("- {}:{} \"{}\" is older than the kept rule {} \"{}\" ({}, {}) on the same subject: "
                       "if it's outdated, rewrite that line in place to the new rule.".format(
                           l["file"], l["line"], l["text"][:100], r["id"], r.get("what"), r.get("who"),
                           (r.get("when") or "")[:10]))
    for d in instructions.duplicate_lines(root, all_lines=pool):
        hygiene.append("- {}:{} and {}:{} say the same thing: keep one.".format(
            d["a"]["file"], d["a"]["line"], d["b"]["file"], d["b"]["line"]))
    for f in instructions.long_files(root):
        hygiene.append("- {} is {} lines (aim for under {}): move rules that only matter for some folders into "
                       ".claude/rules/<topic>.md with `paths:`.".format(f["file"], f["lines"],
                                                                       instructions.LONG_FILE_LINES))
    if hygiene:
        parts.append("twice: keeping the instruction files clean (mention it to the user; fix with an in-place "
                     "edit they approve):\n" + "\n".join(hygiene))

    stale_lines = instructions.scan(root)
    if stale_lines:
        parts.append(
            "twice: these lines in the project's instruction files name things that no longer exist (the code "
            "moved). Don't follow them as written. Fix each line in place with the Edit tool (the user sees and "
            "approves the edit): replace the line, never add a second one that contradicts it, and say in one "
            "line what changed.\n" + "\n".join(instructions.report_lines(stale_lines)))

    if has_ledger and event.get("source") == "compact":
        st = session.load(root, sid)
        again = [r for r in live if r["id"] in set(st.get("shown") or []) and r.get("origin") != "instruction-file"
                 and not r.get("always") and not (r.get("scope") or {}).get("paths")]
        if again:
            parts.append(recall.block(again, "twice: rules shown earlier in this session (repeated after "
                                             "compaction):"))

    if has_ledger:
        u = session.count_session(root, sid, [r["id"] for r in live])
        idle = [r for r in live if r.get("kind") == "rule" and not r.get("always") and r.get("enforce") != "block"
                and session.idle_sessions(u, r["id"]) >= DECAY_SESSIONS]
        if idle:
            parts.append("twice: {} rule(s) haven't come up in {}+ sessions; `twice review` lists them for "
                         "the user to keep or retire.".format(len(idle), DECAY_SESSIONS))

    notice = []
    if report["retired"]:
        notice.append("ended {} rule(s): {}".format(len(report["retired"]), "; ".join(
            "{} ({})".format(recall.quote_snippet(r["what"], 50), r["reason"]) for r in report["retired"])))
    if report["stale"]:
        notice.append("{} rule(s) went stale".format(len(report["stale"])))
    if stale_lines:
        notice.append("{} instruction line(s) look stale".format(len(stale_lines)))
    if imported["added"]:
        notice.append("now enforcing {} written rule(s) from your instruction files".format(len(imported["added"])))
    return hookio.answer("SessionStart", context="\n\n".join(parts),
                         user_message="twice: " + "; ".join(notice) if notice else None)


if __name__ == "__main__":
    hookio.run(main)
