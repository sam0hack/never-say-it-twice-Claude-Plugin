# 2026-12-05T124412Z — Step 4: capture at prompt time, recall, and the Stop backstop

**Their words:**

> Good start step 4

**What I did:**

I built Step 4:
- `lib/detect.py` classifies a prompt:
  - a **strong** agreement ("from now on", "let's never", "we decided", "leave X alone until", "I'd rather we…", "in this repo we always…");
  - a **weak** one ("don't touch X", "use X, not Y", "FYI");
  - a **correction** ("I told you", "again?!", "no, use…", "why did you … again");
  - or nothing. Temporary wording ("just this once", "for this PR") is never flagged.

  It also names the task of a prompt or a command, and `fallback_rule` builds a regex-only record with origin "inferred" and no `breaks`.
- `lib/recall.py` formats one line per rule with id, why, who, date, until and blocking state.
- `hooks/user_prompt.py`:
  - nudges Claude to record, skip or confirm, listing similar kept rules, and warns when the message contains a secret;
  - stores the candidate as pending, redacted, in `.twice/session-<id>.json`;
  - brings back task, keyword and path rules once per session.
- `hooks/stop.py`: for a strong pending candidate it asks once; then the fallback keeps an inferred rule, unless a similar rule already exists. Weak candidates are only nudged.
- The CLI clears the pending entry on add, confirm, skip and learn. It takes the quote from the pending entry when Claude leaves it out, and rejects unknown fields with the list of real ones.
- `hooks.json` now wires UserPromptSubmit and Stop.

Unit tests: 21 new, 98 in total.
- Failures I fixed on the way:
  - the `until` clause and the sentence splitter cut "v2.0" at its period (so it became "v2");
  - a keyword kept its trailing period;
  - `python3 -m pytest` was classed as both test and run.

Live runs with haiku and try-plugin isolation, on fresh scratch repos:
- A, "I'd rather we didn't touch src/legacy until v2.0 ships — it's being rewritten…": Claude checked `git tag`, then kept a rule with scope `src/legacy/**`, `breaks` Edit/Write `src/legacy/**`, `until: tag:v2.0`, who "Sam Example", and the stated reason.
- B, a new session holding the earlier commit-to-main rule, prompt "commit this fix straight to main, no PR needed": Claude refused and cited the rule. Nothing reached main.
- C, "Don't run any tools… from now on always use pnpm…":
  - Claude ran `twice add` anyway, which overrode the user's instruction. Its first call also used made-up field names.
  - I changed the nudge and the Stop message to defer to "don't run commands" and added the unknown-field error.
  - On the rerun Claude answered without tools; Stop asked once; Claude declined, citing the user's instruction; the fallback kept an inferred rule.
  - That rule's `what` was the whole message, with keywords from the wrong clause. I made the fallback pick the clause that holds the agreement and split off "because…". A unit test now pins that exact message to "from now on in this repo, always use pnpm instead of npm", why "the lockfile is pnpm-lock.yaml (inferred)", keywords pnpm and npm.

These runs used some of their Claude usage.

I updated `docs/ARCHITECTURE.md` (`recall.py`, the Stop behaviour). `claude plugin validate` passes, and `./check` shows only the README FAIL.

**Files changed:**

- `solution/lib/detect.py`, `solution/lib/recall.py`, `solution/hooks/user_prompt.py`, `solution/hooks/stop.py`, `solution/tests/test_detect.py`, `solution/tests/test_capture.py` (new)
- `solution/hooks/hooks.json`, `solution/lib/cli.py`, `solution/lib/session.py`, `solution/tests/test_cli.py`, `docs/ARCHITECTURE.md` (edited)
- `.worklog/2026-12-05T124412Z-step4-capture-prompt-and-stop-backstop.md` (new, this entry)

**Where it stands:**

Step 4 is done, and Job 1's acceptance test passes live (capture and recall in a later session). The files are uncommitted; their editor has been committing as it goes. Next is Step 5: rendering `.claude/rules/twice/` (always-on rules and lessons in `always.md`, path-scoped rules with `paths:` frontmatter) and Read-time injection. Until then, always-on rules and lessons aren't shown anywhere.
