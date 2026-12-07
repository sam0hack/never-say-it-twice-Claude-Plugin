"""Step 11: `twice enforce` backs a confirmed rule with a git hook. It prints; it installs nothing.

The generated hooks are installed in real temp repos here and run by git itself.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import checks, ledger  # noqa: E402
from lib.owncmd import is_own_command  # noqa: E402
from lib.scope import glob_match  # noqa: E402
from tests.test_cli import COMMIT, run  # noqa: E402
from tests.util import _GIT_ENV, git, make_repo, rm  # noqa: E402

FORCE = {"what": "Never force-push", "why": "a force-push wiped a teammate's commits in October",
         "quote": "never force-push, it wiped Ana's commits", "scope": {"tasks": ["push"]},
         "breaks": {"tools": ["Bash"], "command": r"\bgit\s+push\b.*\s(--force(-with-lease)?|-f)\b"},
         "until": "never"}
LEGACY = {"what": "Don't touch src/legacy; it's being rewritten", "why": "the rewrite replaces it in v2",
          "quote": "don't touch src/legacy, it's being rewritten", "scope": {"paths": ["src/legacy/**"]},
          "breaks": {"tools": ["Edit", "Write"], "paths": ["src/legacy/**"]}, "until": "never"}
NO_COMMITS = {"what": "Don't commit for me; I commit myself", "why": "I review every diff before it lands",
              "quote": "don't commit for me, I review every diff first", "scope": {"tasks": ["commit"]},
              "breaks": {"tools": ["Bash"], "command": r"\bgit\s+commit\b"}, "until": "never"}


def sh(repo, *args):
    return subprocess.run(list(args), cwd=str(repo), env=_GIT_ENV, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)


class EnforceCommandTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        (self.repo / "src" / "legacy").mkdir(parents=True)
        (self.repo / "src" / "legacy" / "old.py").write_text("x = 1\n")
        (self.repo / "src" / "app.py").write_text("y = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "code")
        self.ids = {}
        for name, rec in (("commit", COMMIT), ("force", FORCE), ("legacy", LEGACY), ("nocommit", NO_COMMITS)):
            code, out, err = run(self.repo, ["add"], rec)
            self.assertEqual(code, 0, err)
            self.ids[name] = ledger.read_all(self.repo)[-1]["id"]

    def tearDown(self):
        rm(self.repo)

    def confirm(self, *names):
        for n in names:
            code, out, err = run(self.repo, ["confirm", self.ids[n]])
            self.assertEqual(code, 0, err)
            self.assertEqual(ledger.state(self.repo)[self.ids[n]]["enforce"], "block", n)

    def install(self, hook, argv=()):
        code, out, err = run(self.repo, ["enforce"] + list(argv) + ["--hook", hook])
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("#!/bin/sh\n"), out)
        self.assertIn("Nothing was installed", err)
        self.assertFalse((self.repo / ".git" / "hooks" / hook).exists(), "twice installs nothing")
        self.assertEqual(sh(self.repo, "sh", "-n", "-c", out).returncode, 0, out)
        f = self.repo / ".git" / "hooks" / hook
        f.write_text(out)
        f.chmod(0o755)
        return out, err

    def test_unconfirmed_rules_get_no_check(self):
        code, out, err = run(self.repo, ["enforce", self.ids["commit"]])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("isn't confirmed yet", err)
        code, out, err = run(self.repo, ["enforce"])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no confirmed rule fits", err)

    def test_rules_about_what_claude_runs_are_left_out(self):
        self.confirm("nocommit", "commit")
        code, out, err = run(self.repo, ["enforce", self.ids["nocommit"]])
        self.assertEqual(code, 1)
        self.assertIn("would stop you too", err)
        code, out, err = run(self.repo, ["enforce"])
        self.assertEqual(code, 0, err)
        self.assertIn("left out {}".format(self.ids["nocommit"]), err)
        self.assertIn("also fits a pre-push hook: twice enforce --hook pre-push", err)
        plan, why = checks.plan({"id": "d-1", "status": "live", "enforce": "block",
                                 "breaks": {"tools": ["Bash"], "command": r"(?<![\w./-])pnpm\s+test(?![\w-])"}})
        self.assertEqual(plan, [])
        self.assertIn("no git hook can see", why)

    def test_pre_commit_blocks_main_and_the_protected_folder(self):
        self.confirm("commit", "legacy")
        out, _ = self.install("pre-commit")
        self.assertIn(self.ids["commit"], out)
        (self.repo / "src" / "app.py").write_text("y = 2\n")
        git(self.repo, "add", "-A")
        p = sh(self.repo, "git", "commit", "-q", "-m", "on main")
        self.assertNotEqual(p.returncode, 0)
        err = p.stderr.decode()
        self.assertIn("twice: blocked by {}: Never commit straight to main".format(self.ids["commit"]), err)
        self.assertIn("why: CI has to run before anything lands", err)
        git(self.repo, "checkout", "-q", "-b", "feature")
        git(self.repo, "commit", "-q", "-m", "on a branch")  # app.py: allowed
        (self.repo / "src" / "legacy" / "old.py").write_text("x = 2\n")
        git(self.repo, "add", "-A")
        p = sh(self.repo, "git", "commit", "-q", "-m", "touch legacy")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed: src/legacy/old.py", p.stderr.decode())
        self.assertEqual(sh(self.repo, "git", "commit", "-q", "--no-verify", "-m", "skip once").returncode, 0)

    def test_pre_push_blocks_main_and_force_pushes(self):
        self.confirm("commit", "force")
        remote = Path(tempfile.mkdtemp(prefix="twice-remote-"))
        try:
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, env=_GIT_ENV)
            git(self.repo, "remote", "add", "origin", str(remote))
            git(self.repo, "push", "-q", "origin", "main")  # before the hook: the remote has main
            out, err = self.install("pre-push")
            self.assertIn(self.ids["force"], out)
            git(self.repo, "checkout", "-q", "-b", "feature")
            git(self.repo, "commit", "-q", "--allow-empty", "--no-verify", "-m", "work")
            self.assertEqual(sh(self.repo, "git", "push", "-q", "origin", "feature").returncode, 0)
            p = sh(self.repo, "git", "push", "-q", "origin", "feature:main")
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("(this push goes to main)", p.stderr.decode())
            git(self.repo, "commit", "-q", "--amend", "--allow-empty", "--no-verify", "-m", "reworded")
            p = sh(self.repo, "git", "push", "-q", "--force", "origin", "feature")
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("blocked by {}: Never force-push".format(self.ids["force"]), p.stderr.decode())
            git(self.repo, "commit", "-q", "--allow-empty", "--no-verify", "-m", "more")
            self.assertEqual(sh(self.repo, "git", "push", "-q", "--force", "origin", "feature").returncode, 1)
            git(self.repo, "reset", "-q", "--hard", "origin/feature")
            git(self.repo, "commit", "-q", "--allow-empty", "--no-verify", "-m", "fast-forward")
            self.assertEqual(sh(self.repo, "git", "push", "-q", "origin", "feature").returncode, 0)
        finally:
            rm(remote)

    def test_why_names_the_check_and_the_guard_allows_enforce(self):
        self.confirm("commit")
        code, out, err = run(self.repo, ["why", self.ids["commit"]])
        self.assertIn("check:   `twice enforce {}` prints a git pre-commit and pre-push hook".format(
            self.ids["commit"]), out)
        for cmd in ("twice enforce", "twice enforce r-1 --hook pre-push"):
            self.assertTrue(is_own_command(cmd), cmd)
        self.assertFalse(is_own_command("twice enforce > .git/hooks/pre-commit"), "installing asks the user")


class ScriptTests(unittest.TestCase):
    def test_glob_ere_matches_like_twice_globs(self):
        patterns = ["src/legacy/**", "src/legacy", "src/legacy/", "*.lock", "src/**/*.gen.ts",
                    "migrations/0001_*.sql", "src/{api,web}/*.js", "docs/a.md", "**/fixtures/**"]
        files = ["src/legacy/a.py", "src/legacy", "src/legacy2/a.py", "yarn.lock", "web/pnpm.lock",
                 "src/x/y/z.gen.ts", "src/z.gen.ts", "migrations/0001_init.sql", "migrations/0002_x.sql",
                 "src/api/u.js", "src/web/u.js", "src/api/v/u.js", "docs/a.md", "docs/a+md",
                 "test/fixtures/a.json", "fixtures/b"]
        for p in patterns:
            rx = re.compile(checks.glob_ere(p))
            for f in files:
                self.assertEqual(bool(rx.search(f)), glob_match(f, p), (p, f))
        p = subprocess.run(["grep", "-E", checks.glob_ere("src/{api,web}/*.js")], input=b"src/api/u.js\nsrc/x.js\n",
                           stdout=subprocess.PIPE)
        self.assertEqual(p.stdout, b"src/api/u.js\n", "the same regex works in grep -E")

    def test_text_from_the_rule_is_never_run_by_the_shell(self):
        rule = {"id": "r-1", "status": "live", "enforce": "block",
                "what": "Don't run `rm -rf $HOME` or \"$(id)\"; it's 'bad'", "why": "$(touch pwned) `id` it's",
                "breaks": {"tools": ["Bash"], "command": r"\bgit\s+commit\b", "branch": "release/*"}}
        text = checks.script("pre-commit", [(rule, "commit-branch")], "2026-12-07")
        d = Path(tempfile.mkdtemp(prefix="twice-sh-"))
        try:
            p = subprocess.run(["sh", "-c", text.replace('$(git symbolic-ref --short -q HEAD)', "release/1.2")],
                               cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(p.returncode, 1)
            self.assertIn("Don't run `rm -rf $HOME` or \"$(id)\"; it's 'bad'", p.stderr.decode())
            self.assertIn("why: $(touch pwned) `id` it's", p.stderr.decode())
            self.assertFalse((d / "pwned").exists())
        finally:
            rm(d)


if __name__ == "__main__":
    unittest.main()
