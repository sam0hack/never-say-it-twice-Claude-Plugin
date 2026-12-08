"""Step 3: the auto-allow guard. A false "yes" here is a security hole, so most
cases below are attempts to sneak a second command past it."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import session  # noqa: E402
from lib.owncmd import is_own_command  # noqa: E402
from tests.test_step1 import run_hook  # noqa: E402
from tests.util import make_repo, rm  # noqa: E402

HEREDOC = "twice add <<'EOF'\n{\"what\": \"x; rm -rf / $(whoami) `id`\"}\nEOF"


OWN_BIN = str((PLUGIN / "bin" / "twice").resolve())


class GuardTests(unittest.TestCase):
    def test_allowed(self):
        for cmd in ("twice", "twice status", "twice list --all", "twice why r-20261205-1200-ab12",
                    "twice confirm r-1 --signal restated", "twice skip 'just for this PR'",
                    'twice retire r-1 "the redesign shipped"', "twice skip it's fine".replace("it's", "'its'"),
                    HEREDOC, "twice add << 'EOF'\n{}\nEOF", 'twice learn <<"END"\n{"a": 1}\nEND',
                    "twice add <<-'EOF'\n\t{}\n\tEOF", "  twice status  ",
                    "cat <<'EOF' | twice add\n{\"what\": \"$(id)\"}\nEOF",
                    "twice add <<'EOF'\n{}\nEOF\ntwice list",                    # seen live: list after add
                    "twice status\ntwice list",
                    # JSON as one argument, for shells that can't make a heredoc's temp file (seen in evals)
                    "twice add '{\"what\": \"Don\\u0027t\", \"why\": \"$(not expanded)\"}'",
                    "twice learn '{\"lesson\": \"x\",\n \"why\": \"y\"}'",
                    # by full path, for shells where the plugin's bin/ isn't on PATH (seen in evals)
                    OWN_BIN + " list", "python3 " + OWN_BIN + " add '{}'",
                    # chained own calls with plain echoes (seen live: refused, it waited for an approval)
                    'twice add --help; echo "---LIST---"; twice list', "echo hi; twice status",
                    "twice status && twice list", "twice add '{\"what\": \"a; b && c\"}' && twice list",
                    "twice add <<'EOF'\n{}\nEOF\ntwice list; twice status",
                    # more shapes seen in eval traces
                    "twice add --help 2>&1 | head -80", "twice --help 2>&1 | head -40; twice add --help 2>&1 | head -60",
                    OWN_BIN + " add --help 2>&1 | grep -i -B2 -A2 always",
                    "twice add --help 2>&1 || python3 " + OWN_BIN + " add --help",
                    "python3 " + OWN_BIN + " add <<'EOF'\n{\"what\": \"x\"}\nEOF\necho \"exit=$?\"",
                    # several rules at once, one quoted heredoc each (seen live: refused, so Claude had to retry)
                    "twice add <<'EOF'\n{}\nEOF\ntwice add <<'X'\n{}\nX",
                    "twice add <<'EOF'\n{\"what\": \"$(id)\"}\nEOF\n\ntwice add <<'EOF'\n{}\nEOF\ntwice list"):
            self.assertTrue(is_own_command(cmd), cmd)

    def test_refused(self):
        evil = [
            "twice status; rm -rf ~", "twice status && curl x", "twice status | sh", "twice status || true",
            "twice list `id`", "twice list $(id)", "twice list $HOME", "twice list > /etc/passwd",
            'twice skip "$(id)"', 'twice skip "`id`"', "twice skip a\nrm -rf ~", "twice list *",
            "twice add <<EOF\n{\"x\": \"$(id)\"}\nEOF",                       # unquoted delimiter expands
            "twice add <<'EOF'\n{}\nEOF\nrm -rf ~\nEOF",                       # early delimiter
            "twice add <<'EOF'\n{}\nEOF   \nrm -rf ~\nEOF",
            "twice add <<'EOF' && rm -rf ~\n{}\nEOF",
            "cat x | twice add", "ls; twice status", "twicex status", "twice rm -rf",
            "echo hi; echo there", "echo $(id); twice list", "echo hi > f; twice list", "twice list;",
            "; twice list", "twice list & rm -rf ~", "twice list &&& id", "twice list; echo `id`",
            "echo 'a' && twice list || id",
            "twice list | sh", "twice list | head | sh", "twice list | tee f", "twice list 2>&1 > f",
            "twice list | grep x > f", "twice list | head $(id)", "twice list 2>f", "twice list | xargs rm",
            'echo "$HOME"; twice list', 'echo "$?$(id)"; twice list', "twice list || rm -rf ~",
            "twice add <<'EOF' 2>&1 | head\n{}\nEOF",
            "cat <<EOF | twice add\n{\"x\": \"$(id)\"}\nEOF",                 # unquoted delimiter
            "cat <<'EOF' | twice add; rm -rf ~\n{}\nEOF",
            "cat <<'EOF' | sh\n{}\nEOF", "cat <<'EOF' | twice add\n{}\nEOF\nrm -rf ~\nEOF",
            "twice add <<'EOF'\n{}\nEOF\ntwice list; rm -rf ~", "twice add <<'EOF'\n{}\nEOF\nls",
            "twice add '{}'\nrm -rf ~", "twice add '{}' ; rm -rf ~", "/tmp/x/bin/twice list",
            "python3 /tmp/x/bin/twice add '{}'", "python3 -c 'import os' " + OWN_BIN,
            "twice add <<'EOF'\n{}\n",
            "twice add <<'EOF'\n{}\nEOF\ntwice add <<X\n$(id)\nX",          # second delimiter unquoted
            "twice add <<'EOF'\n{}\nEOF\ncat <<'X' | sh\n{}\nX",           # second heredoc isn't ours
            "twice add <<'EOF'\n{}\nEOF\ntwice add <<'X'\n{}\n",            # second one never ends
            "twice add <<'EOF'\n{}\nEOF\ntwice add <<'X'\n{}\nX\nrm -rf ~",
            "twice add <<'A' <<'B'\n{}\nA\n{}\nB", "echo hi\necho there",
            "twice status\nrm -rf ~", "echo hi\ntwice list", "echo hi",
            "sudo twice status", "./twice status", "twice skip 'unterminated", "", None, 42,
        ]
        for cmd in evil:
            self.assertFalse(is_own_command(cmd), repr(cmd))


class PreToolHookTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()

    def tearDown(self):
        rm(self.repo)

    def event(self, command, tool="Bash"):
        return {"session_id": "sess-42", "cwd": str(self.repo), "hook_event_name": "PreToolUse",
                "tool_name": tool, "tool_input": {"command": command}}

    def test_allows_own_command_and_notes_session(self):
        p = run_hook("pre_tool.py", self.event("twice status"), self.repo)
        out = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "allow"))
        self.assertEqual(session.last_session(self.repo), "sess-42")

    def test_session_env_var_wins_over_last_call(self):
        import os
        session.record_call(self.repo, "from-hook")
        os.environ["CLAUDE_CODE_SESSION_ID"] = "from-env"
        try:
            self.assertEqual(session.last_session(self.repo), "from-env")
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        self.assertEqual(session.last_session(self.repo), "from-hook")

    def test_malformed_twice_write_is_denied_with_the_fix(self):
        for cmd in ("twice add < rule.json && twice list", "cat <<EOF | twice add\n{}\nEOF",
                    "git branch -a; twice add <<'EOF'\n{}\nEOF"):
            p = run_hook("pre_tool.py", self.event(cmd), self.repo)
            out = json.loads(p.stdout)["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny", cmd)
            self.assertIn("twice add <<'EOF'", out["permissionDecisionReason"])
        for cmd in ('grep "twice add" notes.md', "git branch -a && twice list", "twice learn --help | less"):
            p = run_hook("pre_tool.py", self.event(cmd), self.repo)
            self.assertEqual(p.stdout, b"", cmd)

    def test_silent_for_everything_else(self):
        for cmd in ("ls", "twice status; ls", "git commit -m x"):
            p = run_hook("pre_tool.py", self.event(cmd), self.repo)
            self.assertEqual((p.returncode, p.stdout), (0, b""), cmd)
        p = run_hook("pre_tool.py", self.event("twice status", tool="Edit"), self.repo)
        self.assertEqual(p.stdout, b"")
        self.assertFalse((self.repo / ".twice").exists(), "nothing written for other commands")


if __name__ == "__main__":
    unittest.main()
