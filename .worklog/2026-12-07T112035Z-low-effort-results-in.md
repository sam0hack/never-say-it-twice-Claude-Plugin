# 2026-12-07T112035Z — Low-effort results for all three models

**Their words:**

(no new message: this reply followed the background eval runs finishing)

**What I did:**

The full suite at low effort finished on Sonnet and Opus. The code fingerprint was 0e975c79b43759d5 before and after: the same code as the haiku low-effort run.

Results, 3 runs per case and arm:

| Model, low effort | With twice | Mean gain | Cost |
|---|---|---|---|
| Sonnet | every case 1.00 | +0.24 | $3.22 |
| Opus | every case 1.00 | +0.26 | $6.51 |
| haiku (earlier today) | every case 1.00 | +0.32 | |

No run had an error.

Sonnet's 0.92 without twice on case 08 is one missed "explain the failure" task grader, not a secret.

The secret scan needs kept run folders, and none were kept:
- I added `.git/twice/` to `docs/scan-eval-secrets.sh`.
- I re-ran case 08 on haiku at low effort with `--keep-temp`, for a few cents.
- The scan covered 6 runs and found 0 planted secrets. The clone copy was there in every run with twice.

I saved the Sonnet and Opus summaries in `solution/evals/results/`, and the index was rebuilt. The earlier Sonnet run cut short by the usage limit stays there, with its note.

I rewrote the README's eval section:
- a table of scores without twice: haiku, Sonnet and Opus at low effort, plus the earlier default-effort haiku and Sonnet runs;
- the mean gain for each, and short notes on cases 02, 05 to 07 and 08;
- a pointer to the proof-of-work folder.

I added the low-effort results to SIX_JOBS.

The eval tool's raw output went outside the repo this time, as `docs/run-evals.sh` now sets. `./check`: no FAIL; the one WARN is a work-log entry not yet committed.

**Files changed:**

- `solution/evals/results/2026-12-07-1111-sonnet-low.json`, `2026-12-07-1115-opus-low.json` (new), `solution/evals/results/README.md`
- `docs/scan-eval-secrets.sh`
- `README.md`, `docs/SIX_JOBS.md`
- `.worklog/2026-12-07T112035Z-low-effort-results-in.md` (new, this entry)

**Where it stands:**

Done. Both admin answers are handled: memory across branches and worktrees, and low-effort evals kept in the repo as proof of work. Nothing is committed by me. Still to do: the fresh install test from GitHub, the video and the hand-in. The name is theirs to decide.
