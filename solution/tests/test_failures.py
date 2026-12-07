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
                 "go test ./...": "go test", "cargo build --release": "cargo build", "npx jest": "npx jest",
                 "node --test test/": "node --test", "deno test -A": "deno test"}
        for seg, want in cases.items():
            self.assertEqual(failures.stem(seg), want, seg)

    def test_test_runners_are_tests(self):
        """Seen live: `pnpm test` failed, `node --test` worked, and no lesson was kept, because
        `node --test` counted as "run"."""
        for seg in ("node --test", "node --test test/", "deno test", "npx vitest run", "npx jest -i", "mocha",
                    "dotnet test", "./gradlew test", "mvn test", "tox -e py38", "uv run pytest -q",
                    "poetry run python -m pytest"):
            self.assertEqual(failures.learnable_task(seg), "test", seg)
        self.assertEqual(failures.learnable_task("node server.js"), "run")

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

    def test_sandbox_noise_own_commands_and_one_liners_are_not_lessons(self):
        """Seen in an eval run: a chained `python3 …/bin/twice list; ls .twice` failed, `node -e '…'`
        then worked, and the lesson's reason was the shell's unreadable ~/.bashrc."""
        fail(self.repo, "python3 /x/bin/twice list 2>&1 | head -20; python3 /x/bin/twice add --help",
             "/bin/bash: /h/.bashrc: Permission denied\nboom")
        ok(self.repo, "node -e 'console.log(1)'")
        self.assertEqual(lessons(self.repo), [])
        fail(self.repo, "pnpm test", "/bin/bash: /h/.bashrc: Permission denied\nERR_PNPM_NO_LOCKFILE no lockfile")
        ok(self.repo, "node -e 'require(\"./t\")'")
        self.assertEqual(lessons(self.repo), [], "a one-off inline script is no fix to keep")
        ok(self.repo, "npm test")
        (lesson,) = lessons(self.repo)
        self.assertIn("ERR_PNPM_NO_LOCKFILE", lesson["why"])
        self.assertNotIn("bashrc", lesson["why"])

    def test_retry_of_the_same_command_is_not_a_lesson(self):
        fail(self.repo, "npm test", "1 test failed")
        self.assertEqual(ok(self.repo, "npm test -- --runInBand"), {})
        self.assertEqual(lessons(self.repo), [])

    def test_exploring_and_unlearnable_commands_are_ignored(self):
        for cmd, err in (("ls missing", "No such file"), ("grep -r foo .", ""), ("git commit -m x", "nothing to commit"),
                         ("twice add", "`why` is required"),
                         ("node --input-type=module -e 'import x from \"./a.js\"'", "SyntaxError"),
                         ("python3 -c 'import yaml'", "ModuleNotFoundError")):
            self.assertEqual(fail(self.repo, cmd, err), {}, cmd)
        # Claude Code's own cwd bookkeeping failed (unwritable temp dir): says nothing about the command.
        noise = "1083 1069\n/bin/bash: line 1: /tmp/claude-x/tmp/claude-1000/cwd-52d0: Read-only file system"
        self.assertEqual(fail(self.repo, "pnpm test", noise), {})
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


def ran(repo, command, stdout, sid="s1", stderr=""):
    """A Bash call Claude Code reported as a success (PostToolUse), with this output."""
    ev = {"session_id": sid, "cwd": str(repo), "hook_event_name": "PostToolUse", "tool_name": "Bash",
          "tool_input": {"command": command}, "tool_response": {"stdout": stdout, "stderr": stderr}}
    p = run_hook("post_tool.py", ev, repo)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout else {}


