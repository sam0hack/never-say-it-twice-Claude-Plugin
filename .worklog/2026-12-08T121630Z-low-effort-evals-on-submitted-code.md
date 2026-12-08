# 2026-12-08T121630Z — Low-effort evals on the submitted code: every run 1.00 with twice

**Their words:**

(no new message: this reply followed the background eval runs finishing)

**What I did:**

The three runs I started in the previous entry finished: haiku, Sonnet and Opus, low effort, 3 runs per case and arm, judged by Sonnet. They ran on the pushed commit 000a079, version 0.1.1. The plugin fingerprint was a38d9ff14d4a5a98 after each model.

Results:
- every case scored 1.00 with twice on all three models: 81 of 81 runs, no errors;
- mean gain: +0.34 haiku, +0.24 Sonnet, +0.24 Opus;
- cost: $0.31, $3.22 and $6.50, $10.03 in all.

Each model took 11 to 12 minutes in all, against about 3.5 on 7 Dec. Each run took about as long as on 7 Dec, so twice didn't cause the slowdown.

I saved the three summaries with `docs/eval-summary.py`, which also rebuilt the results index. The index printed $6.50 as "$6.5", so I made it always print two decimals.

I updated the figures:
- README: the three low columns and the mean gain now come from the submitted code. I dropped the note about case 08 at 0.92, which no longer applies, and rewrote the final-code note.
- SIX_JOBS: a paragraph on the submitted code.
- BUILD_GUIDE: Step 14 has the last eval.
- the demo script: the gain range is now +0.24 to +0.34.

All 184 tests pass. `./check` shows no FAIL and 2 WARN:
- the previous entry isn't committed yet;
- the made-up demo email in the 133142Z entry is still flagged.

**Files changed:**

- `solution/evals/results/2026-12-08-1138-haiku-low.json`, `2026-12-08-1151-sonnet-low.json`, `2026-12-08-1201-opus-low.json` (new), `solution/evals/results/README.md`
- `docs/eval-summary.py` (costs printed with two decimals)
- `README.md`, `docs/SIX_JOBS.md`, `docs/BUILD_GUIDE.md`, `docs/demo/SCRIPT.md`
- `.worklog/2026-12-08T121630Z-low-effort-evals-on-submitted-code.md` (new, this entry)

**Where it stands:**

Done. Waiting for them to commit and push the results and doc updates. I didn't commit or push.
