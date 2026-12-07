"""UserPromptSubmit: spot agreements and corrections; bring back rules for this request.

1. Spot: a likely agreement or a correction gets a short nudge asking Claude
   to record it (or confirm the rule it broke, or skip). It's stored as
   pending so the Stop hook can follow up.
2. Recall: live rules whose task, keywords or paths match the request, not
   yet shown this session, are put in context with who / when / why.
   Always-on and path-scoped rules also load natively from
   .claude/rules/twice/ (Step 5); this covers task- and keyword-scoped ones.

Writes nothing when there is nothing to say.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import detect, hookio, ledger, paths, recall, redact, scope, session  # noqa: E402

MAX_RECALL = 5

RECORD = ("twice: the user's message may set a lasting rule for this project. If it does, record it before "
          "you continue: run `twice add` as its own Bash command with the JSON in <<'EOF' (the twice skill "
          "shows the fields). If it only matters for the current task, run `twice skip \"<why>\"`. "
          "If the user asked you not to run commands right now, don't: twice keeps a note by itself.")
CORRECT = ("twice: the user seems to be correcting you. If you broke a kept rule, run "
           "`twice confirm <id> --signal correction`. If this is a rule that wasn't kept yet, record it with "
           "`twice add` (\"origin\": \"correction\"). Otherwise run `twice skip \"<why>\"`.")


def main(event):
    prompt = event.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    sid = event.get("session_id")
    root = paths.find_root(event.get("cwd"))
    ledger.prepare(root)  # queued lines from a sandboxed `twice`; the clone's copy (other branches, worktrees)
    has_ledger = paths.ledger_path(root).is_file()
    live = ledger.live(ledger.state(root)) if has_ledger else []
    st = session.load(root, sid) if (has_ledger or paths.state_dir(root).is_dir()) else {}
    shown = set(st.get("shown") or [])
    parts = []
    changed = False

    spotted = detect.classify(prompt)
    if spotted:
        clean, hits, _ = redact.redact(prompt[:600], root)
        text = CORRECT if spotted["kind"] == "correction" else RECORD
        candidates = recall.related(live, prompt)
        if spotted["kind"] == "correction":
            candidates += [r for r in live if r["id"] in shown and r not in candidates]
        if candidates:
            text += "\nRules already kept that may be the same:\n" + "\n".join(
                recall.line(r) for r in candidates[:5])
            text += ("\nSaid again -> `twice confirm <id> --signal restated`; replaced -> add "
                     "\"supersedes\": \"<id>\" to `twice add`.")
        if hits:
            text += "\nThe message contains a secret: never put its value in a record; say where it lives."
        parts.append(text)
        st["pending"] = {"kind": spotted["kind"], "strong": spotted["strong"], "prompt": clean,
                         "at": time.time()}
        changed = True

    if live:
        ctx = {"tasks": detect.tasks_of_prompt(prompt), "prompt": prompt, "paths": detect.paths_in_text(prompt)}
        recallable = [r for r in live if not r.get("always") and r.get("origin") != "instruction-file"]
        hits = [r for r in scope.matching(recallable, ctx) if r["id"] not in shown][:MAX_RECALL]
        if hits:
            parts.append(recall.block(hits, "twice: kept rules that apply to this request (follow them; if the "
                                            "request conflicts with one, say so before acting):"))
            st["shown"] = sorted(shown | {r["id"] for r in hits})
            changed = True
            session.mark_used(root, [r["id"] for r in hits])

    if changed:
        session.save(root, sid, st)
    if not parts:
        return None
    return hookio.answer("UserPromptSubmit", context="\n\n".join(parts))


if __name__ == "__main__":
    hookio.run(main)
