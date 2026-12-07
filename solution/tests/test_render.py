"""Step 5: .claude/rules/twice/ is a pure function of the live ledger."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import ledger, paths, render  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import Fake, make_repo, rm  # noqa: E402


def rule(**kw):
    base = {"kind": "rule", "what": "x", "why": "y", "who": "Sam Example", "origin": "user",
            "source": {"quote": "q"}, "scope": {}, "always": False, "breaks": None, "until": "never"}
    base.update(kw)
    return base


PNPM = rule(what="Use pnpm, not npm", why="the lockfile is pnpm-lock.yaml", always=True)
MONEY = rule(what="Money is Money, never number", why="float rounding in totals",
             scope={"paths": ["src/payments/**"]})
LEGACY = rule(what="Don't touch src/legacy", why="it is being rewritten", scope={"paths": ["src/legacy"]},
              breaks={"tools": ["Edit", "Write"], "paths": ["src/legacy/**"]}, until="tag:v2.0")
RELEASE = rule(what="Bump CHANGELOG.md before a release", why="users read it", scope={"tasks": ["release"]})
LESSON = {"kind": "dead-end", "what": "Run tests with npm test", "why": "pnpm test failed: no lockfile",
          "who": "twice (from a failed command)", "origin": "failure", "always": True, "until": "never",
          "source": {"command": "pnpm test", "fix": "npm test"}, "stem": "pnpm test", "scope": {}}


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.dir = paths.rules_dir(self.repo)

    def tearDown(self):
        rm(self.repo)

    def read(self, name):
        return (self.dir / name).read_text()

    def test_nothing_without_a_ledger(self):
        self.assertEqual(render.render(self.repo), [])
        self.assertFalse(self.dir.exists())

    def test_always_paths_lessons_and_not_tasks(self):
        ids = {k: ledger.append(self.repo, r)["id"] for k, r in
               (("pnpm", PNPM), ("money", MONEY), ("legacy", LEGACY), ("release", RELEASE), ("lesson", LESSON))}
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         ["always.md", "src-legacy.md", "src-payments.md"])
        always = self.read("always.md")
        self.assertNotIn("paths:", always)
        self.assertIn("- Use pnpm, not npm — why: the lockfile is pnpm-lock.yaml (Sam Example, ", always)
        self.assertIn("[twice {}]".format(ids["pnpm"]), always)
        self.assertIn("## How this project really works", always)
        self.assertIn("instead: npm test", always)
        payments = self.read("src-payments.md")
        self.assertTrue(payments.startswith('---\npaths:\n  - "src/payments/**"\n---\n'))
        self.assertIn("Money is Money", payments)
        legacy = self.read("src-legacy.md")
        self.assertIn('  - "src/legacy/**"', legacy, "a bare folder becomes folder/**")
        self.assertIn("until tag:v2.0", legacy)
        for f in self.dir.iterdir():
            self.assertNotIn("CHANGELOG", f.read_text(), "task-only rules are not rendered")
        self.assertEqual(sorted(render.ids_in(always)), sorted([ids["pnpm"], ids["lesson"]]))

    def test_retire_and_supersede_leave_no_line_behind(self):
        old = ledger.append(self.repo, PNPM)["id"]
        money = ledger.append(self.repo, MONEY)["id"]
        new = ledger.append(self.repo, rule(what="Use bun, not pnpm", why="we migrated", always=True))["id"]
        ledger.append(self.repo, {"kind": "supersede", "old": old, "new": new})
        always = self.read("always.md")
        self.assertNotIn("Use pnpm, not npm", always)
        self.assertIn("Use bun, not pnpm", always)
        ledger.append(self.repo, {"kind": "retire", "ref": money, "reason": "payments module removed"})
        self.assertFalse((self.dir / "src-payments.md").exists(), "an empty file is deleted")
        ledger.append(self.repo, {"kind": "retire", "ref": new, "reason": "done"})
        self.assertFalse(self.dir.exists(), "nothing left -> no folder")
        self.assertEqual(len(ledger.read_all(self.repo)), 6, "the ledger keeps everything")

    def test_promotion_shows_enforcement_and_render_is_idempotent(self):
        rid = ledger.append(self.repo, LEGACY)["id"]
        ledger.add_strike(self.repo, rid, "violation")
        self.assertIn("enforced: blocks Edit/Write src/legacy/**", self.read("src-legacy.md"))
        before = (self.dir / "src-legacy.md").stat().st_mtime_ns
        self.assertEqual(render.render(self.repo), [])
        self.assertEqual((self.dir / "src-legacy.md").stat().st_mtime_ns, before)

    def test_strays_are_removed_and_secrets_never_rendered(self):
        self.dir.mkdir(parents=True)
        (self.dir / "old-scope.md").write_text("stale")
        stored = ledger.append(self.repo, rule(
            what="Deploy key lives in .env", always=True,
            why="CI reads it from the environment, never from code; it was pasted once as " + Fake.github))
        self.assertIsNotNone(stored, "mostly-prose record is kept, with the token masked")
        self.assertFalse((self.dir / "old-scope.md").exists())
        self.assertNotIn(Fake.github, self.read("always.md"))

    def test_session_start_rerenders_after_a_merge(self):
        ledger.append(self.repo, PNPM)
        (self.dir / "always.md").unlink()               # e.g. a teammate's merge brought only the ledger
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "SessionStart", "source": "startup"}
        out = json.loads(run_hook("session_start.py", ev, self.repo).stdout)["hookSpecificOutput"]
        self.assertIn("Use pnpm", self.read("always.md"))
        self.assertIn("after this session's instructions loaded", out["additionalContext"],
                      "Claude Code read .claude/rules/ before the hook rendered it (seen live): repeat the rule")
        self.assertIn("Use pnpm, not npm", out["additionalContext"])

    def test_rules_already_on_disk_are_not_repeated(self):
        ledger.append(self.repo, PNPM)
        ledger.append(self.repo, MONEY)
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "SessionStart", "source": "startup"}
        ctx = json.loads(run_hook("session_start.py", ev, self.repo).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("after this session's instructions loaded", ctx)
        (self.dir / "src-payments.md").unlink()
        ctx = json.loads(run_hook("session_start.py", ev, self.repo).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Money is Money, never number", ctx)
        self.assertIn("applies only to src/payments/**", ctx)
        self.assertNotIn("Use pnpm, not npm", ctx)


class InstructionsLoadedTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_loaded_rule_file_marks_rules_shown(self):
        rid = ledger.append(self.repo, MONEY)["id"]
        f = paths.rules_dir(self.repo) / "src-payments.md"
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "InstructionsLoaded",
              "file_path": str(f), "memory_type": "Project", "load_reason": "path_glob_match",
              "trigger_file_path": str(self.repo / "src/payments/total.ts")}
        p = run_hook("instructions_loaded.py", ev, self.repo)
        self.assertEqual((p.returncode, p.stdout), (0, b""))
        st = json.loads((paths.state_dir(self.repo) / "session-s1.json").read_text())
        self.assertEqual(st["shown"], [rid])
        self.assertEqual(st["loaded"][0]["reason"], "path_glob_match")

    def test_other_instruction_files_are_ignored(self):
        (self.repo / "CLAUDE.md").write_text("# hi\n")
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "InstructionsLoaded",
              "file_path": str(self.repo / "CLAUDE.md"), "load_reason": "session_start"}
        run_hook("instructions_loaded.py", ev, self.repo)
        self.assertFalse(paths.state_dir(self.repo).exists())


if __name__ == "__main__":
    unittest.main()
