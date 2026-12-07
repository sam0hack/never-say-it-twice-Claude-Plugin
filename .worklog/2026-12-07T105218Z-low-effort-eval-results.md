# 2026-12-07T105218Z — Low-effort eval results; the usage limit was hit

**Their words:**

(no new message: this reply followed the background eval run finishing)

**What I did:**

The low-effort evals finished, all on plugin code fingerprint 0e975c79b43759d5.
- **Haiku, low:** every case 1.00 with twice; mean gain +0.32; $0.35.
- **Sonnet, low:** cases 01 to 08 at 1.00 with twice. In case 09, two of three runs with twice, and every run without, stopped with "You've hit your 5-hour limit", the account's usage limit. That isn't a twice result. $3.23.
- **Opus, low:** every run hit the same limit, so there's no result. I didn't save it.

I saved summaries of the haiku and Sonnet runs in `solution/evals/results/`, with the usage limit noted on the Sonnet one, and rebuilt the index.

The eval tool had also written its raw output folders into `solution/evals/results/` (`aggregate-result.json`, `report.html`). The editor had already committed them. I deleted them from the working tree, because they hold prompts and paths. Git history still has them. `./check` passes.

I found that the work-log entries 092531Z, 104325Z and 104558Z are no longer on disk, the same as the six entries that vanished earlier. I didn't delete them, and I didn't recreate them.

**Files changed:**

- `solution/evals/results/2026-12-07-1042-haiku-low.json`, `2026-12-07-1048-sonnet-low.json` (new), `solution/evals/results/README.md`
- Deleted: the three raw `solution/evals/results/2026-12-07T10-*/` folders
- `.worklog/2026-12-07T105218Z-low-effort-eval-results.md` (new, this entry)

**Where it stands:**

Stopped: the usage limit was reached. Still to do:
- rerun Opus and Sonnet at low effort after the limit resets;
- put the low-effort results in the README and SIX_JOBS;
- find out what deletes new work-log files.

Nothing is committed by me.
