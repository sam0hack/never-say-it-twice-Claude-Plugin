# 2026-12-08T113912Z — Low-effort evals on the pushed code, started

**Their words:**

> commited and pushed, run the eval again only low effort models

**What I did:**

I checked the push:
- local and GitHub are the same commit, 000a079, and the working tree is clean;
- the plugin code fingerprint is a38d9ff14d4a5a98, the code with the version at 0.1.1.

I started the full eval suite in the background at low effort (`CLAUDE_CODE_EFFORT_LEVEL=low`), 3 runs per case and arm, judged by Sonnet. It runs on haiku, then Sonnet, then Opus, one after another. Run in parallel, the account's usage limit had cut an earlier Sonnet run short. The raw results go to the sandbox folder outside the repo, and the script prints the fingerprint after each model.

**Files changed:**

- `.worklog/2026-12-08T113912Z-low-effort-evals-started.md` (new, this entry)

**Where it stands:**

Not finished: the three runs are going (about 11 minutes in all, about $10 at the earlier runs' costs). When they finish, I'll save the summaries to `solution/evals/results/` and update the eval figures in the README and docs. I didn't commit or push.
