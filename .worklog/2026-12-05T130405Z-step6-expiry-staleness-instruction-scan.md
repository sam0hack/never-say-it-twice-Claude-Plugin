# 2026-12-05T130405Z — Step 6: rules end on their own; stale instruction lines get fixed in place

**Their words:**

> yes and start step 6

**What I did:**

I built Step 6:
- `lib/sweep.py`: for each live rule, it checks the `until` condition and then the rule's referents. It appends `retire` or `stale` events without re-rendering each one, then renders once. It's idempotent.
- `lib/instructions.py` scans the project's own `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md`, `AGENTS.md`, nested `CLAUDE.md` (depth 3, at most 20, skipping node_modules and the like) and `.claude/rules/**`, except twice's own folder.
  - It reports a line when it names a path that git history shows once existed but is now gone, with "now at …?" when a file with the same name exists elsewhere. Outside git, a path counts only if its first folder exists.
  - It also reports an npm/pnpm/yarn/bun script missing from the nearest `package.json` (package-manager builtins ignored), and a make target missing from the Makefile.
- `hooks/session_start.py` (rewritten):
  - runs the sweep, re-renders, and reports endings and stale lines to Claude;
  - gives the user a one-line `systemMessage`;
  - on `compact`, re-injects the task/keyword rules this session had shown;
  - counts sessions for decay.
- A new `hooks/post_tool.py` (Bash, wired in `hooks.json`) re-runs the sweep after git tag, merge, pull, checkout, rm, mv and similar commands.
- Decay: `.twice/usage.json` counts sessions, and is marked when a rule surfaces at prompt time or its file loads (not the every-session `always.md` load). `twice review` lists rules unused for 10+ sessions; nothing is retired automatically.

Tests: 9 new, 116 in total. A trailing period leaked into the reported "make deploy." and I fixed it. A scan of this repo's real `CLAUDE.md` took 3 ms with no findings.

Live in the sandbox, via `docs/live-test.sh`, haiku with try-plugin isolation:
- (a) A rule "don't touch src/legacy until v1.2.0 ships". Claude ran `git tag v1.2.0` and said in the same session that the rule had ended because the tag exists. The rendered file disappeared, and the ledger now holds rule then retire.
- (b) `CLAUDE.md` said "run unit tests with `npm run test:unit`", and a later commit renamed the script to `test`. Asked to "Run the unit tests", Claude flagged the line, but the first wording ("propose an in-place edit") made it ask in chat instead of editing.
  - An automated grader might never answer, so I changed it to "fix each line in place with the Edit tool (the user sees and approves the edit)".
  - Two reruns then both ran `npm test` and replaced the line in place, with no second line, and said what changed.

These runs used some of their Claude usage.

I updated `docs/ARCHITECTURE.md` (the SessionStart reporting, git-history precision, `sweep.py`). `./check` shows only the README FAIL, plus a WARN that the Step 5 work-log entry isn't committed yet.

**Files changed:**

- `solution/lib/sweep.py`, `solution/lib/instructions.py`, `solution/hooks/post_tool.py`, `solution/tests/test_sweep.py` (new)
- `solution/hooks/session_start.py` (rewritten), `solution/hooks/hooks.json`, `solution/hooks/user_prompt.py`, `solution/hooks/instructions_loaded.py`, `solution/lib/session.py`, `solution/lib/cli.py`, `solution/tests/test_step1.py`, `docs/ARCHITECTURE.md` (edited)
- Sandbox repos `/mnt/data/AI/twice-sandbox/s6a`, `s6b` (outside the repo)
- `.worklog/2026-12-05T130405Z-step6-expiry-staleness-instruction-scan.md` (new, this entry)

**Where it stands:**

Step 6 is done; Job 2 passes live, for both the tag case and the "code moved" case. Steps 5 and 6 aren't committed: their editor didn't commit them this time, so I've offered to. Next is Step 7, enforcement: `breaks` checked in PreToolUse, strikes, promotion, the deny with provenance, and written CLAUDE.md rules counting as the first signal.
