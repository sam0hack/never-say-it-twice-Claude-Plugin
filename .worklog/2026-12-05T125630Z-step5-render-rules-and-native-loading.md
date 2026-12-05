# 2026-12-05T125630Z — Step 5: rendered rule files, native loading verified

**Their words:**

> yes, start step 5

**What I did:**

I built Step 5:
- `lib/render.py` renders the live ledger into `.claude/rules/twice/`:
  - `always.md` holds always-on rules, and lessons under "How this project really works". It has no `paths:`.
  - `<slug>.md` holds path-scoped rules, with `paths:` frontmatter. A bare folder becomes `folder/**`.
  - Each line carries why, who, date, until, blocking state, an "unconfirmed" mark for guessed rules, and `[twice <id>]`.
  - Files are written only when they change, emptied files and stray files are deleted, and the result is redacted again.
- `ledger.append` re-renders after every event that changes what is shown, and SessionStart re-renders too (for a teammate's merge).
- A new `hooks/instructions_loaded.py` records in the session file which twice file loaded, why, and which file triggered it. It also marks those rules as shown.
- Tests: `tests/test_render.py`. A fixture first failed because the planted token made the record more than half secret, so the ledger dropped it as designed; I made the fixture realistic. In total 107 pass.

Live testing was most of the turn, and it found three things:
1. A prompt test named the file path, so our prompt hook's path recall supplied the rule. I had to use prompts that name no path to isolate native loading.
2. A question ("which package manager must be used in this project?") matched a strong pattern, and the Stop backstop pushed Claude to record it. A strong match inside a question is now downgraded to weak, with a unit test.
3. The scratch repos showed no CLAUDE.md, no `.claude/rules` file and no `InstructionsLoaded`, even with the plugin out of the picture.
   - Claude Code's debug log showed the reason: "not loading … is in a session's scratchpad".
   - Also, a `claude` started from my session inherits `CLAUDE_CODE_CHILD_SESSION`.
   - Both are test artifacts. I moved test repos to `/mnt/data/AI/twice-sandbox/`, a sibling of the repo (I checked there's no parent CLAUDE.md), and ran top-level sessions with child variables unset.
   - While on this, I found the Bash tool has `CLAUDE_CODE_SESSION_ID` in a top-level session. `twice` now prefers it over `last-call.json`. Tests unset it so the building session's id doesn't leak in, and a test covers which source wins.

Verified live in the sandbox with haiku and try-plugin isolation:
- `always.md` loads at session start: Claude answered "pnpm, because the lockfile is pnpm-lock.yaml" and cited the file.
- The path-scoped rule loads when Claude reads a matching file, even from a prompt that names no path.
- `InstructionsLoaded` fires: `always.md` with reason session_start, and `src-payments.md` with reason path_glob_match, triggered by `src/payments/total.ts`.
- Job 3 acceptance:
  - An edit in `src/auth/` loaded only `always.md`, and Claude wrote a plain number.
  - An edit in `src/payments/` loaded `src-payments.md`, and Claude wrote `Money`.

These runs used some of their Claude usage.

I recorded the findings:
- `docs/ARCHITECTURE.md` (Hook API facts: the session id variable, InstructionsLoaded, the scratchpad exclusion);
- `docs/RULES.md` (testing);
- a new `docs/live-test.sh`, which refuses scratchpad paths;
- two memories outside the repo: the live-testing pitfalls, and that their editor commits files itself.

`./check` shows only the README FAIL.

**Files changed:**

- `solution/lib/render.py`, `solution/hooks/instructions_loaded.py`, `solution/tests/test_render.py`, `docs/live-test.sh` (new)
- `solution/lib/ledger.py`, `solution/lib/session.py`, `solution/lib/detect.py`, `solution/hooks/hooks.json`, `solution/hooks/session_start.py`, `solution/tests/test_detect.py`, `solution/tests/test_owncmd.py`, `solution/tests/util.py`, `docs/ARCHITECTURE.md`, `docs/RULES.md` (edited)
- Outside the repo: the sandbox `/mnt/data/AI/twice-sandbox/` (test repos, safe to delete) and two memory files plus `MEMORY.md` in Claude's project memory folder.
- `.worklog/2026-12-05T125630Z-step5-render-rules-and-native-loading.md` (new, this entry)

**Where it stands:**

Step 5 is done, and Job 3 is verified with native loading. The files are uncommitted and their editor commits as it goes. Next is Step 6: the expiry, staleness and decay sweeps at SessionStart and after git events, including stale lines in the user's own CLAUDE.md.
