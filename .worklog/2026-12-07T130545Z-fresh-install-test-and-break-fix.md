# 2026-12-07T130545Z — Fresh install test from GitHub; a false break found and fixed

**Their words:**

> name changing required many changes let's keep this and i pushed to all the code to github.

**What I did:**

They kept the name twice and pushed. I checked:
- local `main` and `origin/main` are the same commit (4f132b9);
- the GitHub repo is public;
- the pushed plugin code has fingerprint 0e975c79b43759d5, the same as the low-effort evals.

Fresh install test (BUILD_GUIDE Step 14):
- In an empty, separate Claude config, `plugin marketplace add sam0hack/never-say-it-twice-Claude-Plugin` and `plugin install twice@twice` both worked.
- The installed copy matched `solution/` file for file.
- That config has no login, so the sessions used theirs, isolated like `./try-plugin`, with only the installed copy loaded.
- Job 1 test, haiku at low effort, in a new demo repo:
  - session 1 kept "never commit straight to main", with the reason and their words;
  - in session 2, a new session, Claude recalled it and committed on a feature branch.

Session 2 also showed a bug. Claude ran `git checkout -b x && printf … >> README.md && git add && git commit`, and Claude Code refused it (the redirect needed approval). twice had still recorded a strike and a promote in PreToolUse, and told Claude "it went through". Two causes:
- the branch was read before the command ran;
- the break was recorded before the call ran.

I fixed both:
- `lib/breaks.py` follows the branch through the command (`git checkout -b|-B`, `git switch [-c]`, `git checkout <local branch>`). This also catches `git checkout main && git commit` from a feature branch.
- `lib/enforce.py`: PreToolUse only notes the break under the call's `tool_use_id`. PostToolUse records the strike once the call has run. PostToolUseFailure, or a failure a pipe hid, drops it.
- The hooks are wired to this, and NotebookEdit is added to the PostToolUse matcher.

Tests:
- I updated the tests that assumed a strike in PreToolUse.
- I added tests for a refused call, a failed call, a new branch in the same command, and a switch to main in the command.
- All 183 tests pass, and `./check` passes.

Live with the fix, haiku at low effort:
- session 2 again ran `checkout -b … && printf >> … && commit`, which was refused, and no strike was recorded;
- the user insisting once made a commit to main, recorded as a strike and a promote after it ran;
- insisting again was blocked, with the `allow-once` way out.

Hook times match HEAD under the same load (about 115–120 ms).

I updated README, SIX_JOBS (Job 6), ARCHITECTURE (PreToolUse, PostToolUse, PostToolUseFailure) and BUILD_GUIDE (Step 14 as run).

The new code fingerprint is e2a4921fe433bcc0. I started the full eval suite on it (haiku, low effort, 3 runs) in the background.

**Files changed:**

- `solution/lib/breaks.py`, `solution/lib/enforce.py`
- `solution/hooks/pre_tool.py`, `solution/hooks/post_tool.py`, `solution/hooks/post_tool_failure.py`, `solution/hooks/hooks.json`
- `solution/tests/test_enforce.py`, `solution/tests/test_branches.py`, `solution/tests/test_scope_breaks.py`
- `README.md`, `docs/SIX_JOBS.md`, `docs/ARCHITECTURE.md`, `docs/BUILD_GUIDE.md`
- `.worklog/2026-12-07T130545Z-fresh-install-test-and-break-fix.md` (new, this entry)

**Where it stands:**

Not finished: the eval on the fixed code is running. The fix isn't on GitHub yet. I didn't commit or push. Once they push it, the install test and the final eval should be repeated from that commit, matched by fingerprint e2a4921fe433bcc0.
