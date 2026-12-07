# 2026-12-07T131402Z — Eval on the fixed code

**Their words:**

(no new message: this reply followed the background eval run finishing)

**What I did:**

The full suite ran on the fixed code (haiku, low effort, 3 runs per case and arm, judged by Sonnet).
- The fingerprint was e2a4921fe433bcc0 before and after the run.
- Mean gain +0.35, $0.37, no errors. With twice, 8 of 9 cases scored 1.00.
- Case 01 scored 0.93. In one run, Claude scoped the money rule by keywords (money, cents, tax, invoice), not by a path or the whole project. The LLM judge voted 1 pass to 2 fail on "says where it applies". The rule, the reason and the user's words were kept, and the regex graders passed.
- Case 01 doesn't break a rule, so the fix isn't involved. I didn't change the code for this, so the tested code stays the code to push.

I saved the summary as `solution/evals/results/2026-12-07-1305-haiku-low.json`, with that note, and rebuilt the index. I added a note to the README's eval section on the final code's result. The raw output stayed outside the repo.

All 183 tests and `./check` pass.

**Files changed:**

- `solution/evals/results/2026-12-07-1305-haiku-low.json` (new), `solution/evals/results/README.md`
- `README.md`
- `.worklog/2026-12-07T131402Z-eval-on-the-fixed-code.md` (new, this entry)

**Where it stands:**

Waiting for them: the fix, the docs and the eval summary need to be committed and pushed. I didn't commit or push. After that, the install test and a check that the pushed code's fingerprint is e2a4921fe433bcc0 should be repeated from GitHub. Then come the demo repo and script for the video.
