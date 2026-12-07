"""Step 9 (Job 5): keep the instructions clean: no duplicates, outdated lines replaced in place."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import instructions, ledger, paths, render, session, subject  # noqa: E402
from tests.test_cli import run  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import git, make_repo, rm  # noqa: E402

PNPM = {"what": "Use pnpm, not yarn, for installing dependencies", "why": "we migrated to pnpm",
        "quote": "we use pnpm now", "always": True, "until": "never"}


class SubjectTests(unittest.TestCase):
    def test_same_subject_survives_word_forms_and_contradiction(self):
        self.assertTrue(subject.same_subject("Use yarn for installs", PNPM["what"]))
        self.assertTrue(subject.same_subject("Use npm, not pnpm", "Please use npm here, not pnpm"))
        self.assertFalse(subject.same_subject("Use yarn for installs", "Keep functions small"))
        self.assertFalse(subject.same_subject("Tests live in tests/", "Always run the linter before commit"))

    def test_says_the_same_respects_stance(self):
        self.assertTrue(subject.says_the_same(PNPM["what"], "Use pnpm (not yarn) for installing dependencies."))
        self.assertTrue(subject.says_the_same("Keep functions small and focused", "Keep functions small and focused."))
        self.assertTrue(subject.says_the_same("Use pnpm for installs.", PNPM["what"]),
                        "seen live: Claude's in-place rewrite of the CLAUDE.md line")
        self.assertFalse(subject.says_the_same("Never use yarn for installs", "Use yarn for installs"))
        self.assertFalse(subject.says_the_same(PNPM["what"], "Use yarn for installs"), "subset, opposite stance")
        self.assertFalse(subject.says_the_same("Use pnpm, not yarn", "Use yarn, not pnpm"), "same words, swapped")
        self.assertFalse(subject.says_the_same("Always commit to main", "Never commit to main"), "negation")


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "config", "user.name", "Sam Example")
        (self.repo / "CLAUDE.md").write_text("# Demo\n\n- Use yarn for installs.\n- Keep functions small.\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "claude.md")
        session.record_call(self.repo, "s1")

    def tearDown(self):
        rm(self.repo)

    def test_add_points_at_the_line_to_edit_in_place(self):
        code, out, _ = run(self.repo, ["add"], PNPM)
        self.assertEqual(code, 0)
        self.assertIn('CLAUDE.md:3 says "Use yarn for installs."', out)
        self.assertIn("edit that line in place", out)

    def test_no_duplicate_once_the_line_says_it(self):
        run(self.repo, ["add"], PNPM)
        self.assertIn("Use pnpm, not yarn", (paths.rules_dir(self.repo) / "always.md").read_text(),
                      "until CLAUDE.md says it, always.md carries the rule")
        (self.repo / "CLAUDE.md").write_text(
            "# Demo\n\n- Use pnpm (not yarn) for installing dependencies.\n- Keep functions small.\n")
        render.render(self.repo)
        self.assertFalse((paths.rules_dir(self.repo) / "always.md").exists(), "CLAUDE.md says it now: no duplicate")
        rid = ledger.read_all(self.repo)[0]["id"]
        self.assertEqual(ledger.state(self.repo)[rid]["status"], "live", "the ledger keeps the rule + provenance")

    def test_editing_claude_md_rerenders_in_the_same_session(self):
        run(self.repo, ["add"], PNPM)
        self.assertTrue((paths.rules_dir(self.repo) / "always.md").exists())
        (self.repo / "CLAUDE.md").write_text(
            "# Demo\n\n- Use pnpm (not yarn) for installing dependencies.\n- Keep functions small.\n")
        ev = {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "PostToolUse", "tool_name": "Edit",
              "tool_input": {"file_path": str(self.repo / "CLAUDE.md")}, "tool_response": {}}
        p = run_hook("post_tool.py", ev, self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((paths.rules_dir(self.repo) / "always.md").exists())

    def test_session_start_flags_outdated_lines_duplicates_and_length(self):
        run(self.repo, ["add"], PNPM)
        (self.repo / "CLAUDE.md").write_text(
            "# Demo\n\n- Use yarn for installs.\n- Keep functions small and focused.\n"
            + "\n".join("- filler line {}".format(i) for i in range(200))
            + "\n- Keep functions small and focused, please.\n")
        git(self.repo, "commit", "-q", "-am", "long")
        ev = {"session_id": "s2", "cwd": str(self.repo), "hook_event_name": "SessionStart", "source": "startup"}
        ctx = json.loads(run_hook("session_start.py", ev, self.repo).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn('CLAUDE.md:3 "Use yarn for installs." is older than the kept rule', ctx)
        self.assertIn("CLAUDE.md:4 and CLAUDE.md:205 say the same thing", ctx)
        self.assertIn("CLAUDE.md is 205 lines", ctx)

    def test_a_newer_line_is_not_called_outdated(self):
        run(self.repo, ["add"], PNPM)
        import time
        time.sleep(1.1)
        (self.repo / "CLAUDE.md").write_text("# Demo\n\n- Use yarn for the docs site only.\n")
        git(self.repo, "commit", "-q", "-am", "newer line")
        self.assertEqual(instructions.outdated_by(self.repo, ledger.live(ledger.state(self.repo))), [])


if __name__ == "__main__":
    unittest.main()
