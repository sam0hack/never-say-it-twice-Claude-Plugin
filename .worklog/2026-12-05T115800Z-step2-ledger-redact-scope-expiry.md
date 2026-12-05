# 2026-12-05T115800Z — Step 2: ledger, redact, scope, breaks, expiry

**Their words:**

> yes, commit both and start Step 2

**What I did:**

I tried to make the two commits they asked for, and the commit command stopped. Their git history already held 26 new commits, made under their account between 17:11 and 17:19 local time, one file per commit with generated messages. That looks like an editor's AI-commit tool, not something I ran. They covered all the docs, all of Step 1 and the work log, and the tree was clean. I made no commits and rewrote nothing.

I told them what I found while checking:
- the `admin-clarifications` work-log entry had been deleted before it was ever committed;
- commit `bdd4fb4` changed the quoted "Their words" in an earlier entry, which the work-log README asks people not to do.

I only flagged these; I changed nothing.

Then I built Step 2, library only:
- `lib/redact.py`:
  - known token shapes, PEM blocks, Authorization and Bearer headers, passwords in URLs, `--password` flags;
  - `KEY=value` with secret-ish key parts (so `max_tokens` stays readable);
  - natural phrasing ("the staging DB password is …"), long hex that isn't a git SHA, high-entropy mixed-case tokens;
  - literal values from the project's `.env*` files, held in memory only and skipping `.example`/`.sample`/`.template`.
- `lib/ledger.py`:
  - the only reader and writer of the ledger: locked append, redaction on every write, and a drop when a record is mostly secret;
  - replay into live/superseded/retired/stale state;
  - the twice rule: a rule is always born inject, can only block through `promote`, and `add_strike` promotes only with a checkable `breaks`, never for inferred rules.
- `lib/scope.py`: globs with `**` and `{a,b}`, task and keyword matching.
- `lib/breaks.py`: tool, path, command-regex and branch checks, including compound commands and env prefixes.
- `lib/expiry.py`: tag, merge (fast-forward-safe, master/main detection, a guard so an empty branch isn't counted as merged, stale when the branch is gone), date, and file missing/exists.

Tests: `tests/util.py` builds fake secrets at runtime, plus four new test files. The first run had 1 failure: "pw is <value>" wasn't caught. I added `pw` to the natural-phrasing pattern. Now all 59 tests pass. The redact self-test passes, `claude plugin validate` passes, and `./check` shows only the expected README FAIL; its secret scan is clean with the fixtures present.

I added `revive` and `until_meta` to `docs/ARCHITECTURE.md` to match the code.

I did not commit Step 2.

**Files changed:**

- `solution/lib/redact.py`, `solution/lib/ledger.py`, `solution/lib/scope.py`, `solution/lib/breaks.py`, `solution/lib/expiry.py` (new)
- `solution/tests/util.py`, `solution/tests/test_redact.py`, `solution/tests/test_ledger.py`, `solution/tests/test_scope_breaks.py`, `solution/tests/test_expiry.py` (new)
- `docs/ARCHITECTURE.md` (event table and record shape)
- `.worklog/2026-12-05T115800Z-step2-ledger-redact-scope-expiry.md` (new, this entry)

**Where it stands:**

Step 2 is done and tested, and not yet committed. I've asked whether to commit it. Next is Step 3: the `twice` command (add/confirm/skip/learn/retire/list/why/review) and the PreToolUse auto-allow, so Claude can record without a permission prompt.
