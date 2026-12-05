"""Step 8 (Job 4): learn from what went wrong, through the real hooks."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import failures, ledger, paths  # noqa: E402
from tests.test_enforce import decision, pre  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import Fake, make_repo, rm  # noqa: E402


def fail(repo, command, error, sid="s1"):
    ev = {"session_id": sid, "cwd": str(repo), "hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
          "tool_input": {"command": command}, "error": "Exit code 1\n" + error}
    p = run_hook("post_tool_failure.py", ev, repo)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout else {}


def ok(repo, command, sid="s1"):
    ev = {"session_id": sid, "cwd": str(repo), "hook_event_name": "PostToolUse", "tool_name": "Bash",
          "tool_input": {"command": command}, "tool_response": {"stdout": "ok", "stderr": ""}}
    p = run_hook("post_tool.py", ev, repo)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout else {}


def lessons(repo, status="live"):
    return [s for s in ledger.state(repo).values() if s["kind"] == "dead-end" and s["status"] == status]


PNPM_ERR = "ERR_PNPM_NO_LOCKFILE  This repo uses npm (package-lock.json); pnpm is not supported"


class StemTests(unittest.TestCase):
    def test_stems(self):
        cases = {"pnpm test -- --watch": "pnpm test", "npm run test:unit": "npm run test:unit",
                 "python3 -m pytest -q": "python3 -m pytest", "pytest tests/a.py": "pytest",
                 "go test ./...": "go test", "cargo build --release": "cargo build", "npx jest": "npx jest"}
        for seg, want in cases.items():
            self.assertEqual(failures.stem(seg), want, seg)

    def test_main_segment(self):
        self.assertEqual(failures.main_segment("cd app && pnpm test -- --watch"), "pnpm test -- --watch")
        self.assertEqual(failures.main_segment("ls && cat x"), None)
        self.assertEqual(failures.main_segment("FOO=1 npm run build && echo done"), "npm run build")


class LearnTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_failure_then_fix_becomes_a_lesson_in_always_md(self):
        self.assertEqual(fail(self.repo, "pnpm test", PNPM_ERR), {})
        out = ok(self.repo, "npm test")
        self.assertIn("learned from the failure", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("use `npm test`, not `pnpm test`", out["systemMessage"])
        (lesson,) = lessons(self.repo)
        self.assertEqual(lesson["what"], "Use `npm test`, not `pnpm test`, for tests")
        self.assertIn("pnpm is not supported", lesson["why"])
        self.assertEqual((lesson["stem"], lesson["source"]["fix"]), ("pnpm test", "npm test"))
        always = (paths.rules_dir(self.repo) / "always.md").read_text()
        self.assertIn("## How this project really works", always)
        self.assertIn("instead: npm test", always)

    def test_missing_command_gets_a_real_reason(self):
        """Seen live: `pnpm test` with pnpm not installed arrives as just 'Exit code 127'."""
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "PostToolUseFailure",
              "tool_name": "Bash", "tool_input": {"command": "pnpm test"}, "error": "Exit code 127"}
        run_hook("post_tool_failure.py", ev, self.repo)
        ok(self.repo, "npm test")
        (lesson,) = lessons(self.repo)
        self.assertIn("`pnpm` isn't installed or isn't on PATH (exit 127)", lesson["why"])

    def test_retry_of_the_same_command_is_not_a_lesson(self):
        fail(self.repo, "npm test", "1 test failed")
        self.assertEqual(ok(self.repo, "npm test -- --runInBand"), {})
        self.assertEqual(lessons(self.repo), [])

    def test_exploring_and_unlearnable_commands_are_ignored(self):
        for cmd, err in (("ls missing", "No such file"), ("grep -r foo .", ""), ("git commit -m x", "nothing to commit"),
                         ("twice add", "`why` is required")):
            self.assertEqual(fail(self.repo, cmd, err), {}, cmd)
        self.assertEqual(ok(self.repo, "ls src"), {})
        self.assertFalse(paths.ledger_path(self.repo).exists())

    def test_different_task_doesnt_pair(self):
        fail(self.repo, "pnpm test", PNPM_ERR)
        self.assertEqual(ok(self.repo, "npm run build"), {})
        self.assertEqual(lessons(self.repo), [])

    def test_repeat_failure_confirms_then_blocks_with_the_fix(self):
        fail(self.repo, "pnpm test", PNPM_ERR)
        ok(self.repo, "npm test")
        (lesson,) = lessons(self.repo)
        self.assertIsNone(decision(pre(self.repo, "Bash", sid="s2", command="pnpm test")),
                          "a lesson isn't a block until confirmed")
        out = fail(self.repo, "pnpm test", PNPM_ERR, sid="s2")
        self.assertIn("now confirmed", out["hookSpecificOutput"]["additionalContext"])
        denied = pre(self.repo, "Bash", sid="s3", command="cd . && pnpm test -- --watch")
        self.assertEqual(decision(denied), "deny")
        reason = denied["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("Instead: npm test", reason)
        self.assertIn("Learned: ", reason)
        self.assertIn("when `pnpm test` failed", reason)

    def test_lesson_retires_when_the_command_works_again(self):
        fail(self.repo, "pnpm test", PNPM_ERR)
        ok(self.repo, "npm test")
        out = ok(self.repo, "pnpm test", sid="s2")
        self.assertIn("works now", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(lessons(self.repo), [])
        self.assertEqual(len(lessons(self.repo, "retired")), 1)

    def test_keeps_failing_across_sessions_becomes_a_lesson_then_a_fix_replaces_it(self):
        self.assertEqual(fail(self.repo, "make build", "make: *** No rule to make target 'build'", sid="a"), {})
        out = fail(self.repo, "make build", "make: *** No rule to make target 'build'", sid="b")
        self.assertIn("failed in 2 sessions", out["hookSpecificOutput"]["additionalContext"])
        (lesson,) = lessons(self.repo)
        self.assertEqual(lesson["what"], "`make build` keeps failing in this project")
        self.assertFalse(ledger.can_block(lesson), "no fix known: never blocks")
        fail(self.repo, "make build", "No rule to make target 'build'", sid="c")
        ok(self.repo, "npm run build", sid="c")
        (better,) = lessons(self.repo)
        self.assertEqual(better["source"]["fix"], "npm run build")
        self.assertEqual(len(lessons(self.repo, "superseded")), 1)

    def test_secrets_in_errors_and_commands_are_never_kept(self):
        cmd = "API_TOKEN={} npm test".format(Fake.github)
        fail(self.repo, "pnpm test --token " + Fake.github, "auth failed for " + Fake.github)
        ok(self.repo, cmd)
        for f in list(paths.state_dir(self.repo).iterdir()) + [paths.ledger_path(self.repo)]:
            if f.is_file():
                self.assertNotIn(Fake.github, f.read_text(), f.name)


if __name__ == "__main__":
    unittest.main()
