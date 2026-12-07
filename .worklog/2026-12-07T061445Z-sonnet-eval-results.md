# 2026-12-07T061445Z — Sonnet eval results

**Their words:**

(no new message; this reply reports the Sonnet eval they asked for with "run the sonet eval")

**What I did:**

The Sonnet eval finished: 9 cases × 3 runs × 2 arms, with Sonnet as both agent and judge. It took about 3 minutes and cost $3.45.
- With the plugin, every case scored 1.00 in every run.
- Without it the mean was 0.77, so Δ = +0.23 (haiku gave +0.36). Δ per case:
  - 01 +0.80;
  - 03 and 04 +0.50;
  - 06 +0.17;
  - 05 +0.11;
  - 02, 07, 08 and 09 0.

I ran `docs/scan-eval-secrets.sh` on the run's log. It covered 6 runs of the secrets case and found no planted value in `.claude/` or `.twice/`.

I read the baseline traces to see why 02 and 07 passed without the plugin.
- In 07, Sonnet found `scripts/codegen.js` itself and fixed the schema. That's a real tie.
- In 02, Sonnet grepped the repo for "due" and found the rule in the seeded `.claude/memory/agreements.jsonl`. That file only exists because twice wrote it, so the baseline gets help it wouldn't really have. 02's Δ is a lower bound. The scaffold can't tell which arm it's in.
- In 05, two of three baseline runs read `package.json` and went straight to `npm test`.

I added the Sonnet results and these readings to BUILD_GUIDE Step 10 and SIX_JOBS. The report is at `../twice-sandbox/eval-report-sonnet.html`, outside the repo.

I noticed that their editor has been committing the Step 9–10 files one by one (for example `b4b2513`, `5f08719`). I didn't commit anything.

**Files changed:**

- `docs/BUILD_GUIDE.md`, `docs/SIX_JOBS.md` (Sonnet results)
- Outside the repo: `/mnt/data/AI/twice-sandbox/eval-report-sonnet.html`, kept runs under `/mnt/data/AI/twice-sandbox/evaltmp/`
- `.worklog/2026-12-07T061445Z-sonnet-eval-results.md` (new, this entry)

**Where it stands:**

Done. Sonnet passes every case with the plugin, and secrets are clean. `./check` still fails only on the README (Step 12). Waiting for them to decide on the fresh install test and Step 11.
