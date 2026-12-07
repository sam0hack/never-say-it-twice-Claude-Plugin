"""Step 1: the plugin loads, the SessionStart hook answers correctly, nothing crashes.

Run from the repo root:  python3 -m unittest discover -s solution/tests -t solution
No model calls; hooks are fed event JSON on stdin like Claude Code does.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import VERSION, firstrun, paths  # noqa: E402


def run_hook(script, event, project, extra_env=None, raw_stdin=None):
    env = dict(os.environ)
    env.pop("TWICE_DISABLE", None)
    env.update({"CLAUDE_PLUGIN_ROOT": str(PLUGIN), "CLAUDE_PROJECT_DIR": str(project)})
    if extra_env:
        env.update(extra_env)
    stdin = raw_stdin if raw_stdin is not None else json.dumps(event)
    return subprocess.run(
        ["python3", "-I", str(PLUGIN / "hooks" / script)],
        input=stdin.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=str(project), env=env, timeout=10,
    )


def make_git_repo():
    d = Path(tempfile.mkdtemp(prefix="twice-test-")).resolve()
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    return d


class ManifestTests(unittest.TestCase):
    def test_version_matches_manifest(self):
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(manifest["name"], "twice")
        self.assertEqual(manifest["version"], VERSION)

    def test_hook_commands_go_through_the_sh_launcher_with_a_quoted_root(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertIn("SessionStart", hooks)
        prefix = 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" '
        for groups in hooks.values():
            for group in groups:
                for h in group["hooks"]:
                    cmd = h["command"]
                    self.assertTrue(cmd.startswith(prefix), cmd)
                    name = cmd[len(prefix):]
                    self.assertRegex(name, r"^\w+$")
                    self.assertTrue((PLUGIN / "hooks" / (name + ".py")).is_file(), name)


class LauncherTests(unittest.TestCase):
    """hooks/run.sh: python3 -I when it's usable; otherwise one clear message, never a hook error."""

    def setUp(self):
        self.project = make_git_repo()
        self.bin = Path(tempfile.mkdtemp(prefix="twice-path-"))
        for tool in ("cat", "dirname"):  # all run.sh needs besides sh and python3
            os.symlink(shutil.which(tool), str(self.bin / tool))

    def tearDown(self):
        shutil.rmtree(str(self.project), ignore_errors=True)
        shutil.rmtree(str(self.bin), ignore_errors=True)

    def launch(self, hook, path=None):
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGIN), CLAUDE_PROJECT_DIR=str(self.project))
        env.pop("TWICE_DISABLE", None)
        if path is not None:
            env["PATH"] = path
        event = {"hook_event_name": "x", "session_id": "s1", "cwd": str(self.project), "source": "startup"}
        return subprocess.run(
            ["/bin/sh", str(PLUGIN / "hooks" / "run.sh"), hook], input=json.dumps(event).encode(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(self.project), env=env, timeout=10)

    def test_runs_the_hook_with_python3(self):
        out = self.launch("session_start")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, run_hook("session_start.py", json.loads(json.dumps(
            {"hook_event_name": "x", "session_id": "s1", "cwd": str(self.project), "source": "startup"})),
            self.project).stdout)

    def test_no_python3_session_start_says_so_once_and_other_hooks_stay_silent(self):
        out = self.launch("session_start", path=str(self.bin))
        self.assertEqual(out.returncode, 0)
        msg = json.loads(out.stdout.decode())
        self.assertIn("Python 3.8 or newer", msg["systemMessage"])
        self.assertEqual(msg["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("Do not run `twice`", msg["hookSpecificOutput"]["additionalContext"])
        for hook in ("user_prompt", "pre_tool", "post_tool", "post_tool_failure", "stop", "instructions_loaded"):
            out = self.launch(hook, path=str(self.bin))
            self.assertEqual((out.returncode, out.stdout, out.stderr), (0, b"", b""), hook)

    def test_a_python3_too_old_or_broken_is_the_same_as_none(self):
        fake = self.bin / "python3"  # like macOS's /usr/bin/python3 stub before the developer tools
        fake.write_text("#!/bin/sh\necho 'xcode-select: note: No developer tools were found' >&2\nexit 1\n")
        fake.chmod(0o755)
        out = self.launch("session_start", path=str(self.bin))
        self.assertEqual(out.returncode, 0)
        self.assertIn("systemMessage", json.loads(out.stdout.decode()))
        out = self.launch("pre_tool", path=str(self.bin))
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, b"", b""))

    def test_all_python_parses_as_3_8(self):
        """macOS ships python3 3.9 with the Xcode tools: no newer syntax allowed."""
        files = list(PLUGIN.rglob("*.py")) + [PLUGIN / "bin" / "twice"]
        for f in files:
            if "evals" in f.parts:
                continue
            ast.parse(f.read_text(encoding="utf-8"), filename=str(f), feature_version=(3, 8))

    def test_no_network_modules_imported(self):
        banned = ("urllib", "http.client", "socket", "requests", "anthropic")
        for f in list(PLUGIN.rglob("*.py")) + [PLUGIN / "bin" / "twice"]:
            if "tests" in f.parts:
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for n in names:
                    self.assertFalse(n.startswith(banned), "{} imports {}".format(f.name, n))


class SessionStartTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_git_repo()

    def tearDown(self):
        shutil.rmtree(str(self.repo), ignore_errors=True)

    def event(self, source="startup"):
        return {"session_id": "s1", "cwd": str(self.repo), "hook_event_name": "SessionStart",
                "source": source}

    def test_answers_with_additional_context(self):
        p = run_hook("session_start.py", self.event(), self.repo)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "SessionStart")
        self.assertIn("twice", hso["additionalContext"])
        self.assertIn("no agreements kept", hso["additionalContext"])
        self.assertNotIn("systemMessage", out)

    def test_writes_nothing_to_a_fresh_project(self):
        run_hook("session_start.py", self.event(), self.repo)
        self.assertEqual(sorted(p.name for p in self.repo.iterdir()), [".git"])

    def test_counts_existing_ledger(self):
        ledger = paths.ledger_path(self.repo)
        ledger.parent.mkdir(parents=True)
        ledger.write_text('{"id":"a","kind":"rule"}\n{"id":"b","kind":"rule"}\n')
        p = run_hook("session_start.py", self.event(), self.repo)
        self.assertIn("2 live rule(s)", json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_garbage_stdin_never_crashes(self):
        for raw in ("", "not json", "[1,2,3]", '{"cwd": 5}'):
            p = run_hook("session_start.py", None, self.repo, raw_stdin=raw)
            self.assertEqual(p.returncode, 0)
            self.assertEqual(p.stderr, b"", p.stderr)

    def test_kill_switch(self):
        p = run_hook("session_start.py", self.event(), self.repo, extra_env={"TWICE_DISABLE": "1"})
        self.assertEqual((p.returncode, p.stdout), (0, b""))

    def test_runs_fast(self):
        import time
        t = time.monotonic()
        run_hook("session_start.py", self.event(), self.repo)
        self.assertLess(time.monotonic() - t, 1.0)


class PathsAndFirstRunTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_git_repo()

    def tearDown(self):
        shutil.rmtree(str(self.repo), ignore_errors=True)

    def test_root_from_subfolder_is_git_toplevel(self):
        sub = self.repo / "src" / "deep"
        sub.mkdir(parents=True)
        self.assertEqual(paths.find_root(str(sub)), self.repo)

    def test_root_prefers_nearest_existing_ledger(self):
        inner = self.repo / "packages" / "app"
        (inner / ".claude" / "memory").mkdir(parents=True)
        (inner / ".claude" / "memory" / "agreements.jsonl").write_text("")
        self.assertEqual(paths.find_root(str(inner / "src")), inner)

    def test_root_outside_git_is_start(self):
        d = Path(tempfile.mkdtemp(prefix="twice-nogit-")).resolve()
        try:
            self.assertEqual(paths.find_root(str(d)), d)
        finally:
            shutil.rmtree(str(d), ignore_errors=True)

    def test_state_dir_ignores_itself_and_is_idempotent(self):
        firstrun.ensure_state_dir(self.repo)
        gi = self.repo / ".twice" / ".gitignore"
        first = gi.read_text()
        (self.repo / ".twice" / "session-x.json").write_text("{}")
        firstrun.ensure_state_dir(self.repo)
        self.assertEqual(gi.read_text(), first)
        status = paths.git(self.repo, "status", "--porcelain", "--untracked-files=all")
        self.assertEqual(status, "", "git sees .twice/: " + str(status))
        self.assertFalse((self.repo / ".gitignore").exists(), "user .gitignore must not be created")


class CliTests(unittest.TestCase):
    def test_version_and_status(self):
        repo = make_git_repo()
        try:
            twice = str(PLUGIN / "bin" / "twice")
            self.assertTrue(os.access(twice, os.X_OK), "bin/twice must be executable")
            v = subprocess.run([twice, "--version"], stdout=subprocess.PIPE, cwd=str(repo), timeout=10)
            self.assertEqual(v.stdout.decode().strip(), "twice " + VERSION)
            s = subprocess.run([twice, "status"], stdout=subprocess.PIPE, cwd=str(repo), timeout=10)
            self.assertEqual(s.returncode, 0)
            self.assertIn("(0 rules)", s.stdout.decode())
        finally:
            shutil.rmtree(str(repo), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
