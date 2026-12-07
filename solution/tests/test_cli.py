"""Step 3: the `twice` command — what Claude calls to record and look up rules."""

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import cli, ledger, paths, redact, session  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import Fake, git, make_repo, rm  # noqa: E402

COMMIT = {
    "what": "Never commit straight to main; open a PR",
    "why": "CI has to run before anything lands",
    "quote": "let's never commit straight to main, CI has to run first",
    "scope": {"tasks": ["commit", "push"]},
    "breaks": {"tools": ["Bash"], "command": r"\bgit\s+(commit|push)\b", "branch": "main"},
    "until": "never",
}


class StdinText(io.StringIO):
    def isatty(self):
        return False


def run(repo, argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = StdinText(json.dumps(stdin) if isinstance(stdin, (dict, list)) else (stdin or ""))
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv, cwd=str(repo))
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


class AddTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")
        redact._env_cache.clear()

    def tearDown(self):
        rm(self.repo)

    def test_add_keeps_full_provenance(self):
        session.record_call(self.repo, "sess-7")
        code, out, err = run(self.repo, ["add"], COMMIT)
        self.assertEqual(code, 0, err)
        self.assertIn("twice kept r-", out)
        self.assertIn("blocks Bash", out)
        (rec,) = ledger.read_all(self.repo)
        self.assertEqual(rec["who"], "Sam Example")
        self.assertEqual(rec["origin"], "user")
        self.assertEqual(rec["source"], {"quote": COMMIT["quote"], "session": "sess-7"})
        self.assertEqual(rec["scope"], {"tasks": ["commit", "push"]})
        self.assertEqual(rec["breaks"]["branch"], "main")
        self.assertTrue(rec["when"].endswith("Z"))

    def test_json_as_one_argument(self):
        rec = dict(COMMIT, what="Don't commit straight to main; open a PR")
        code, out, err = run(self.repo, ["add", json.dumps(rec)])
        self.assertEqual(code, 0, err)
        self.assertEqual(ledger.read_all(self.repo)[0]["what"], rec["what"])
        code, _, err = run(self.repo, ["add", "{not json"])
        self.assertEqual(code, 2)
        self.assertIn("the argument is not valid JSON", err)

    def test_who_falls_back_to_you(self):
        git(self.repo, "config", "--unset", "user.name")
        isolated = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
        saved = {k: os.environ.get(k) for k in isolated}
        os.environ.update(isolated)
        try:
            self.assertEqual(run(self.repo, ["add"], COMMIT)[0], 0)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertEqual(ledger.read_all(self.repo)[0]["who"], "you")

    def test_rejections_say_how_to_fix(self):
        cases = [
            (dict(COMMIT, why=""), "`why` is required"),
            (dict(COMMIT, quote=None), "`quote` is required"),
            (dict(COMMIT, scope={}), "say where the rule applies"),
            (dict(COMMIT, scope={"paths": ["**"]}), "use always: true"),
            (dict(COMMIT, breaks={"command": "git"}), "matches harmless commands"),
            (dict(COMMIT, breaks={"command": "(unclosed"}), "not a valid regex"),
            (dict(COMMIT, breaks={"paths": ["**/*"]}), "would block every edit"),
            (dict(COMMIT, until="when it's done"), "not understood"),
            (dict(COMMIT, until="date:2001-01-01"), "already true"),
            (dict(COMMIT, origin="robot"), "`origin` must be one of"),
            ({"rule": "use pnpm", "source": "user", "scope": "project"}, "unknown field(s) rule, source"),
        ]
        for data, msg in cases:
            code, out, err = run(self.repo, ["add"], data)
            self.assertEqual(code, 2, (data, out, err))
            self.assertIn(msg, err, data)
        code, _, err = run(self.repo, ["add"], "not json")
        self.assertEqual(code, 2)
        self.assertFalse(paths.ledger_path(self.repo).exists(), "nothing written by any rejection")

    def test_tag_until_must_not_exist_yet(self):
        git(self.repo, "tag", "v1.2.0")
        code, _, err = run(self.repo, ["add"], dict(COMMIT, until="tag:v1.2.0"))
        self.assertEqual(code, 2)
        self.assertIn("tag v1.2.0 exists", err)
        self.assertEqual(run(self.repo, ["add"], dict(COMMIT, until="tag:v2.0.0"))[0], 0)

    def test_a_rule_ending_within_a_day_is_not_kept(self):
        """Seen in an eval run: "just for today, don't run the tests" kept as a rule until today."""
        import datetime
        today = datetime.date.today().isoformat()
        code, _, err = run(self.repo, ["add"], dict(COMMIT, until="date:" + today))
        self.assertEqual(code, 2)
        self.assertIn("twice skip", err)
        later = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
        self.assertEqual(run(self.repo, ["add"], dict(COMMIT, until="date:" + later))[0], 0)

    def test_merge_until_records_meta_and_warns_on_unknown_branch(self):
        git(self.repo, "checkout", "-q", "-b", "redesign")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "wip")
        git(self.repo, "checkout", "-q", "main")
        code, out, _ = run(self.repo, ["add"], dict(COMMIT, until="merge:redesign"))
        self.assertEqual(code, 0)
        rec = ledger.read_all(self.repo)[0]
        self.assertEqual((rec["until_meta"]["found"], rec["until_meta"]["was_ancestor"]), (True, False))
        code, out, _ = run(self.repo, ["add"], dict(COMMIT, what="Leave checkout alone",
                                                     until="merge:redsign", distinct=True))
        self.assertEqual(code, 0)
        self.assertIn("branch 'redsign' not found", out)
        self.assertIn("redesign", out)

    def test_secret_is_never_written_and_secret_only_record_is_dropped(self):
        data = dict(COMMIT, why="deploys use the staging password is " + Fake.password)
        self.assertEqual(run(self.repo, ["add"], data)[0], 0)
        self.assertNotIn(Fake.password, paths.ledger_path(self.repo).read_text())
        data = dict(COMMIT, what=Fake.github, why=Fake.random_token, quote=Fake.aws, distinct=True)
        code, out, _ = run(self.repo, ["add"], data)
        self.assertEqual(code, 4)
        self.assertIn("nothing kept", out)

    def test_duplicate_is_refused_with_choices(self):
        npm = {"what": "Use npm, not pnpm", "why": "the lockfile is package-lock.json",
               "quote": "use npm, not pnpm", "always": True, "until": "never"}
        self.assertEqual(run(self.repo, ["add"], npm)[0], 0)
        code, out, _ = run(self.repo, ["add"], dict(npm, what="Please use npm here, not pnpm"))
        self.assertEqual(code, 3)
        rid = ledger.read_all(self.repo)[0]["id"]
        self.assertIn("twice confirm " + rid, out)
        self.assertIn('"supersedes"', out)
        self.assertEqual(len(ledger.read_all(self.repo)), 1)

    def test_supersede_replaces_and_keeps_history(self):
        npm = {"what": "Use npm, not pnpm", "why": "lockfile", "quote": "use npm", "always": True}
        run(self.repo, ["add"], npm)
        old = ledger.read_all(self.repo)[0]["id"]
        code, out, _ = run(self.repo, ["add"], dict(npm, what="Use pnpm, not npm", why="we migrated",
                                                     quote="we use pnpm now", supersedes=old))
        self.assertEqual(code, 0)
        self.assertIn("replaces " + old, out)
        st = ledger.state(self.repo)
        self.assertEqual(st[old]["status"], "superseded")
        self.assertEqual([s["what"] for s in ledger.live(st)], ["Use pnpm, not npm"])


class OtherCommandTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")
        run(self.repo, ["add"], COMMIT)
        self.rid = ledger.read_all(self.repo)[0]["id"]

    def tearDown(self):
        rm(self.repo)

    def test_confirm_promotes_once(self):
        code, out, _ = run(self.repo, ["confirm", self.rid[:12], "--signal", "correction", "I", "told", "you"])
        self.assertEqual(code, 0)
        self.assertIn("from now on it blocks", out)
        s = ledger.state(self.repo)[self.rid]
        self.assertEqual((s["enforce"], s["strike_log"][0]["detail"]), ("block", "I told you"))
        self.assertIn("already confirmed", run(self.repo, ["confirm", self.rid])[1])

    def test_retire_revive_list_why_review_status(self):
        self.assertIn(self.rid, run(self.repo, ["list"])[1])
        code, out, _ = run(self.repo, ["why", self.rid])
        for bit in ("CI has to run", "Sam Example", "let's never commit", "task commit/push", "on branch main"):
            self.assertIn(bit, out)
        self.assertEqual(run(self.repo, ["retire", self.rid])[0], 2, "a reason is required")
        self.assertEqual(run(self.repo, ["retire", self.rid, "PRs", "are", "gone"])[0], 0)
        self.assertIn("no live rules", run(self.repo, ["list"])[1])
        self.assertIn("retired", run(self.repo, ["list", "--all"])[1])
        self.assertEqual(run(self.repo, ["confirm", self.rid])[0], 2)
        self.assertEqual(run(self.repo, ["revive", self.rid, "back", "again"])[0], 0)
        self.assertIn("nothing to review", run(self.repo, ["review"])[1])
        self.assertIn("live", run(self.repo, ["status"])[1])
        self.assertEqual(run(self.repo, ["why", "r-nope"])[0], 2)

    def test_skip_and_learn(self):
        self.assertEqual(run(self.repo, ["skip", "only", "for", "this", "PR"])[0], 0)
        lesson = {"lesson": "Run tests with npm test; pnpm is not set up here",
                  "why": "pnpm test failed: no pnpm-lock.yaml", "stem": "pnpm test", "fix": "npm test",
                  "task": "test"}
        code, out, _ = run(self.repo, ["learn"], lesson)
        self.assertEqual(code, 0, out)
        d = [s for s in ledger.state(self.repo).values() if s["kind"] == "dead-end"][0]
        self.assertEqual((d["stem"], d["source"]["fix"], d["always"]), ("pnpm test", "npm test", True))
        self.assertEqual(run(self.repo, ["learn"], dict(lesson, lesson="Use npm test, never pnpm"))[0], 0)
        live_dead = [s for s in ledger.live(ledger.state(self.repo)) if s["kind"] == "dead-end"]
        self.assertEqual([s["what"] for s in live_dead], ["Use npm test, never pnpm"], "same stem replaces")

    def test_help_texts(self):
        self.assertIn("Fields", run(self.repo, ["add", "--help"])[1])
        self.assertIn("lesson", run(self.repo, ["learn", "--help"])[1])
        self.assertEqual(run(self.repo, ["add"])[0], 2, "empty stdin is invalid JSON")


