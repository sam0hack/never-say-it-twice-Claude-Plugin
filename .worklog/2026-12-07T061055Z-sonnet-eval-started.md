# 2026-12-07T061055Z — Sonnet eval run started

**Their words:**

> run the sonet eval

**What I did:**

I started the full eval suite in the background with Sonnet as the agent: 9 cases, 3 runs each, with and without the plugin, judged by Sonnet. I used the same settings as the haiku run, plus a $15 cost ceiling. Kept runs go to `../twice-sandbox/evaltmp/`, and the report goes to `../twice-sandbox/eval-report-sonnet.html`, outside the repo because it holds this machine's paths. It's still running; I'll report the scores and run the secrets scan when it finishes.

**Files changed:**

- `.worklog/2026-12-07T061055Z-sonnet-eval-started.md` (new, this entry)
- Outside the repo: eval run folders under `/mnt/data/AI/twice-sandbox/evaltmp/`

**Where it stands:**

Not finished: the eval is running. Nothing is committed; Steps 9–10 are still waiting for their OK to commit.
