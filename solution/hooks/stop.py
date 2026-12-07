"""Stop: the capture backstop.

If the user's message was spotted as a lasting rule (strong wording) or a
correction, and Claude neither recorded, confirmed nor skipped it, Claude is
asked once before it stops. If it still doesn't act, a strong agreement is
kept anyway as a regex-built rule with origin "inferred". That rule can
never block, and `twice review` lists it for the user to confirm or drop.
Weak candidates are only ever nudged, never insisted on.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import detect, hookio, ledger, paths, recall, session  # noqa: E402
from lib.cli import similar_live  # noqa: E402


def main(event):
    sid = event.get("session_id")
    root = paths.find_root(event.get("cwd"))
    ledger.prepare(root)  # queued lines from a sandboxed `twice`; the clone's copy (other branches, worktrees)
    if not paths.state_dir(root).is_dir():
        return None
    st = session.load(root, sid)
    p = st.get("pending")
    if not isinstance(p, dict):
        return None
    if not p.get("strong"):
        st.pop("pending", None)
        session.save(root, sid, st)
        return None

    quote = recall.quote_snippet(p.get("prompt") or "")
    if not p.get("asked") and not event.get("stop_hook_active"):
        p["asked"] = True
        session.save(root, sid, st)
        if p.get("kind") == "correction":
            reason = ("twice: the user corrected you (\"{}\") and nothing was recorded. Before finishing: "
                      "`twice confirm <id> --signal correction` if it was a kept rule, `twice add` with "
                      "\"origin\": \"correction\" if it's a new one, or `twice skip \"<why>\"`.").format(quote)
        else:
            reason = ("twice: the user said \"{}\". That reads like a lasting rule for this project and nothing "
                      "was recorded. Before finishing: record it with `twice add` (its own Bash command, JSON "
                      "in <<'EOF'), `twice confirm <id>` if it restates a kept rule, or `twice skip "
                      "\"<why it isn't one>\"`. If the user told you not to run commands, just finish: twice "
                      "keeps a note by itself.").format(quote)
        return {"decision": "block", "reason": reason}

    st.pop("pending", None)
    session.save(root, sid, st)
    if p.get("kind") != "candidate":
        return None
    rec = detect.fallback_rule(root, p.get("prompt") or "", paths.user_name(root))
    rec["source"]["session"] = sid
    if similar_live(ledger.state(root), rec):
        return None
    stored = ledger.append(root, rec)
    if not stored:
        return None
    return {"systemMessage": "twice kept a guessed rule {}: \"{}\". It never blocks; run `twice review` to "
                             "confirm or drop it.".format(stored["id"], recall.quote_snippet(stored["what"], 90))}


if __name__ == "__main__":
    hookio.run(main)