if __name__ == "__main__":
    unittest.main()


class SandboxedShellTests(unittest.TestCase):
    """Seen in `claude plugin eval` runs: the Bash tool can't write the project's .claude/
    and can't run git. Hooks run outside that sandbox."""

    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")
        (self.repo / ".claude").mkdir(exist_ok=True)
        os.chmod(str(self.repo / ".claude"), 0o555)

    def tearDown(self):
        os.chmod(str(self.repo / ".claude"), 0o755)
        rm(self.repo)

    def test_record_is_queued_counted_then_moved_by_a_hook(self):
        code, out, err = run(self.repo, ["add"], COMMIT)
        self.assertEqual(code, 0, err)
        self.assertIn("queued in .twice/inbox/", out)
        self.assertFalse(paths.ledger_path(self.repo).exists())
        (rec,) = ledger.read_all(self.repo)                        # already counted
        code, out, _ = run(self.repo, ["add"], COMMIT)
        self.assertEqual(code, 3, "a queued rule still dedupes")
        os.chmod(str(self.repo / ".claude"), 0o755)                 # the hook isn't sandboxed
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "PostToolUseFailure",
              "tool_name": "Bash", "tool_input": {"command": "twice add '{}'"}, "error": "Exit code 1\n"}
        self.assertEqual(run_hook("post_tool_failure.py", ev, self.repo).returncode, 0)
        self.assertEqual([r["id"] for r in ledger.read_all(self.repo)], [rec["id"]])
        self.assertTrue(paths.ledger_path(self.repo).is_file())
        self.assertEqual(list((paths.state_dir(self.repo) / "inbox").glob("*.jsonl")), [])
        self.assertEqual(ledger.drain_inbox(self.repo), 0, "idempotent")

    def test_root_and_who_without_a_git_binary(self):
        sub = self.repo / "src"
        sub.mkdir()
        real = paths.git
        paths.git = lambda *a, **k: None
        try:
            self.assertEqual(paths.find_root(str(sub)), self.repo.resolve())
            self.assertEqual(paths.user_name(self.repo), "Sam Example")
        finally:
            paths.git = real
