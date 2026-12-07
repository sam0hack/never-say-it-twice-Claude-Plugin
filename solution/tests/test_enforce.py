"""Step 7: stop a rule being broken again. Twice rule: the second signal confirms, then it blocks."""

import json
import os
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import ledger, paths, session, written  # noqa: E402
from lib.owncmd import is_own_command  # noqa: E402
from tests.test_cli import COMMIT, run  # noqa: E402
from tests.test_render import LEGACY  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import git, make_repo, rm  # noqa: E402


def pre(repo, tool, sid="s1", **tool_input):
    ev = {"session_id": sid, "cwd": str(repo), "hook_event_name": "PreToolUse", "tool_name": tool,
          "tool_input": tool_input}
    p = run_hook("pre_tool.py", ev, repo)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout else {}


def decision(out):
    return (out.get("hookSpecificOutput") or {}).get("permissionDecision")


class EnforceTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")
        session.record_call(self.repo, "s0")
        run(self.repo, ["add"], COMMIT)
        self.rid = ledger.read_all(self.repo)[0]["id"]

    def tearDown(self):
        rm(self.repo)

    def test_first_break_goes_through_and_confirms_second_is_blocked(self):
        first = pre(self.repo, "Bash", command="git commit -am 'quick fix'")
        self.assertIsNone(decision(first), "a rule that wasn't confirmed never blocks")
        ctx = first["hookSpecificOutput"]["additionalContext"]
        self.assertIn("breaks " + self.rid, ctx)
        self.assertIn("next attempt will be blocked", ctx)
        self.assertIn("Claude broke", first["systemMessage"])
        s = ledger.state(self.repo)[self.rid]
        self.assertEqual((s["enforce"], s["strikes"]), ("block", 1))

        second = pre(self.repo, "Bash", command="cd . && git push origin main", sid="s2")
        self.assertEqual(decision(second), "deny")
        reason = second["hookSpecificOutput"]["permissionDecisionReason"]
        for bit in ("blocked by " + self.rid, "Rule:   Never commit straight to main",
                    "Why:    CI has to run before anything lands", "by Sam Example",
                    "let's never commit straight to main", "Broken: 1 time(s) before", "Until:  never",
                    "twice allow-once " + self.rid):
            self.assertIn(bit, reason)
        self.assertEqual(ledger.state(self.repo)[self.rid]["denies"], 1)

    def test_only_matching_calls_and_branches(self):
        self.assertEqual(pre(self.repo, "Bash", command="git status"), {})
        git(self.repo, "checkout", "-q", "-b", "feat/x")
        self.assertEqual(pre(self.repo, "Bash", command="git commit -am x"), {}, "not on main")
        self.assertEqual(ledger.state(self.repo)[self.rid]["strikes"], 0)

    def test_correction_confirms_and_then_blocks(self):
        run(self.repo, ["confirm", self.rid, "--signal", "correction"])
        self.assertEqual(decision(pre(self.repo, "Bash", command="git commit -m x")), "deny")

    def test_user_exception_lifts_it_for_one_session_only(self):
        ledger.add_strike(self.repo, self.rid, "correction")
        os.environ["CLAUDE_CODE_SESSION_ID"] = "s9"
        try:
            code, out, _ = run(self.repo, ["allow-once", self.rid, "hotfix", "for", "the", "outage"])
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        self.assertEqual(code, 0, out)
        self.assertEqual(pre(self.repo, "Bash", sid="s9", command="git commit -m hotfix"), {})
        self.assertEqual(decision(pre(self.repo, "Bash", sid="s10", command="git commit -m x")), "deny")
        self.assertFalse(is_own_command("twice allow-once {} 'x'".format(self.rid)),
                         "an exception is never auto-approved: the user is asked")

    def test_file_rule_and_rules_without_breaks(self):
        rid = ledger.append(self.repo, LEGACY)["id"]
        (self.repo / "src" / "legacy").mkdir(parents=True)
        self.assertEqual(pre(self.repo, "Read", file_path=str(self.repo / "src/legacy/a.ts")), {})
        self.assertIsNone(decision(pre(self.repo, "Edit", file_path=str(self.repo / "src/legacy/a.ts"))))
        out = pre(self.repo, "Write", file_path=str(self.repo / "src/legacy/new.ts"))
        self.assertEqual(decision(out), "deny")
        self.assertIn(rid, out["hookSpecificOutput"]["permissionDecisionReason"])
        money = ledger.append(self.repo, {"kind": "rule", "what": "Money, never number", "why": "rounding",
                                          "who": "you", "origin": "user", "source": {"quote": "q"},
                                          "scope": {"paths": ["src/payments/**"]}, "breaks": None})["id"]
        ledger.add_strike(self.repo, money, "restated")
        self.assertEqual(pre(self.repo, "Edit", file_path=str(self.repo / "src/payments/a.ts")), {})

    def test_dead_end_is_not_a_violation_until_confirmed(self):
        run(self.repo, ["learn"], {"lesson": "Use npm test; pnpm isn't set up", "why": "pnpm test failed",
                                   "stem": "pnpm test", "fix": "npm test"})
        did = [s for s in ledger.state(self.repo).values() if s["kind"] == "dead-end"][0]["id"]
        self.assertEqual(pre(self.repo, "Bash", command="pnpm test"), {})
        self.assertEqual(ledger.state(self.repo)[did]["strikes"], 0)
        ledger.add_strike(self.repo, did, "repeat-failure")
        out = pre(self.repo, "Bash", command="pnpm test -- --watch")
        self.assertEqual(decision(out), "deny")
        self.assertIn("Instead: npm test", out["hookSpecificOutput"]["permissionDecisionReason"])


class WrittenRuleTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        (self.repo / "src" / "generated").mkdir(parents=True)
        (self.repo / "src" / "generated" / "api.ts").write_text("x")
        (self.repo / "CLAUDE.md").write_text("\n".join([
            "# Rules",
            "- Never edit files in `src/generated/`; they come from `npm run codegen`.",
            "- Don't commit directly to main.",
            "- Never run `npm publish` by hand, CI does it.",
            "- Never edit `src/nowhere/` (doesn't exist, not importable).",
            "- Don't use `git`.",
            "- Keep functions small.",
            "```",
            "never edit `src/generated/` (inside a code block: ignored)",
            "```",
        ]))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "rules")

    def tearDown(self):
        rm(self.repo)

    def test_imports_checkable_lines_once_with_blame(self):
        res = written.sync(self.repo)
        self.assertEqual(len(res["added"]), 3)
        st = ledger.state(self.repo)
        by_line = {s["source"]["line"]: s for s in st.values()}
        self.assertEqual(sorted(by_line), [2, 3, 4])
        gen = by_line[2]
        self.assertEqual((gen["origin"], gen["who"]), ("instruction-file", "Test"))
        self.assertEqual(gen["breaks"]["paths"], ["src/generated/**"])
        self.assertEqual(gen["why"], "they come from `npm run codegen`")
        self.assertEqual(by_line[3]["breaks"]["branch"], "main")
        self.assertIn("npm", by_line[4]["breaks"]["command"])
        self.assertEqual(written.sync(self.repo), {"added": [], "retired": [], "revived": []}, "idempotent")
        self.assertFalse(paths.rules_dir(self.repo).exists(), "imported rules are never re-rendered")

    def test_written_rule_first_break_confirms_second_blocks(self):
        written.sync(self.repo)
        target = str(self.repo / "src/generated/api.ts")
        self.assertIsNone(decision(pre(self.repo, "Edit", file_path=target)))
        out = pre(self.repo, "Edit", file_path=target, sid="s2")
        self.assertEqual(decision(out), "deny")
        self.assertIn("in CLAUDE.md:2", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_edited_line_retires_the_import(self):
        written.sync(self.repo)
        text = (self.repo / "CLAUDE.md").read_text().replace("- Don't commit directly to main.\n", "")
        (self.repo / "CLAUDE.md").write_text(text)
        res = written.sync(self.repo)
        self.assertEqual(len(res["retired"]), 1)
        live = [s["source"]["line"] for s in ledger.live(ledger.state(self.repo))]
        self.assertEqual(len(live), 2)

    def test_session_start_announces_imports(self):
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "SessionStart", "source": "startup"}
        out = json.loads(run_hook("session_start.py", ev, self.repo).stdout)
        self.assertIn("now enforces these lines", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("CLAUDE.md:2", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("now enforcing 3 written rule(s)", out["systemMessage"])


if __name__ == "__main__":
    unittest.main()
