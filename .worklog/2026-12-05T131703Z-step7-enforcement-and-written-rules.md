# 2026-12-05T131703Z — Step 7: enforcement, written CLAUDE.md rules, user-only exceptions

**Their words:**

> start step 7

**What I did:**

They didn't answer my question about committing Steps 5–6, so I committed nothing.

I built Step 7:
- `lib/enforce.py` checks every Bash, Edit, Write, MultiEdit and NotebookEdit call against live rules that can block.
  - A **confirmed** rule that matches → deny, and append a `deny` event. The deny message gives rule, why, agreed (who, when, file:line or the user's quote), how many times it was broken before, until and scope, plus "instead" for lessons. It says only the user can make an exception.
  - An **unconfirmed** rule that matches → the call goes through, a `violation` strike is appended and the rule is promoted, and Claude is told (with a `systemMessage` to the user).
  - Dead-ends never count as violations; Step 8 handles them.
- `lib/written.py` imports checkable lines from the user's instruction files as rules with origin "instruction-file". Three shapes: never edit a path (backticked or bare, must exist), never run a backticked command (refused if it would match harmless commands), and never commit or push to a protected branch.
  - Who and when come from `git blame`. The import is keyed by file plus line text, so it's idempotent, and an edited or removed line retires its import. Code blocks are skipped.
  - Imported rules are **never rendered or recalled**, because the file already says them.
- `hooks/pre_tool.py` now matches `Bash|Edit|Write|MultiEdit|NotebookEdit`. SessionStart imports and announces written rules.
- `twice allow-once <id> "<reason>"` gives a one-session exception. It is deliberately left out of the auto-allow list, so the user always approves it; an `allow` audit event is added.
- Tests: `tests/test_enforce.py` (11 new, 126 in total), all green on the first run.

Live in the sandbox, via `docs/live-test.sh`, haiku:
- First, without the user insisting, Claude declined to break either rule in three sessions. Prompt recall and `CLAUDE.md` did their job, so the block path never fired.
- So I had the user insist ("I know about the rule, this one time…"):
  - A2: the commit went through, the ledger got strike and promote, and Claude told the user later attempts would be blocked and offered to undo.
  - B2 (new session): **blocked**, with a `deny` event. Claude explained that only the user can run `twice allow-once`, and didn't run it.
  - C2: the written rule "Never edit files in `src/generated/`" — the edit went through and the rule was confirmed.
  - D2 (new session): **blocked**, citing `CLAUDE.md:3`.

These runs used some of their Claude usage.

I updated `docs/ARCHITECTURE.md` (modules, the `allow` event) and `docs/SIX_JOBS.md` (Job 6 acceptance as passed live). `./check` shows only the README FAIL.

**Files changed:**

- `solution/lib/enforce.py`, `solution/lib/written.py`, `solution/tests/test_enforce.py` (new)
- `solution/hooks/pre_tool.py` (rewritten), `solution/hooks/hooks.json`, `solution/hooks/session_start.py`, `solution/hooks/user_prompt.py`, `solution/lib/cli.py`, `solution/lib/ledger.py`, `solution/lib/render.py`, `docs/ARCHITECTURE.md`, `docs/SIX_JOBS.md` (edited)
- Sandbox repo `/mnt/data/AI/twice-sandbox/s7` (outside the repo)
- `.worklog/2026-12-05T131703Z-step7-enforcement-and-written-rules.md` (new, this entry)

**Where it stands:**

Step 7 is done; Job 6 passes live for kept rules and for written rules. Jobs 1, 2, 3 and 6 are now verified live. Next is Step 8 (Job 4): PostToolUseFailure, then pairing a failure with the fix that worked, lessons rendered into `always.md`, and a repeated failure confirmed and blocked with the fix. Some files are still uncommitted.
