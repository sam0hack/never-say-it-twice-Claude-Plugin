# 2026-12-07T133142Z — Demo repo and script; a worktree bug found and fixed

**Their words:**

> yes build the demo repo and script

**What I did:**

I built the demo:
- `docs/demo/setup.sh <folder>` builds the demo repo from scratch for each take:
  - a tiny Node service with no dependencies and no client code;
  - `src/payments`, `src/auth` and `src/legacy`;
  - a `CLAUDE.md` that says `pnpm test`, while the project uses npm and pnpm isn't installed;
  - version 1.2.0, not tagged;
  - commits by `sam0hack <demo@example.invalid>`, so no real email shows on screen.
  - It refuses a folder it didn't make, the plugin repo, and the session scratchpad.
  - I built it at `/mnt/data/AI/twice-demo`.
- `docs/demo/SCRIPT.md` is the video script. It has 7 scenes in 3 minutes:
  - the six jobs;
  - `twice enforce`;
  - a new worktree;
  - the eval table;
  - a closing card for the rest.
  - It has exact prompts, what to show, captions, a privacy checklist, and what to do if a take goes differently.
- `docs/demo/rehearse.sh` runs the script's prompts headlessly, reading them from the `prompt` blocks in SCRIPT.md.

I rehearsed with Sonnet at low effort, three times. The last run was through `rehearse.sh`, and every beat came out as scripted:
- three rules kept;
- auth edit with no payments rule, and `pnpm test` failing then becoming a lesson;
- the payments edit following the cents rule;
- the hotfix going through and confirming the rule;
- the next commit to main blocked, with Claude's `allow-once` refused;
- the tag ending the legacy rule;
- "use npm, not pnpm" fixing the `CLAUDE.md` line in place;
- a new worktree running `npm test` first time.

Each turn took 6 to 22 seconds.

The rehearsal found a bug. The first session in a new `claude --worktree` ran `pnpm test` despite the always-on "use npm, not pnpm". Claude Code reads `.claude/rules/` before hooks run. SessionStart already repeats rules it renders late, but it noted what was on disk only after `ledger.prepare`, which renders the clone's rules into the worktree, so nothing looked late.
- I fixed it in `hooks/session_start.py`: it now notes what's on disk first.
- I added a test in `test_branches.py`. It fails on the old hook and passes now.
- The worktree scene passed live after the fix.
- All 184 tests pass, and `./check` shows no FAIL; the one WARN is a work-log entry not committed yet.

I updated README (branch and worktree memory, repo layout), ARCHITECTURE (SessionStart step 0) and BUILD_GUIDE (Step 11, and Step 13 as prepared).

The plugin fingerprint is now d59e2bc7346f52d6. I started the eval on it (haiku, low effort) in the background.

**Files changed:**

- `docs/demo/setup.sh`, `docs/demo/SCRIPT.md`, `docs/demo/rehearse.sh` (new)
- `solution/hooks/session_start.py`, `solution/tests/test_branches.py`
- `README.md`, `docs/ARCHITECTURE.md`, `docs/BUILD_GUIDE.md`
- `.worklog/2026-12-07T133142Z-demo-repo-script-and-worktree-fix.md` (new, this entry)

**Where it stands:**

The demo repo and script are ready to record. Not finished: the eval on the fixed code is running. After it, the fix needs a push from them, then a fresh install check against fingerprint d59e2bc7346f52d6. I didn't commit or push.
