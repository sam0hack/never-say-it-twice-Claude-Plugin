"""Step 4: the capture loop through the real hooks (event JSON on stdin)."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import ledger, paths, session  # noqa: E402
from tests.test_cli import COMMIT, run  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import Fake, git, make_repo, rm  # noqa: E402


def prompt_event(repo, text, sid="s1"):
    return {"session_id": sid, "cwd": str(repo), "hook_event_name": "UserPromptSubmit", "prompt": text}


def stop_event(repo, sid="s1", active=False):
    return {"session_id": sid, "cwd": str(repo), "hook_event_name": "Stop", "stop_hook_active": active,
            "last_assistant_message": "done"}


def context(p):
    return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout else ""


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")

    def tearDown(self):
        rm(self.repo)

    def test_ordinary_prompt_in_fresh_project_does_nothing(self):
        p = run_hook("user_prompt.py", prompt_event(self.repo, "fix the typo in README"), self.repo)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.assertEqual(sorted(x.name for x in self.repo.iterdir()), [".git"])

    def test_agreement_is_nudged_and_pending(self):
        p = run_hook("user_prompt.py", prompt_event(self.repo, "From now on, always use pnpm here."), self.repo)
        self.assertIn("twice add", context(p))
        pend = session.pending(self.repo, "s1")
        self.assertEqual((pend["kind"], pend["strong"]), ("candidate", True))

    def test_secret_in_prompt_is_flagged_and_not_stored(self):
        text = "Remember that the staging DB password is {}.".format(Fake.password)
        p = run_hook("user_prompt.py", prompt_event(self.repo, text), self.repo)
        self.assertIn("contains a secret", context(p))
        for f in paths.state_dir(self.repo).iterdir():
            self.assertNotIn(Fake.password, f.read_text(), f.name)

    def test_recall_once_per_session_with_provenance(self):
        session.record_call(self.repo, "s0")
        run(self.repo, ["add"], COMMIT)
        rid = ledger.read_all(self.repo)[0]["id"]
        p = run_hook("user_prompt.py", prompt_event(self.repo, "commit this fix straight to main, no PR needed"),
                     self.repo)
        ctx = context(p)
        for bit in (rid, "CI has to run", "Sam Example", "kept rules that apply"):
            self.assertIn(bit, ctx)
        again = run_hook("user_prompt.py", prompt_event(self.repo, "ok now commit the other file"), self.repo)
        self.assertNotIn(rid, context(again), "shown once per session")
        other = run_hook("user_prompt.py", prompt_event(self.repo, "commit it", sid="s2"), self.repo)
        self.assertIn(rid, context(other), "a new session sees it again")
        unrelated = run_hook("user_prompt.py", prompt_event(self.repo, "rename parseTotal", sid="s3"), self.repo)
        self.assertNotIn(rid, context(unrelated))

    def test_correction_lists_the_rule_shown_earlier(self):
        session.record_call(self.repo, "s0")
        run(self.repo, ["add"], COMMIT)
        rid = ledger.read_all(self.repo)[0]["id"]
        run_hook("user_prompt.py", prompt_event(self.repo, "commit the fix"), self.repo)
        p = run_hook("user_prompt.py", prompt_event(self.repo, "I told you, not on main!"), self.repo)
        ctx = context(p)
        self.assertIn("correcting you", ctx)
        self.assertIn(rid, ctx)


class StopTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")
        (self.repo / "src" / "legacy").mkdir(parents=True)

    def tearDown(self):
        rm(self.repo)

    def say(self, text, sid="s1"):
        run_hook("user_prompt.py", prompt_event(self.repo, text, sid), self.repo)

    def stop(self, sid="s1", active=False):
        p = run_hook("stop.py", stop_event(self.repo, sid, active), self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else {}

    def test_nothing_pending_nothing_said(self):
        self.assertEqual(self.stop(), {})

    def test_asks_once_then_keeps_an_inferred_rule(self):
        self.say("Leave src/legacy alone until v2.0 ships — it's being rewritten.")
        first = self.stop()
        self.assertEqual(first["decision"], "block")
        self.assertIn("twice add", first["reason"])
        second = self.stop(active=True)
        self.assertIn("guessed rule", second["systemMessage"])
        (rec,) = ledger.read_all(self.repo)
        self.assertEqual((rec["origin"], rec["breaks"], rec["until"], rec["scope"]),
                         ("inferred", None, "tag:v2.0", {"paths": ["src/legacy/**"]}))
        self.assertEqual(rec["source"]["session"], "s1")
        self.assertEqual(self.stop(), {}, "pending cleared")

    def test_claude_acting_clears_the_backstop(self):
        self.say("From now on, always use pnpm here.")
        session.record_call(self.repo, "s1")
        code, _, _ = run(self.repo, ["skip", "they", "were", "asking", "a", "question"])
        self.assertEqual(code, 0)
        self.assertEqual(self.stop(), {})
        skip = ledger.read_all(self.repo)[0]
        self.assertEqual(skip["kind"], "skip")
        self.assertIn("pnpm", skip["candidate"])

    def test_add_without_quote_uses_the_spotted_words(self):
        self.say("From now on, never commit straight to main; CI has to run first.")
        session.record_call(self.repo, "s1")
        data = dict(COMMIT)
        data.pop("quote")
        self.assertEqual(run(self.repo, ["add"], data)[0], 0)
        self.assertIn("never commit straight to main", ledger.read_all(self.repo)[0]["source"]["quote"])
        self.assertEqual(self.stop(), {}, "recording resolved the pending candidate")

    def test_weak_candidate_is_never_insisted_on(self):
        self.say("Use npm, not pnpm.")
        self.assertEqual(self.stop(), {})
        self.assertFalse(paths.ledger_path(self.repo).exists())

    def test_fallback_skips_when_a_similar_rule_exists(self):
        session.record_call(self.repo, "s0")
        run(self.repo, ["add"], {"what": "Always use pnpm", "why": "lockfile", "quote": "use pnpm",
                                 "always": True})
        self.say("From now on, always use pnpm.")
        self.stop()
        self.stop(active=True)
        self.assertEqual(len(ledger.read_all(self.repo)), 1)


if __name__ == "__main__":
    unittest.main()
