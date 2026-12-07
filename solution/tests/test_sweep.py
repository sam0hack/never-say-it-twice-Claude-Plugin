"""Step 6: rules end when their condition is met; stale referents and stale instruction lines."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import instructions, ledger, paths, session, sweep  # noqa: E402
from tests.test_render import LEGACY, rule  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import git, make_repo, rm  # noqa: E402


def start_event(repo, sid="s1", source="startup"):
    return {"session_id": sid, "cwd": str(repo), "hook_event_name": "SessionStart", "source": source}


def bash_done(repo, command, sid="s1"):
    return {"session_id": sid, "cwd": str(repo), "hook_event_name": "PostToolUse", "tool_name": "Bash",
            "tool_input": {"command": command}, "tool_response": {"stdout": "", "stderr": ""}}


class SweepTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_tag_retires_once_and_removes_the_rendered_line(self):
        rid = ledger.append(self.repo, LEGACY)["id"]
        self.assertEqual(sweep.run(self.repo), {"retired": [], "stale": [], "revived": []})
        git(self.repo, "tag", "v2.0")
        report = sweep.run(self.repo)
        self.assertEqual([r["id"] for r in report["retired"]], [rid])
        self.assertEqual(report["retired"][0]["reason"], "tag v2.0 exists")
        self.assertFalse((paths.rules_dir(self.repo) / "src-legacy.md").exists())
        self.assertEqual(sweep.run(self.repo), {"retired": [], "stale": [], "revived": []}, "idempotent")
        self.assertEqual([r["kind"] for r in ledger.read_all(self.repo)], ["rule", "retire"])

    def test_referent_gone_makes_the_rule_stale(self):
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "deploy.sh").write_text("#!/bin/sh\n")
        rid = ledger.append(self.repo, rule(what="Deploy only with scripts/deploy.sh", why="it runs the checks",
                                            scope={"tasks": ["deploy"]}, referents=["scripts/deploy.sh"]))["id"]
        self.assertEqual(sweep.run(self.repo)["stale"], [])
        (self.repo / "scripts" / "deploy.sh").unlink()
        stale = sweep.run(self.repo)["stale"]
        self.assertEqual([s["id"] for s in stale], [rid])
        self.assertIn("scripts/deploy.sh no longer exists", stale[0]["reason"])
        self.assertEqual(ledger.state(self.repo)[rid]["status"], "stale")


class InstructionScanTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        r = self.repo
        (r / "src" / "old").mkdir(parents=True)
        (r / "src" / "old" / "thing.ts").write_text("x")
        (r / "package.json").write_text(json.dumps({"scripts": {"test:unit": "jest", "build": "tsc"}}))
        (r / "Makefile").write_text("deploy:\n\techo d\n")
        git(r, "add", "-A")
        git(r, "commit", "-q", "-m", "before")
        git(r, "mv", "src/old", "src/new")
        (r / "package.json").write_text(json.dumps({"scripts": {"test": "jest", "test:ci": "jest --ci",
                                                                  "build": "tsc"}}))
        (r / "Makefile").write_text("ship:\n\techo s\n")
        git(r, "commit", "-q", "-am", "moved")

    def tearDown(self):
        rm(self.repo)

    def test_finds_moved_paths_missing_scripts_and_targets_only(self):
        (self.repo / "CLAUDE.md").write_text("\n".join([
            "# Project",
            "- Run unit tests with `npm run test:unit`.",          # 2 stale: script renamed
            "- The helper lives in `src/old/thing.ts`.",          # 3 stale: moved
            "- Deploy with make deploy.",                          # 4 stale: target gone
            "- Build with `npm run build` and `pnpm install`.",    # fine
            "- Example layout: `src/components/Button.tsx`.",     # never existed: an example, not stale
            "- Docs at https://example.com/a/b.md and `lodash/fp`.",
            "- Use `npm ci` in CI.",
        ]))
        found = instructions.scan(self.repo)
        got = [(f["line"], f["ref"]) for f in found]
        self.assertEqual(got, [(2, "npm run test:unit"), (3, "src/old/thing.ts"), (4, "make deploy")])
        self.assertIn('no script "test:unit" (has: build, test, test:ci)', found[0]["reason"])
        self.assertIn("now at src/new/thing.ts?", found[1]["reason"])

    def test_nested_and_rules_files_but_not_twice_own(self):
        pkg = self.repo / "packages" / "app"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"scripts": {"dev": "vite"}}))
        (pkg / "CLAUDE.md").write_text("Start it with `pnpm run serve`.\n")
        rules = self.repo / ".claude" / "rules"
        (rules / "twice").mkdir(parents=True)
        (rules / "testing.md").write_text("Run `yarn test:unit` before pushing.\n")
        (rules / "twice" / "always.md").write_text("- `npm run nope` [twice r-x]\n")
        nm = self.repo / "node_modules" / "x"
        nm.mkdir(parents=True)
        (nm / "CLAUDE.md").write_text("`npm run missing`\n")
        got = sorted((f["file"], f["ref"]) for f in instructions.scan(self.repo))
        self.assertEqual(got, [(".claude/rules/testing.md", "yarn test:unit"),
                               ("packages/app/CLAUDE.md", "pnpm run serve")])


class HookTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_session_start_reports_endings_and_stale_lines(self):
        rid = ledger.append(self.repo, LEGACY)["id"]
        git(self.repo, "tag", "v2.0")
        (self.repo / "package.json").write_text(json.dumps({"scripts": {"test": "x"}}))
        (self.repo / "CLAUDE.md").write_text("Run `npm run test:unit` first.\n")
        out = json.loads(run_hook("session_start.py", start_event(self.repo), self.repo).stdout)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("ended {}".format(rid), ctx)
        self.assertIn("CLAUDE.md:1 `npm run test:unit`", ctx)
        self.assertIn("Fix each line in place", ctx)
        self.assertIn("ended 1 rule(s)", out["systemMessage"])
        self.assertIn("1 instruction line(s) look stale", out["systemMessage"])

    def test_git_tag_in_session_retires_immediately(self):
        rid = ledger.append(self.repo, LEGACY)["id"]
        p = run_hook("post_tool.py", bash_done(self.repo, "git status"), self.repo)
        self.assertEqual(p.stdout, b"", "not a git event that can end a rule")
        git(self.repo, "tag", "v2.0")
        out = json.loads(run_hook("post_tool.py", bash_done(self.repo, "git tag v2.0 && git push --tags"),
                                  self.repo).stdout)
        self.assertIn("ended " + rid, out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("tag v2.0 exists", out["systemMessage"])

    def test_compact_reinjects_shown_task_rules(self):
        rid = ledger.append(self.repo, rule(what="Bump CHANGELOG.md before a release", why="users read it",
                                            scope={"tasks": ["release"]}))["id"]
        session.save(self.repo, "s1", {"shown": [rid]})
        ctx = json.loads(run_hook("session_start.py", start_event(self.repo, source="compact"),
                                  self.repo).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("repeated after compaction", ctx)
        self.assertIn(rid, ctx)

    def test_decay_counts_sessions_not_days(self):
        rid = ledger.append(self.repo, rule(what="Bump CHANGELOG.md before a release", why="users read it",
                                            scope={"tasks": ["release"]}))["id"]
        for i in range(11):
            run_hook("session_start.py", start_event(self.repo, sid="s{}".format(i)), self.repo)
        run_hook("session_start.py", start_event(self.repo, sid="s10", source="resume"), self.repo)
        u = session.usage(self.repo)
        self.assertEqual(u["sessions"], 11, "resume of the same session doesn't count twice")
        self.assertGreaterEqual(session.idle_sessions(u, rid), 10)
        from tests.test_cli import run
        self.assertIn("hasn't come up in", run(self.repo, ["review"])[1])
        session.mark_used(self.repo, [rid])
        self.assertIn("nothing to review", run(self.repo, ["review"])[1])


if __name__ == "__main__":
    unittest.main()