class HiddenFailureTests(unittest.TestCase):
    """A pipe or a printed exit code hides a failure from Claude Code (45 of 62 build and test
    commands in our eval traces were piped into tail, head or grep)."""

    FAILING = {  # output of a failing run, as `<command> 2>&1 | tail` shows it
        "pnpm test": PNPM_ERR,
        "npm test": "> shop@1.0.0 test\n> node --test\nnpm error Lifecycle script `test` failed with error:",
        "npm run tset": 'npm error Missing script: "tset"',
        "yarn test": "error Command failed with exit code 1.",
        "node --test": "not ok 1 - adds tax\n# tests 3\n# pass 2\n# fail 1",
        "npx jest": "FAIL src/money.test.js\nTests:       1 failed, 4 passed, 5 total",
        "npx vitest run": " Test Files  1 failed | 2 passed (3)\n      Tests  1 failed | 9 passed (10)",
        "npx mocha": "  3 passing (12ms)\n  1 failing",
        "pytest": "FAILED tests/test_stock.py::test_take - assert 2 == 3\n===== 1 failed, 6 passed in 0.12s =====",
        "go test ./...": "--- FAIL: TestTotal (0.00s)\nFAIL\tshop/money\t0.003s",
        "cargo test": "test result: FAILED. 4 passed; 1 failed; 0 ignored",
        "make build": "make: *** No rule to make target 'build'.  Stop.",
        "npx tsc --noEmit": "src/a.ts(3,7): error TS2322: Type 'string' is not assignable to type 'number'.",
        "bun test": "bash: bun: command not found",
        "python3 scripts/build.py": "Traceback (most recent call last):\n  File \"x\", line 1\nNameError: x",
    }
    PASSING = {
        "npm test": "> shop@1.0.0 test\n> node --test\n# tests 3\n# pass 3\n# fail 0",
        "npx jest": "PASS src/money.test.js\n  ✓ rejects a failed payment (3 ms)\nTests:       5 passed, 5 total",
        "pytest": "tests/test_x.py::test_errors_are_reported PASSED\n===== 6 passed in 0.12s =====",
        "cargo test": "test result: ok. 5 passed; 0 failed; 0 ignored",
        "go test ./...": "ok  \tshop/money\t0.003s",
        "npx vitest run": "      Tests  10 passed (10)",
    }

    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_outcome_reads_pipes_and_printed_codes(self):
        for cmd, out in self.FAILING.items():
            state, err = failures.outcome(cmd + " 2>&1 | tail -40", {"stdout": out, "stderr": ""})
            self.assertEqual(state, "failed", cmd)
            self.assertTrue(err.startswith("Exit code (hidden by a pipe)\n"), err)
        for cmd, out in self.PASSING.items():
            self.assertEqual(failures.outcome(cmd + " 2>&1 | tail -40", {"stdout": out})[0], "unknown", cmd)
            self.assertEqual(failures.outcome(cmd, {"stdout": out})[0], "ok", cmd)
        printed = {'pnpm test; echo "exit=$?"': ("x\nexit=1", "failed"),
                   'npm test; echo "EXIT: $?"': ("ok\nEXIT: 0", "ok"),
                   "npm test; echo $?": ("# fail 0\n0", "ok"), "pnpm test; echo $?": ("boom\n1", "failed"),
                   'npm test 2>&1 | tail -5; echo "exit=${PIPESTATUS[0]}"': ("# fail 0\nexit=2", "failed"),
                   'npm test 2>&1 | tail -5; echo "code: ${PIPESTATUS[0]}"': ("fine\ncode: 0", "unknown"),
                   # `$?` after a pipe is tail's code, so a 0 proves nothing; the output still counts
                   'npm test 2>&1 | tail -5; echo "exit=$?"': ('npm error Missing script: "test"\nexit=0', "failed"),
                   'npm test 2>&1 | tail -5; echo "exit=$?"': ("# fail 0\nexit=0", "unknown")}
        for cmd, (out, want) in printed.items():
            self.assertEqual(failures.outcome(cmd, {"stdout": out})[0], want, cmd)
        self.assertEqual(failures.outcome("npm test", None), ("ok", ""))
        self.assertEqual(failures.outcome("npm test || echo failed", {"stdout": "failed"})[0], "ok")

    def test_a_piped_failure_then_a_piped_fix_is_a_lesson(self):
        self.assertEqual(ran(self.repo, "pnpm test 2>&1 | tail -15", PNPM_ERR), {})
        out = ran(self.repo, "npm test 2>&1 | tail -15", self.PASSING["npm test"])
        self.assertIn("learned from the failure", out["hookSpecificOutput"]["additionalContext"])
        (lesson,) = lessons(self.repo)
        self.assertEqual(lesson["what"], "Use `npm test`, not `pnpm test`, for tests")
        self.assertIn("ERR_PNPM_NO_LOCKFILE", lesson["why"])

    def test_a_printed_exit_code_is_a_failure(self):
        ran(self.repo, 'pnpm test; echo "exit=$?"', PNPM_ERR + "\nexit=1")
        ran(self.repo, 'npm test; echo "exit=$?"', "# fail 0\nexit=0")
        (lesson,) = lessons(self.repo)
        self.assertEqual(lesson["stem"], "pnpm test")
        self.assertNotIn("exit=1", lesson["why"])

    def test_a_hidden_code_does_not_retire_a_lesson_but_a_plain_success_does(self):
        ran(self.repo, "pnpm test 2>&1 | tail -15", PNPM_ERR)
        ran(self.repo, "npm test", "# fail 0")
        self.assertEqual(len(lessons(self.repo)), 1)
        self.assertEqual(ran(self.repo, "pnpm test 2>&1 | tail -5", "done", sid="s2"), {})
        self.assertEqual(len(lessons(self.repo)), 1, "a pipe hid the code: no proof pnpm works now")
        ran(self.repo, "pnpm test", "# fail 0", sid="s3")
        self.assertEqual(lessons(self.repo), [])
        self.assertEqual(len(lessons(self.repo, "retired")), 1)

    def test_a_hidden_repeat_failure_confirms_the_lesson(self):
        ran(self.repo, "pnpm test 2>&1 | tail -15", PNPM_ERR)
        ran(self.repo, "npm test 2>&1 | tail -15", "# fail 0")
        out = ran(self.repo, "pnpm test 2>&1 | grep -i fail", PNPM_ERR, sid="s2")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("failed here before too", ctx)
        self.assertIn("What works: `npm test`", ctx)
        (lesson,) = lessons(self.repo)
        self.assertEqual((lesson["enforce"], lesson["source"]["command"]), ("block", "pnpm test"))


if __name__ == "__main__":
    unittest.main()
