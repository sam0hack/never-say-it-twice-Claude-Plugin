"""Memory that doesn't depend on the branch or the worktree (lib/ledger.py `sync_clone`).

The ledger is a tracked file: a checkout, a stash or a reset can take lines away, and each
worktree has its own copy. Each clone also keeps a copy in git's own folder, which all
branches and worktrees share, and hooks bring the two level. These tests drive real git.
"""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import ledger, paths  # noqa: E402
from tests.test_cli import COMMIT, run  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import Fake, git, make_dir, make_repo, rm  # noqa: E402

PAYMENTS = {"what": "Amounts in src/payments/ are integer cents, never floats",
            "why": "float rounding put wrong totals on invoices", "quote": "cents only in payments, floats bit us",
            "scope": {"paths": ["src/payments/**"]}, "until": "never"}
GENERATED_LINE = "- Never edit files in `src/generated/`; they come from `npm run codegen`.\n"


def hook(name, repo, sid="s1", **extra):
    ev = dict({"session_id": sid, "cwd": str(repo), "hook_event_name": name}, **extra)
    script = {"SessionStart": "session_start.py", "PreToolUse": "pre_tool.py", "PostToolUse": "post_tool.py"}[name]
    p = run_hook(script, ev, repo)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout else {}


def denied(out):
    return (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"


def add(repo, rec):
    code, out, err = run(repo, ["add"], rec)
    assert code == 0, err
    return ledger.read_all(repo)[-1]["id"]


def live_ids(repo):
    return {s["id"] for s in ledger.live(ledger.state(repo))}


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def test_a_rule_agreed_on_a_branch_holds_on_every_branch(self):
        git(self.repo, "checkout", "-q", "-b", "feature")
        rid = add(self.repo, COMMIT)
        self.assertEqual(run(self.repo, ["confirm", rid])[0], 0)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "work, and the rule with it")
        git(self.repo, "checkout", "-q", "main")
        self.assertFalse(paths.ledger_path(self.repo).exists(), "main never had the ledger")
        out = hook("PreToolUse", self.repo, tool_name="Bash", tool_input={"command": "git commit -am wip"})
        self.assertTrue(denied(out), out)  # "never commit to main" bites on main, where it matters
        self.assertIn(rid, live_ids(self.repo))

    def test_stash_reset_and_clean_dont_lose_a_rule(self):
        rid = add(self.repo, COMMIT)
        git(self.repo, "stash", "-q", "-u")
        self.assertFalse(paths.ledger_path(self.repo).exists())
        hook("SessionStart", self.repo, source="startup")
        self.assertIn(rid, live_ids(self.repo))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "ledger")
        rid2 = add(self.repo, PAYMENTS)
        git(self.repo, "reset", "-q", "--hard", "HEAD~1")
        git(self.repo, "clean", "-q", "-fdx")
        self.assertFalse((self.repo / ".claude").exists())
        hook("SessionStart", self.repo, source="startup")
        self.assertEqual(live_ids(self.repo) & {rid, rid2}, {rid, rid2})

    def test_branches_merge_without_conflict_and_count_each_line_once(self):
        a = add(self.repo, COMMIT)
        hook("SessionStart", self.repo, source="startup")
        attrs = (self.repo / ".claude" / "memory" / ".gitattributes").read_text()
        self.assertIn("agreements.jsonl merge=union", attrs)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "rule A")
        git(self.repo, "checkout", "-q", "-b", "feature")
        self.assertEqual(run(self.repo, ["confirm", a])[0], 0)
        b = add(self.repo, PAYMENTS)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "rule B, A confirmed")
        git(self.repo, "checkout", "-q", "main")
        hook("SessionStart", self.repo, source="startup")  # main gets B and the strike from the clone's copy
        c = add(self.repo, dict(COMMIT, what="Never push straight to release", quote="never push to release",
                                breaks=dict(COMMIT["breaks"], branch="release")))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "rule C")
        git(self.repo, "merge", "-q", "--no-edit", "feature")  # check=True: a conflict fails here
        text = paths.ledger_path(self.repo).read_text()
        self.assertNotIn("<<<<<<<", text)
        st = ledger.state(self.repo)
        self.assertEqual(st[a]["strikes"], 1, "a line merged in twice still counts once")
        self.assertEqual(st[a]["enforce"], "block")
        self.assertEqual(live_ids(self.repo) & {a, b, c}, {a, b, c})

    def test_a_line_in_claude_md_on_one_branch_only(self):
        git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "CLAUDE.md").write_text("# Project\n\n" + GENERATED_LINE)
        (self.repo / "src" / "generated").mkdir(parents=True)
        (self.repo / "src" / "generated" / "api.ts").write_text("export {};\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "a written rule")
        hook("SessionStart", self.repo, source="startup")
        imported = [s for s in ledger.state(self.repo).values() if s.get("origin") == "instruction-file"]
        self.assertEqual(len(imported), 1)
        rid = imported[0]["id"]
        git(self.repo, "checkout", "-q", "main")
        hook("SessionStart", self.repo, source="startup")
        self.assertEqual(ledger.state(self.repo)[rid]["status"], "retired")  # main doesn't have the line
        git(self.repo, "checkout", "-q", "feature")
        hook("SessionStart", self.repo, source="startup")
        self.assertEqual(ledger.state(self.repo)[rid]["status"], "live", "the line is back, so is the rule")
        edit = {"file_path": str(self.repo / "src" / "generated" / "api.ts")}
        out = hook("PreToolUse", self.repo, tool_name="Edit", tool_input=edit)
        self.assertFalse(denied(out), "first break confirms; it doesn't block yet")
        hook("PostToolUse", self.repo, tool_name="Edit", tool_input=edit, tool_response=edit)
        out = hook("PreToolUse", self.repo, tool_name="Edit",
                   tool_input={"file_path": str(self.repo / "src" / "generated" / "api.ts")})
        self.assertTrue(denied(out), out)

    def test_a_rule_about_a_folder_on_another_branch_comes_back(self):
        git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "src" / "payments").mkdir(parents=True)
        (self.repo / "src" / "payments" / "charge.js").write_text("export const charge = () => 0;\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "payments")
        rid = add(self.repo, PAYMENTS)
        self.assertIn("src/payments/", ledger.state(self.repo)[rid].get("referents") or [])
        git(self.repo, "checkout", "-q", "main")
        hook("SessionStart", self.repo, source="startup")
        self.assertEqual(ledger.state(self.repo)[rid]["status"], "stale")  # no src/payments/ on main
        git(self.repo, "checkout", "-q", "feature")
        out = hook("SessionStart", self.repo, source="startup")
        self.assertEqual(ledger.state(self.repo)[rid]["status"], "live")
        self.assertIn("applies again", json.dumps(out))

    def test_a_line_put_in_the_clones_copy_is_redacted_on_the_way(self):
        add(self.repo, COMMIT)
        home = paths.clone_ledger(self.repo)
        leak = {"kind": "rule", "id": "r-20261207-000000-beef", "what": "Deploy with the token " + Fake.github,
                "why": "the staging deploy needs it", "scope": {"tasks": ["deploy"]}, "until": "never"}
        with open(str(home), "a") as fh:
            fh.write(json.dumps(leak) + "\n")
        hook("SessionStart", self.repo, source="startup")
        text = paths.ledger_path(self.repo).read_text()
        self.assertIn("r-20261207-000000-beef", text)
        self.assertNotIn(Fake.github, text)

    def test_status_names_the_clones_copy(self):
        add(self.repo, COMMIT)
        code, out, _ = run(self.repo, ["status"])
        self.assertEqual(code, 0)
        self.assertIn(str(paths.clone_ledger(self.repo)), out)
        self.assertTrue(paths.clone_ledger(self.repo).is_file(), "written along with the project's ledger")


class WorktreeTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.wt = self.repo / ".claude" / "worktrees" / "fix"  # where `claude --worktree` puts them

    def tearDown(self):
        rm(self.repo)

    def test_a_worktree_shares_memory_both_ways(self):
        r1 = add(self.repo, PAYMENTS)
        git(self.repo, "worktree", "add", "-q", "-b", "fix", str(self.wt))
        self.assertEqual(paths.find_root(str(self.wt / "src")), self.wt, "not the main checkout's ledger")
        self.assertEqual(paths.clone_ledger(self.wt), paths.clone_ledger(self.repo))
        hook("SessionStart", self.wt, source="startup")
        self.assertIn(r1, live_ids(self.wt))
        self.assertTrue(paths.ledger_path(self.wt).is_file())
        self.assertIn(r1, "".join(f.read_text() for f in paths.rules_dir(self.wt).glob("*.md")),
                      "rendered where the worktree's session loads it")
        r2 = add(self.wt, COMMIT)
        code, out, _ = run(self.repo, ["list"])
        self.assertIn(r2, out, "the main checkout's `twice list` sees it before any hook runs there")
        hook("SessionStart", self.repo, source="startup")
        self.assertIn(r2, paths.ledger_path(self.repo).read_text())
        git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.assertIn(r2, live_ids(self.repo), "kept after the worktree is gone")

    def test_a_new_worktree_gets_its_rules_in_its_first_session(self):
        npm = add(self.repo, {"what": "Use npm, not pnpm", "why": "the lockfile is package-lock.json",
                              "quote": "use npm, not pnpm, from now on", "always": True, "until": "never"})
        cents = add(self.repo, PAYMENTS)
        git(self.repo, "worktree", "add", "-q", "-b", "fix", str(self.wt))
        self.assertFalse(paths.rules_dir(self.wt).exists(), "nothing on disk when Claude Code starts")
        ctx = hook("SessionStart", self.wt, source="startup")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("after this session's instructions loaded", ctx,
                      "Claude Code read .claude/rules/ before the hook wrote them, so they're repeated")
        self.assertIn(npm, ctx)
        self.assertIn(cents, ctx)
        self.assertIn("applies only to src/payments/**", ctx)
        again = hook("SessionStart", self.wt, source="startup")["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("after this session's instructions loaded", again, "the next session loads the files")

    def test_a_worktree_blocks_on_its_own_branch(self):
        rid = add(self.repo, COMMIT)
        self.assertEqual(run(self.repo, ["confirm", rid])[0], 0)
        git(self.repo, "checkout", "-q", "-b", "elsewhere")  # the main checkout is no longer on main
        git(self.repo, "worktree", "add", "-q", str(self.wt), "main")
        out = hook("PreToolUse", self.wt, tool_name="Bash", tool_input={"command": "git commit -am wip"})
        self.assertTrue(denied(out), "the worktree is on main")
        out = hook("PreToolUse", self.repo, tool_name="Bash", tool_input={"command": "git commit -am wip"})
        self.assertFalse(denied(out), "the main checkout is on another branch")


class LeftAloneTests(unittest.TestCase):
    def test_a_repo_without_memory_is_untouched(self):
        repo = make_repo()
        try:
            ledger.prepare(repo)
            hook("SessionStart", repo, source="startup")
            self.assertFalse((repo / ".claude").exists())
            self.assertFalse((repo / ".git" / "twice").exists())
            self.assertEqual(git(repo, "status", "--porcelain", "--untracked-files=all"), "")
        finally:
            rm(repo)

    def test_outside_git_there_is_only_the_projects_ledger(self):
        d = make_dir()
        try:
            self.assertIsNone(paths.clone_ledger(d))
            rid = add(d, COMMIT)
            hook("SessionStart", d, source="startup")
            self.assertIn(rid, live_ids(d))
            self.assertFalse((d / ".claude" / "memory" / ".gitattributes").exists())
        finally:
            rm(d)

    def test_a_project_in_a_subfolder_has_its_own_copy(self):
        repo = make_repo()
        try:
            app = repo / "packages" / "app"
            app.mkdir(parents=True)
            self.assertNotEqual(paths.clone_ledger(app), paths.clone_ledger(repo))
            self.assertEqual(paths.clone_ledger(app),
                             repo / ".git" / "twice" / "projects" / "packages" / "app" / "agreements.jsonl")
        finally:
            rm(repo)


if __name__ == "__main__":
    unittest.main()
