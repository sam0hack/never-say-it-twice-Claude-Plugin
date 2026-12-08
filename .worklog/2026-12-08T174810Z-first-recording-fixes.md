# 2026-12-08T174810Z — What went wrong in the first recording, and the fixes

**Their words:**

> i try to record the video but it seems not good this is until scane 5. check claude responses on mac [removed]

**What I did:**

I read their copy of the Mac session: scenes 1 to 5, Claude Code 2.1.339, Sonnet. I compared it with the script and found:
- **Auto mode was on** ("Allowed by auto mode"). After the block in scene 3, auto mode approved Claude's own `twice allow-once` without asking them, and the README commit went to main. The script's point, "only you can make an exception", came out the other way round.
- **`allow-once` lifted the rule for the rest of the session**, and Claude said so on camera ("despite the name").
- **Claude's first `twice add` in scene 1 was refused by twice**, which showed as "permission denied" before Claude retried. The screen copy is cut short, but it was most likely all three rules in one command, which twice's check didn't accept.
- **Scene 4:** "v1.2.0 has shipped. Tag it." made Claude ask which commit shipped.
- **`!` output:** they typed the `cat` line without the `!`, so it went to Claude. Claude also commented on each `!` output, and after `twice enforce` it said the hook showed `&lt;`. I checked: twice prints plain `<` and `>`, so the escaping comes from how Claude Code passes `!` output to Claude.

I fixed the plugin:
- I reproduced the auto-mode problem first: in a copy of the demo repo, headless auto mode ran `twice allow-once` without asking. Now the PreToolUse hook answers `ask` for any `twice allow-once`. Rerun the same way, the exception was not recorded.
- `allow-once` now lets one call through. The exception is used up once that call has run, and a refused or failed call leaves it. The message and the help say so.
- twice's own-command check now accepts several `twice add` heredocs in one command. Unquoted or foreign heredocs are still refused.
- Tests: new cases for all three. All 185 tests pass, and `./check` shows no FAIL.

I updated the script: start with `--permission-mode manual`, check that the footer doesn't say auto mode, type `!` lines exactly, cut Claude's comments on `!` output, and the scene 4 prompt is now "v1.2.0 has shipped from the current commit on main. Tag it." I updated the README, ARCHITECTURE, SIX_JOBS and BUILD_GUIDE to match.

I rehearsed the whole script again (Sonnet, low effort): every scene went as scripted. Scene 1 recorded all three rules in one command. Scene 4 tagged without asking.

The plugin fingerprint is now fee05e7ff77782b9. I started a haiku low-effort eval on it in the background.

**Files changed:**

- `solution/hooks/pre_tool.py`, `solution/lib/enforce.py`, `solution/lib/cli.py`, `solution/lib/owncmd.py`
- `solution/tests/test_enforce.py`, `solution/tests/test_owncmd.py`
- `docs/demo/SCRIPT.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/SIX_JOBS.md`, `docs/BUILD_GUIDE.md`
- `.worklog/2026-12-08T174810Z-first-recording-fixes.md` (new, this entry)

**Where it stands:**

Not finished: the haiku eval is running, and the README's eval note still describes commit 000a079 until it's done. They need to commit and push these fixes, then pull on the Mac before recording again. I didn't commit or push.
