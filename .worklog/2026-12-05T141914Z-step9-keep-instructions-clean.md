# 2026-12-05T141914Z — Step 9: keep the instructions clean (Job 5); all six jobs now verified live

**Their words:**

> yes

**What I did:**

I built Step 9:
- `lib/subject.py`, with two separate questions:
  - *same subject* (lightly stemmed words, so installs = installing; at least 2 shared words covering half of the shorter text);
  - *says the same* (high overlap and the same order and polarity of the shared words, with negation measured within 2 words in the same clause).
- `lib/instructions.py` gained `lines()` (prose and bullets, not headings, frontmatter or code), `same_subject_lines()`, `duplicate_lines()`, `long_files()` (over 200 lines), `blame_date()`, and `outdated_by()` (a line git blame shows is not newer than a kept rule on the same subject, and doesn't say the same thing).
- `twice add` now prints the same-subject lines from the user's instruction files, with "edit that line in place; don't add a second line". The skill says the same.
- `lib/render.py` skips rules that a line in the user's files already says, so there are no duplicates; the ledger keeps their provenance.
- SessionStart has a hygiene section: outdated lines, duplicate lines, long files.
- PostToolUse now also fires on Edit/Write/MultiEdit. An edit to CLAUDE.md, AGENTS.md or `.claude/rules/**` re-imports written rules and re-renders at once.
- Tests: `tests/test_clean.py`, 144 in total.

Bugs found on the way:
- My first `says_the_same` used overlap, so "Use yarn for installs" counted as saying the same as "Use pnpm, not yarn, …" (the contradiction case). Three tests failed. I made it check order and negations.
- Then live testing showed the negation count was too blunt. Claude's in-place rewrite "Use pnpm for installs." would not have counted as the same as the kept rule, because of the extra "not yarn". I switched to per-word polarity, which at first spanned too far ("not" reached "installing" across a comma). It's now clause-bounded, within 2 words.
- The outdated check compared git's whole-second time with `<`. It's now `<=`.

Live in the sandbox (`s9`, `docs/live-test.sh`, haiku), 2/2:
- `CLAUDE.md` said "Use yarn for installs." The user said "We switched to pnpm last week. From now on use pnpm, not yarn, for installing dependencies."
- Claude kept the rule (who Sam Example), and `twice add` pointed at `CLAUDE.md:3`.
- Claude rewrote that line in place to "Use pnpm for installs.", with no second line and no yarn line left.

These runs used some of their Claude usage.

I updated `docs/ARCHITECTURE.md` (`subject.py`, the PostToolUse instruction-edit re-render) and `docs/SIX_JOBS.md` (Job 5 passed live, how the parts fit). `./check` shows only the README FAIL. A hygiene scan of this repo's own CLAUDE.md finds no false duplicates.

**Files changed:**

- `solution/lib/subject.py`, `solution/tests/test_clean.py` (new)
- `solution/lib/instructions.py`, `solution/lib/render.py`, `solution/lib/cli.py`, `solution/hooks/session_start.py`, `solution/hooks/post_tool.py`, `solution/hooks/hooks.json`, `solution/skills/twice/SKILL.md`, `docs/ARCHITECTURE.md`, `docs/SIX_JOBS.md` (edited)
- Sandbox repo `/mnt/data/AI/twice-sandbox/s9` (outside the repo)
- `.worklog/2026-12-05T141914Z-step9-keep-instructions-clean.md` (new, this entry)

**Where it stands:**

Step 9 is done. All six jobs have now passed live: 1, 2, 3, 4, 5 and 6. Steps 1–9 were done on Saturday, against a plan of 0–3. About 11 files are uncommitted. Next per the guide is Step 10: an eval suite with `claude plugin eval`, a with/without ablation and a secrets case. Then the extensions, the README (the last `./check` FAIL), the video and the hand-in.
