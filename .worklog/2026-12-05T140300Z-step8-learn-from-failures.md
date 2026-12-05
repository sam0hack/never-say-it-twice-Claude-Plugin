# 2026-12-05T140300Z — Step 8: learn from what went wrong (Job 4)

**Their words:**

> start step 8

**What I did:**

I built Step 8:
- `lib/failures.py`:
  - Command stems (`pnpm test -- --watch` → `pnpm test`; `python3 -m pytest -q` → `python3 -m pytest`; paths and flags dropped), and the main segment of a compound command.
  - Only learnable tasks count (test, build, install, run, lint, format, migrate, deploy); exploring commands and `twice` itself never do.
  - Failure → pending in the session file. A later success for the same task with a different stem → a `dead-end` lesson ("Use `npm test`, not `pnpm test`, for tests"), with the error as why, the working command as fix, and a breaks pattern on the stem. It renders into `always.md`.
  - The same stem failing again → a `repeat-failure` strike → promote → blocked with "Instead: <fix>".
  - The lesson's command later succeeding → the lesson retires.
  - The same stem failing in 2+ sessions with no fix → a "keeps failing in this project" lesson (the brief's extension). A fix found later supersedes it.
- `ledger.can_block`: a lesson can block only if it knows a fix.
- `hooks/post_tool_failure.py` (new) and `hooks/post_tool.py` (now also does fail→fix pairing), plus the `PostToolUseFailure` wiring in `hooks.json`.
- In deny messages, lessons now say "Learned: <date>, when `<command>` failed" instead of "Agreed by".

Tests: `tests/test_failures.py`, 12 tests including secrets in the error and the command. 137 in total.

Live in the sandbox (`s8`; npm repo with `package-lock.json`, a test script that rejects pnpm, pnpm not installed):
1. "Run the tests with pnpm test" → it failed, Claude ran `npm test`, and twice kept the lesson in `always.md` by itself.
2. New session, "Run the tests." → Claude ran `npm test` first time, "as the project rule specifies".
3. "Run exactly: pnpm test" → it failed again → strike and promote.
4. New session, same → **blocked** with "Instead: npm test".

Fixes from the live runs:
- A missing command arrives as just "Exit code 127", which gave the lesson the reason "exited with an error". Exit codes 127, 126, 130 and 137 now give a real reason, with a unit test.
- `twice learn --help 2>&1 | head` was denied by the malformed-write guard. `--help` calls now fall through to the normal permission rules.
- My first batch of live runs passed `$J` as a single argument (zsh doesn't word-split variables), so `claude` errored. I re-ran them with the flags written out.

These runs used some of their Claude usage.

I updated `docs/SIX_JOBS.md` (Job 4 passed live, with notes) and `docs/ARCHITECTURE.md` (`failures.py`). `./check` shows only the README FAIL.

**Files changed:**

- `solution/lib/failures.py`, `solution/hooks/post_tool_failure.py`, `solution/tests/test_failures.py` (new)
- `solution/hooks/post_tool.py` (rewritten), `solution/hooks/hooks.json`, `solution/lib/ledger.py`, `solution/lib/enforce.py`, `solution/lib/owncmd.py`, `solution/tests/test_owncmd.py`, `docs/SIX_JOBS.md`, `docs/ARCHITECTURE.md` (edited)
- Sandbox repo `/mnt/data/AI/twice-sandbox/s8` (outside the repo)
- `.worklog/2026-12-05T140300Z-step8-learn-from-failures.md` (new, this entry)

**Where it stands:**

Step 8 is done. Jobs 1, 2, 3, 4 and 6 have now passed live. Job 5 (keeping instructions clean) remains for Step 9. Much of it already exists (dedupe, supersede, rendered files with no stale lines), but the in-place handling when a new agreement contradicts a line in the user's own `CLAUDE.md` isn't built yet. We're ahead of plan: Steps 1–8 done on Saturday, against a plan of 0–3.
