# 2026-12-05T122127Z — Step 3: the `twice` command, auto-allowed

**Their words:**

> yes, go ahead

**What I did:**

I went to commit Step 2 and found it already committed by their editor (`17b01d2`). The tree was clean, so I made no commit. From then on I left committing to their editor, which kept committing files as I wrote them.

A live probe showed the Bash tool gets no session-id variable, so I designed around that: our PreToolUse hook writes `.twice/last-call.json` just before it allows a `twice` call.

I built Step 3:
- `lib/cli.py` (with `bin/twice` as a thin wrapper):
  - `add` validates every record: what, why and quote are required; it needs a scope or `always`; `breaks` patterns that would hit harmless commands or the whole repo are refused; an `until` that is already true is refused; merge rules carry metadata.
  - `add` also sets `who` from git config and the session from `last-call.json`, extracts referents, refuses near-duplicates with three options, and handles `supersedes`.
  - Also `confirm` (strike and promote), `skip`, `learn` (a dead-end that supersedes an earlier lesson for the same command), `retire`, `revive`, `list`, `why`, `review` and `status`.
- `lib/owncmd.py`: a strict check that a command is exactly our own `twice` call, parsing heredocs the way bash does.
- `hooks/pre_tool.py`: auto-allows that check's matches; denies malformed `twice` write calls with the correct form.
- `lib/referents.py`, `lib/session.py`, `paths.user_name`.
- `skills/twice/SKILL.md`, the PreToolUse wiring in `hooks.json`, and a standing line at SessionStart.
- A `merge:` rule whose branch doesn't exist yet now waits instead of going stale.

Tests: 19 new, 78 in total.
- Bugs the tests caught: a trailing period captured in "make release." and npm script names, and a non-raw docstring with a `\ ` escape.
- The `who` fallback test now isolates the global git config.

Live tests on a scratch repo with try-plugin isolation, haiku, and no `--allowedTools`, so only our hook could allow Bash. The prompt was "let's never commit straight to main … because CI has to run …":
- Run 1 worked: the record was kept without a prompt.
- Run 2 failed. Claude had chained `git branch -a && …; twice add --help`, and it later appended `twice list` after the heredoc. Our guard rightly refused both, and Claude Code's own scanner then flagged the JSON braces.
- My skill example also taught a `git push … main` regex that missed `git commit`.

Fixes: the skill now says to run `twice` as its own command and gives the commit/push-on-main example. The guard accepts plain `twice` lines after the heredoc and the `cat <<'EOF' | twice add` form. Malformed write calls are denied with the exact fix.

After the fixes, 6 of 6 runs kept exactly one rule with who "Sam Example", tasks commit/push, breaks `\bgit\s+(commit|push)\b` on branch `main`, the user's quote and the session id. None was refused. These runs used a modest amount of their Claude usage.

I updated `docs/ARCHITECTURE.md` with the new modules, `last-call.json` and the auto-allow and deny behaviour. `claude plugin validate` passes, and `./check` shows only the README FAIL.

**Files changed:**

- `solution/lib/cli.py`, `solution/lib/owncmd.py`, `solution/lib/referents.py`, `solution/lib/session.py`, `solution/hooks/pre_tool.py`, `solution/skills/twice/SKILL.md` (new)
- `solution/tests/test_cli.py`, `solution/tests/test_owncmd.py`, `solution/tests/test_referents.py` (new)
- `solution/bin/twice`, `solution/hooks/hooks.json`, `solution/hooks/session_start.py`, `solution/lib/paths.py`, `solution/lib/expiry.py`, `solution/tests/test_expiry.py`, `solution/tests/test_step1.py`, `docs/ARCHITECTURE.md` (edited)
- `.worklog/2026-12-05T122127Z-step3-twice-command-and-auto-allow.md` (new, this entry)

**Where it stands:**

Step 3 is done, and its exit test passes live. Some of these files were already committed by their editor; the rest are uncommitted. Next is Step 4: UserPromptSubmit spotting agreements and corrections in indirect wording, and the Stop backstop with a regex fallback, so capture doesn't depend on Claude noticing by itself.
