# 2026-12-07T133317Z — Eval on the final code

**Their words:**

(no new message: this reply followed the background eval run finishing)

**What I did:**

The full suite ran on the code with both fixes, the break fix and the worktree fix: haiku, low effort, 3 runs per case and arm, judged by Sonnet.
- The fingerprint was d59e2bc7346f52d6 before and after the run.
- Every case scored 1.00 with twice. Mean gain +0.31, $0.32, no errors.

I saved the summary as `solution/evals/results/2026-12-07-1329-haiku-low.json` and rebuilt the index. I rewrote the README note on the final code to give this result, and kept a sentence on the one miss in the run between the two fixes.

`./check` shows no FAIL and 2 WARN:
- two work-log entries aren't committed yet;
- the previous entry (133142Z) contains an email address. It's the made-up demo commit address in the `example.invalid` domain, not a real one. The log rules say never to change an earlier entry, so I left it, and I'm telling them.

**Files changed:**

- `solution/evals/results/2026-12-07-1329-haiku-low.json` (new), `solution/evals/results/README.md`
- `README.md`
- `.worklog/2026-12-07T133317Z-eval-on-the-final-code.md` (new, this entry)

**Where it stands:**

Waiting for them:
- commit and push the fixes, the demo folder and the results;
- decide about the flagged demo address in the 133142Z entry.

After the push, I'll check the GitHub install against fingerprint d59e2bc7346f52d6. I didn't commit or push.
