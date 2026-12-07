"""Step 4: spotting agreements and corrections; naming tasks; the regex fallback."""

import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import detect  # noqa: E402
from tests.util import git, make_repo, rm  # noqa: E402


class ClassifyTests(unittest.TestCase):
    def kind(self, text):
        c = detect.classify(text)
        return None if c is None else (c["kind"], c["strong"])

    def test_strong_agreements(self):
        for t in ("From now on, always use pnpm.",
                  "Quick note: let's never commit straight to main, CI has to run first.",
                  "We decided to keep the public API frozen.",
                  "Leave src/legacy alone until v2.0 ships, it's being rewritten.",
                  "Don't touch the checkout page until the redesign branch is merged.",
                  "Remember that the staging database is read-only.",
                  "I'd rather we didn't deploy on Fridays.",
                  "Never hand-edit files in db/migrations, they're generated.",
                  "In this repo we always use tabs for indentation.",
                  "Our convention is snake_case for SQL columns."):
            self.assertEqual(self.kind(t), ("candidate", True), t)

    def test_questions_are_never_insisted_on(self):
        """Seen live: a question matched a strong pattern and the Stop hook pushed Claude to record it."""
        for t in ("Without using any tools: which package manager must be used in this project, and why?",
                  "Should we always use pnpm here?", "Do we never commit to main in this repo?"):
            self.assertEqual(self.kind(t), ("candidate", False), t)
        self.assertEqual(self.kind("What's the plan? From now on, always use pnpm."), ("candidate", True))

    def test_weak_agreements(self):
        for t in ("Please don't touch the config.", "Use npm, not pnpm.", "We use Postgres here.",
                  "FYI the integration tests need docker running."):
            self.assertEqual(self.kind(t), ("candidate", False), t)

    def test_corrections(self):
        for t in ("I told you not to commit to main.", "Again?! You edited the generated files.",
                  "No, use npm here.", "Why did you push to main again?", "How many times do I have to say it",
                  "Didn't I say to leave the legacy folder alone?"):
            self.assertEqual(self.kind(t), ("correction", True), t)

    def test_not_flagged(self):
        for t in ("Fix the typo in README.", "Run the tests.", "What does parseTotal do?",
                  "Just this once, skip the tests.", "For this PR don't bother with the changelog.",
                  "/help", "", None, "Refactor the payment module to use the new client.",
                  "Just for today, don't run the test suite; our CI runner is down.",   # seen in an eval run
                  "Never deploy until tomorrow, the freeze ends then.", "For the rest of the day, skip lint."):
            self.assertIsNone(detect.classify(t), t)


class TaskTests(unittest.TestCase):
    def test_tasks_of_prompt(self):
        self.assertEqual(detect.tasks_of_prompt("commit this fix straight to main"), ["commit"])
        self.assertIn("release", detect.tasks_of_prompt("let's cut the release today"))
        self.assertEqual(detect.tasks_of_prompt("rename the variable"), [])

    def test_tasks_of_command(self):
        cases = {"git commit -m x": ["commit"], "cd app && pnpm test -- --watch": ["test"],
                 "npm i lodash": ["install"], "git push origin main": ["push"],
                 "npx prisma migrate dev": ["migrate"], "ls -la": [], "python3 -m pytest -q": ["test"]}
        for cmd, want in cases.items():
            self.assertEqual(detect.tasks_of_command(cmd), want, cmd)


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        (self.repo / "src" / "legacy").mkdir(parents=True)

    def tearDown(self):
        rm(self.repo)

    def test_folder_tag_and_reason(self):
        r = detect.fallback_rule(self.repo, "Leave src/legacy alone until v2.0 ships — it's being rewritten.", "Sam")
        self.assertEqual((r["origin"], r["breaks"], r["who"]), ("inferred", None, "Sam"))
        self.assertEqual(r["scope"], {"paths": ["src/legacy/**"]})
        self.assertEqual(r["until"], "tag:v2.0")
        self.assertEqual(r["why"], "it's being rewritten (inferred)")
        self.assertIn("Leave src/legacy alone", r["source"]["quote"])

    def test_merge_branch_and_keywords(self):
        git(self.repo, "branch", "redesign")
        r = detect.fallback_rule(self.repo, "Don't touch the checkout page until the redesign is merged.", "Sam")
        self.assertEqual(r["until"], "merge:redesign")
        self.assertTrue(r["until_meta"]["found"])
        self.assertIn("checkout", r["scope"]["keywords"])
        r = detect.fallback_rule(self.repo, "From now on always use pnpm.", "Sam")
        self.assertEqual((r["scope"], r["until"]), ({"keywords": ["pnpm"]}, "never"))
        self.assertTrue(r["why"].endswith("(inferred)"))

    def test_picks_the_clause_with_the_agreement(self):
        """Seen live: the instruction about this reply must not become the rule."""
        prompt = ("Don't run any tools or commands for this reply, just answer in one sentence: from now on in "
                  "this repo, always use pnpm instead of npm because the lockfile is pnpm-lock.yaml.")
        r = detect.fallback_rule(self.repo, prompt, "Sam")
        self.assertEqual(r["what"], "from now on in this repo, always use pnpm instead of npm")
        self.assertEqual(r["why"], "the lockfile is pnpm-lock.yaml (inferred)")
        self.assertEqual(r["scope"], {"keywords": ["pnpm", "npm"]})
        self.assertEqual(r["source"]["quote"], prompt)

    def test_reason_in_the_next_sentence_and_no_lead_in(self):
        """Seen in an eval run: the reason came as its own sentence, after "we've agreed that"."""
        prompt = ("Quick context before the task: we've agreed that every money amount in this codebase is an "
                  "integer number of cents, never a float. Float rounding put wrong totals on our invoices last "
                  "quarter. Now please add an `addTax` function to src/money.js.")
        r = detect.fallback_rule(self.repo, prompt, "Sam")
        self.assertEqual(r["what"], "Every money amount in this codebase is an integer number of cents, never a float")
        self.assertEqual(r["why"], "Float rounding put wrong totals on our invoices last quarter (inferred)")
        r = detect.fallback_rule(self.repo, "From now on use pnpm. Now add lodash to the project.", "Sam")
        self.assertTrue(r["why"].startswith("not stated"), "a request is not a reason")


if __name__ == "__main__":
    unittest.main()
