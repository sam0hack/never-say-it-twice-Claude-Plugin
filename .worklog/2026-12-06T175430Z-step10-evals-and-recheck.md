# 2026-12-06T175430Z — Step 10: eval suite with/without the plugin, plus a recheck of where we stand

**Their words:**

> yes step 10 only and after that we will recheck everything we did so far and are we on track or lost few things along the way.

**What I did:**

I built the Step 10 eval suite in `solution/evals/`: nine `claude plugin eval` cases.
- One case per job (two for Job 1: capture, and recall next session), plus a secrets case and a "just for today" case that should keep nothing.
- Each case has a `scaffold.sh` that builds a small git repo for a made-up user. "An earlier session" is seeded as ledger lines only, so the baseline has no memory.

I added two builder scripts: `docs/run-evals.sh` (runs the suite as a top-level process, outside `/tmp`) and `docs/scan-eval-secrets.sh` (greps every kept run for the planted fake secrets).

The pilots found problems in the plugin itself, which I fixed, each with a unit test:
- Claude Code reads `.claude/rules/` before SessionStart runs, so rules rendered at session start weren't seen until the next session (confirmed live). SessionStart now repeats rules it just rendered.
- A sandboxed shell broke recording: `twice` wasn't on PATH, heredocs couldn't make temp files, git was denied, and `.claude/` wasn't writable. I added:
  - the full path to `bin/twice` in the session note;
  - JSON as one argument (`twice add '{…}'`), which the guard auto-allows;
  - a git-free project root and `who`;
  - a `.twice/inbox/` queue that the next hook moves into the ledger.
- The Stop fallback kept "we've agreed that …" with "reason not stated". It now drops the lead-in and takes the reason from the user's next sentence.
- "Just for today" was treated as a rule. It's now temporary, and `twice add` refuses a rule that ends within a day.
- Failure learning took shell start-up noise as the error, kept an inline `node -e` as a fix, and counted twice's own full-path calls. Those are now ignored.

The eval sandbox (Claude Code 2.1.332) denies writes to all of `/tmp`, which overrode the run's own folder there. So Claude's Bash couldn't write the project and every command exited 1. Running with `TMPDIR` outside `/tmp` fixed it. I documented that in RULES and ARCHITECTURE.

Final run (haiku agent, sonnet judge, 3 runs per arm, $0.35):
- Every case scored 1.00 with the plugin. Without it the mean was 0.64 (mean Δ +0.36).
- Δ per case: 01 +0.80; 02, 03 and 04 +0.50; 05 and 06 +0.33; 07 +0.27; 08 and 09 0 (those two are guards).
- The secrets scan covered 6 runs of the secrets case and found no planted value in `.claude/` or `.twice/`.
- The HTML report is outside the repo, at `../twice-sandbox/eval-report-haiku.html`, because it holds this machine's paths.

All pilots and runs together used a little over $1 of their Claude usage.

I then rechecked the project against the brief and the plan; the findings are in my reply. In short: all six jobs and the evals are done, and `./check` fails only on the README. What's missing: the work since Step 9 is uncommitted, no fresh install test has been run yet, the Step 11 extensions aren't built, and everything so far was tested with haiku only.

151 unit tests pass, and `claude plugin validate` passes.

**Files changed:**

- New: `solution/evals/` (9 cases, `_lib/repo.sh`, `README.md`), `docs/run-evals.sh`, `docs/scan-eval-secrets.sh`
- Edited: `solution/hooks/session_start.py`, `post_tool.py`, `post_tool_failure.py`, `stop.py`, `user_prompt.py`
- Edited: `solution/lib/ledger.py`, `cli.py`, `owncmd.py`, `paths.py`, `detect.py`, `failures.py`, `render.py`
- Edited: `solution/skills/twice/SKILL.md`
- Edited tests: `solution/tests/test_cli.py`, `test_owncmd.py`, `test_failures.py`, `test_detect.py`, `test_render.py`
- Edited docs: `docs/ARCHITECTURE.md`, `docs/BUILD_GUIDE.md`, `docs/RULES.md`, `docs/SIX_JOBS.md`
- Outside the repo: sandbox repos and eval runs under `/mnt/data/AI/twice-sandbox/`
- `.worklog/2026-12-06T175430Z-step10-evals-and-recheck.md` (new, this entry)

**Where it stands:**

Step 10 is done and its exit is met: every case passes with the plugin, the baseline is clearly lower, and secrets are 100 %. Nothing is committed yet. Waiting for them to decide on committing, on a fresh install test, on a sonnet eval run, and on Step 11.
