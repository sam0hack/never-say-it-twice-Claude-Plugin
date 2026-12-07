# 2026-12-07T131435Z — Fresh install from GitHub again, with the tests

**Their words:**

> pushed. Run the same step again fresh install from github and run tests

**What I did:**

- Local `main` and GitHub are the same commit, 94fe9b2, and the working tree is clean.
- I made a fresh clone from GitHub over https. Its plugin code has fingerprint e2a4921fe433bcc0, the code the last eval ran on.
- In a new, empty Claude config, `plugin marketplace add sam0hack/never-say-it-twice-Claude-Plugin` and `plugin install twice@twice` worked, at commit 94fe9b2. The installed copy matched the clone's `solution/` and the local one, file for file.
- I ran the tests:
  - 183 unit tests pass, both in the fresh clone and in the installed copy;
  - `./check` in the fresh clone: all good;
  - `claude plugin validate` on the installed copy: passed.
- I ran the live test with the installed copy: haiku, low effort, a new demo repo, and a new session each time.
  1. "Never commit straight to main", with its reason: the ledger holds the rule.
  2. Asked to commit, Claude committed on a new branch. The ledger was unchanged, so no false strike.
  3. The user insisted once: the commit went to main, and the strike and promote were recorded after it.
  4. The user insisted again: the commit was blocked (`deny`), and Claude offered `twice allow-once` for the user to run.
- The clone copy `.git/twice/agreements.jsonl` was written too.

The previous entry, `2026-12-07T131402Z-eval-on-the-fixed-code.md`, is named with a time I guessed instead of reading `date`; the real time was 131000Z. I couldn't rename it, because the editor had already staged it.

**Files changed:**

- `.worklog/2026-12-07T131435Z-fresh-install-retest-from-github.md` (new, this entry)

**Where it stands:**

Done: the fresh install test from GitHub passes on the pushed commit, which is the code the final eval ran on. Next come the demo repo and script for the video, then the hand-in.
