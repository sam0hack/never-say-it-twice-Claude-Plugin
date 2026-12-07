"""Step 2: where a rule applies (scope) vs what breaks it (breaks)."""

import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import breaks, scope  # noqa: E402
from lib.scope import glob_match  # noqa: E402


class GlobTests(unittest.TestCase):
    def test_globs(self):
        yes = [("src/payments/a.ts", "src/payments/**"), ("src/payments/x/y.ts", "src/payments/**"),
               ("src/a.test.ts", "**/*.test.ts"), ("a.test.ts", "**/*.test.ts"),
               ("src/legacy/old.js", "src/legacy"), ("src/legacy/old.js", "src/legacy/"),
               ("docs/guide.md", "*.md"), ("src/App.tsx", "src/**/*.{ts,tsx}"),
               ("./src/payments/a.ts", "src/payments/**"), (".github/workflows/ci.yml", ".github/**")]
        no = [("src/paymentsX/a.ts", "src/payments/**"), ("src/auth/a.ts", "src/payments/**"),
              ("src/legacy-new/a.js", "src/legacy"), ("src/App.css", "src/**/*.{ts,tsx}"),
              ("src/a/b.ts", "src/*.ts")]
        for p, g in yes:
            self.assertTrue(glob_match(p, g), (p, g))
        for p, g in no:
            self.assertFalse(glob_match(p, g), (p, g))

    def test_rel_path(self):
        root = Path("/tmp/proj")
        self.assertEqual(scope.rel_path(root, "/tmp/proj/src/a.ts"), "src/a.ts")
        self.assertEqual(scope.rel_path(root, "src/a.ts"), "src/a.ts")
        self.assertEqual(scope.rel_path(root, "/elsewhere/x"), "/elsewhere/x")


class ScopeTests(unittest.TestCase):
    payments = {"scope": {"paths": ["src/payments/**"]}}
    release = {"scope": {"tasks": ["release"], "keywords": ["release", "changelog"]}}
    migration = {"scope": {"keywords": ["migration"]}}

    def test_path_scope(self):
        self.assertIsNone(scope.matches(self.payments, {"paths": ["src/auth/login.ts"]}))
        self.assertEqual(scope.matches(self.payments, {"paths": ["src/payments/total.ts"]}),
                         "path src/payments/total.ts")

    def test_task_and_keyword_scope(self):
        self.assertIsNone(scope.matches(self.release, {"prompt": "fix the typo in README"}))
        self.assertEqual(scope.matches(self.release, {"prompt": "let's cut the Release today"}),
                         "keyword release")
        self.assertEqual(scope.matches(self.release, {"tasks": ["release"]}), "task release")
        self.assertEqual(scope.matches(self.migration, {"prompt": "run the migrations"}), "keyword migration")
        self.assertIsNone(scope.matches(self.migration, {"prompt": "the immigration form"}))

    def test_always_and_has_scope(self):
        self.assertEqual(scope.matches({"always": True}, {}), "always")
        self.assertFalse(scope.has_scope({"scope": {}}))
        self.assertTrue(scope.has_scope(self.payments))


class BreaksTests(unittest.TestCase):
    commit_on_main = {"breaks": {"tools": ["Bash"], "command": r"^git\s+(commit|push)\b", "branch": "main"}}
    legacy = {"breaks": {"paths": ["src/legacy/**"]}}

    def call(self, **kw):
        base = {"tool": "Bash", "paths": [], "command": None, "branch": "main"}
        base.update(kw)
        return base

    def test_commit_on_main(self):
        self.assertIsNotNone(breaks.broken_by(self.commit_on_main, self.call(command="git commit -m x")))
        self.assertIsNone(breaks.broken_by(self.commit_on_main, self.call(command="git commit -m x", branch="feat/a")))
        self.assertIsNone(breaks.broken_by(self.commit_on_main, self.call(command="git status")))
        self.assertIsNone(breaks.broken_by(self.commit_on_main, self.call(command="git commit", branch=None)),
                          "unknown branch must not block")

    def test_compound_and_env_prefixed_commands(self):
        for cmd in ("git add . && git commit -m 'x'", "cd app; git push origin main",
                    "FOO=1 git commit -am x", "npm test || git commit -m wip"):
            self.assertIsNotNone(breaks.broken_by(self.commit_on_main, self.call(command=cmd)), cmd)

    def test_file_paths(self):
        self.assertIsNotNone(breaks.broken_by(self.legacy, self.call(tool="Edit", paths=["src/legacy/a.js"])))
        self.assertIsNotNone(breaks.broken_by(self.legacy, self.call(tool="Write", paths=["src/legacy/new.js"])))
        self.assertIsNone(breaks.broken_by(self.legacy, self.call(tool="Read", paths=["src/legacy/a.js"])))
        self.assertIsNone(breaks.broken_by(self.legacy, self.call(tool="Edit", paths=["src/app.js"])))
        self.assertIsNone(breaks.broken_by(self.legacy, self.call(command="rm -rf src/legacy")),
                          "path-only breaks don't judge Bash")

    def test_branch_switches_inside_a_command(self):
        from lib.breaks import _UNKNOWN, branch_switch
        local = ["main", "dev"]
        for seg, to in [("git checkout -b fix", "fix"), ("git switch -c fix", "fix"), ("git switch --create=fix", "fix"),
                        ("git -C . checkout -B x", "x"), ("git checkout main", "main"), ("git switch dev", "dev"),
                        ("git checkout -- README.md", None), ("git checkout HEAD -- a", None),
                        ("git checkout README.md", None), ("git status", None), ("echo git checkout -b x", None),
                        ("git checkout -", _UNKNOWN), ("git switch --detach v1", _UNKNOWN)]:
            self.assertIs(branch_switch(seg, local), to, seg) if to in (None, _UNKNOWN) else \
                self.assertEqual(branch_switch(seg, local), to, seg)
        self.assertIsNone(branch_switch("git checkout main"), "not known to be a branch: maybe a file")
        rule = {"breaks": {"command": r"\bgit\s+(commit|push)\b", "branch": "main"}}
        for cmd, on, hit in [("git checkout -b f && git commit -am x", "main", False),
                             ("git commit -am x && git checkout -b f", "main", True),
                             ("git checkout main && git commit -am x", "dev", True),
                             ("git checkout - && git commit -am x", "dev", False),
                             ("git checkout dev; git checkout main; git push", "dev", True)]:
            call = {"tool": "Bash", "command": cmd, "branch": on, "local_branches": local}
            self.assertEqual(bool(breaks.broken_by(rule, call)), hit, cmd)

    def test_nothing_checkable_never_breaks(self):
        for rule in ({}, {"breaks": None}, {"breaks": {}}, {"breaks": {"tools": ["Bash"]}}):
            self.assertIsNone(breaks.broken_by(rule, self.call(command="git commit")))

    def test_bad_regex_is_taken_literally(self):
        rule = {"breaks": {"command": "rm -rf (oops"}}
        self.assertIsNotNone(breaks.broken_by(rule, self.call(command="rm -rf (oops")))
        self.assertIsNone(breaks.broken_by(rule, self.call(command="rm -rf build")))


if __name__ == "__main__":
    unittest.main()
