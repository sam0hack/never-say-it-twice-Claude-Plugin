"""Step 2: `until` evaluators, on real temporary git repos (no network)."""

import datetime
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import expiry  # noqa: E402
from tests.util import git, make_dir, make_repo, rm  # noqa: E402


def rule(until, meta=None):
    r = {"until": until}
    if meta is not None:
        r["until_meta"] = meta
    return r


class TagAndMerge(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_tag(self):
        self.assertIsNone(expiry.check(self.repo, rule("tag:v1.2.0")))
        git(self.repo, "tag", "v1.2.0")
        self.assertEqual(expiry.check(self.repo, rule("tag:v1.2.0")), ("retire", "tag v1.2.0 exists"))

    def _branch_with_commit(self, name):
        git(self.repo, "checkout", "-q", "-b", name)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "work on " + name)
        git(self.repo, "checkout", "-q", "main")

    def test_fast_forward_merge(self):
        self._branch_with_commit("redesign")
        meta = expiry.merge_meta(self.repo, "redesign")
        self.assertEqual((meta["found"], meta["was_ancestor"]), (True, False))
        self.assertIsNone(expiry.check(self.repo, rule("merge:redesign", meta)))
        git(self.repo, "merge", "-q", "--ff-only", "redesign")
        self.assertEqual(expiry.check(self.repo, rule("merge:redesign", meta)),
                         ("retire", "branch redesign is merged into main"))

    def test_merge_commit(self):
        self._branch_with_commit("feature/x")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "main moves on")
        meta = expiry.merge_meta(self.repo, "feature/x")
        self.assertIsNone(expiry.check(self.repo, rule("merge:feature/x", meta)))
        git(self.repo, "merge", "-q", "--no-ff", "-m", "merge", "feature/x")
        self.assertEqual(expiry.check(self.repo, rule("merge:feature/x", meta))[0], "retire")

    def test_empty_branch_is_not_mistaken_for_merged(self):
        git(self.repo, "branch", "redesign")                     # no commits of its own yet
        meta = expiry.merge_meta(self.repo, "redesign")
        self.assertTrue(meta["was_ancestor"])
        self.assertIsNone(expiry.check(self.repo, rule("merge:redesign", meta)))
        self._branch_with_commit_on_existing("redesign")
        self.assertIsNone(expiry.check(self.repo, rule("merge:redesign", meta)))
        git(self.repo, "merge", "-q", "--ff-only", "redesign")
        self.assertEqual(expiry.check(self.repo, rule("merge:redesign", meta))[0], "retire")

    def _branch_with_commit_on_existing(self, name):
        git(self.repo, "checkout", "-q", name)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "real work")
        git(self.repo, "checkout", "-q", "main")

    def test_missing_branch_goes_stale_not_retired(self):
        self.assertIsNone(expiry.check(self.repo, rule("merge:nope", {"found": False})),
                          "a branch that doesn't exist yet is waited for, not staled")
        self._branch_with_commit("gone")
        meta = expiry.merge_meta(self.repo, "gone")
        git(self.repo, "branch", "-q", "-D", "gone")
        verdict = expiry.check(self.repo, rule("merge:gone", meta))
        self.assertEqual(verdict[0], "stale")
        self.assertIn("gone", verdict[1])

    def test_master_default_branch(self):
        repo = make_repo(branch="master")
        try:
            git(repo, "checkout", "-q", "-b", "fix")
            git(repo, "commit", "-q", "--allow-empty", "-m", "fix")
            git(repo, "checkout", "-q", "master")
            meta = expiry.merge_meta(repo, "fix")
            git(repo, "merge", "-q", "--ff-only", "fix")
            self.assertEqual(expiry.check(repo, rule("merge:fix", meta)),
                             ("retire", "branch fix is merged into master"))
        finally:
            rm(repo)


class DateFileAndNoGit(unittest.TestCase):
    def setUp(self):
        self.dir = make_dir()

    def tearDown(self):
        rm(self.dir)

    def test_date(self):
        day = datetime.date(2026, 12, 9)
        self.assertIsNone(expiry.check(self.dir, rule("date:2026-12-09"), today=day), "inclusive")
        self.assertEqual(expiry.check(self.dir, rule("date:2026-12-09"), today=day + datetime.timedelta(1))[0],
                         "retire")
        self.assertEqual(expiry.check(self.dir, rule("date:next week"))[0], "stale")

    def test_file(self):
        (self.dir / "legacy.cfg").write_text("x")
        self.assertIsNone(expiry.check(self.dir, rule("file:legacy.cfg:missing")))
        self.assertIsNone(expiry.check(self.dir, rule("file:new.cfg:exists")))
        (self.dir / "legacy.cfg").unlink()
        (self.dir / "new.cfg").write_text("x")
        self.assertEqual(expiry.check(self.dir, rule("file:legacy.cfg:missing"))[0], "retire")
        self.assertEqual(expiry.check(self.dir, rule("file:new.cfg:exists"))[0], "retire")
        self.assertEqual(expiry.check(self.dir, rule("file:new.cfg"))[0], "stale")

    def test_never_and_junk(self):
        for u in ("never", "", None, 5):
            self.assertIsNone(expiry.check(self.dir, rule(u)))
        self.assertEqual(expiry.check(self.dir, rule("when pigs fly"))[0], "stale")

    def test_not_a_git_repo_never_expires_on_git_conditions(self):
        self.assertIsNone(expiry.check(self.dir, rule("tag:v1")))
        self.assertIsNone(expiry.check(self.dir, rule("merge:main", {})))


if __name__ == "__main__":
    unittest.main()
