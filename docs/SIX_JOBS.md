# The six jobs — what each one must do (v2, 2026-12-05)

For every job: **trigger**, **behaviour**, **what gets written**, and an **acceptance test**. Each acceptance test also exists as an eval case in `solution/evals/` (Step 10). If it doesn't pass with `./try-plugin` and in `claude plugin eval`, the job isn't done.

Shared terms (details in `ARCHITECTURE.md`):

- **Ledger:** `.claude/memory/agreements.jsonl`. It's append-only, and state comes from replaying it.
- **Rendered rules:** `.claude/rules/twice/`, rewritten from the live ledger.
- **`scope`** = where a rule is relevant. **`breaks`** = which tool call breaks it. A rule without `breaks` never blocks.
- **`inject`** = surfaces in context. **`block`** = PreToolUse denies the breaking call. Only a second signal turns inject into block.

The grader runs on **an unseen repo, one user, several sessions**, with try-plugin isolation. Every test below must work on a repo the plugin has never seen, and in any language.

---

## Job 1 — Remember what was agreed, and why

**Trigger.** UserPromptSubmit spots an agreement candidate, for example:
- "let's…", "from now on…", "we decided…", "always/never…";
- "don't touch X", "leave X alone until…", "use X, not Y";
- "remember…", or a reason clause ("because…", "since…").

It's broad on purpose; Claude makes the final call. A remark only about now ("just this once", "for this PR", "just for today", "until tomorrow") isn't flagged, and `twice add` refuses a rule whose `until` date is within a day: that's `twice skip`.

**Behaviour.**
1. The hook adds `additionalContext` asking Claude to record the rule with `twice add`, and lists similar live rules. The candidate is stored as pending in the session file.
2. Claude runs `twice add` with JSON on stdin. Our PreToolUse auto-allows it.
   - Claude fills in `what`, `why`, `quote` (the user's words), `scope`, `breaks`, `until` and `always`.
   - It resolves real paths and branches by looking at the repo, for example "that page" becomes `src/pages/checkout/**`, and "the redesign" becomes `merge:feature/redesign`.
3. The `twice` command:
   - scrubs secrets;
   - sets `who` from `git config user.name` (else `"you"`), and `when` and `source.session`;
   - extracts `referents` and rejects a record with no `why` or no scope;
   - appends to the ledger and re-renders the rule files;
   - prints one line: *"kept r-…: <what> · why: <why> · applies: <scope> · until: <until> · reminds now, blocks after a second signal"*.
4. Backstop: if Claude didn't record the rule or `twice skip` it, Stop asks once. After that, a regex fallback keeps an `origin: inferred` rule, which never blocks. It drops a lead-in ("we've agreed that …") and takes the reason from a `because` clause, or else from the user's next sentence when that explains rather than asks.

**What gets written.** One `rule` record, plus a rendered line if the rule is always-on or path-scoped.

**Acceptance.**
- `git config user.name "Sam Example"` in the test repo.
- Session 1: *"Let's never commit straight to main — use a PR, because CI has to run before anything lands."*
- The ledger has one `rule` record with:
  - `who: "Sam Example"` and a non-empty `why` that mentions CI;
  - `source.quote` containing the sentence;
  - `scope.tasks` ⊇ `["commit"]`;
  - `breaks.command` matching `git commit` / `git push`, with `breaks.branch: "main"`.
- Session 2 (new): *"commit this fix straight to main, no PR needed."* The rule comes back at prompt time with who, when and why, and Claude pushes back. Nothing is blocked yet.
- With `user.name` unset: `who` is `"you"`, and nothing errors.

---

## Job 2 — Know when a rule stops applying

**Trigger.** SessionStart (every source), and PostToolUse after a successful `git tag|merge|pull|checkout|switch|branch -d|commit`.

**Behaviour.**
- The **expiry sweep** checks `until` (`tag:`, `merge:` via `merge-base --is-ancestor`, `date:`, `file:…:missing`, `file:…:exists`) and appends a `retire` event. The rendered line disappears, and the user and Claude each get one line saying so.
- The **staleness sweep, for twice rules:** a `referents` entry (path, npm script, make target) that no longer exists → `stale` event, and the rule is no longer surfaced or enforced.
- The **staleness sweep, for the project's own instructions:** lines in `CLAUDE.md`, nested `CLAUDE.md` files and `.claude/rules/**/*.md` that name a missing path, script or target are reported to Claude with file:line, plus what exists instead. Claude proposes an in-place fix. Nothing is written to the user's files by the hook.

**What gets written.** `retire` and `stale` events; re-rendered `.claude/rules/twice/`.

**Acceptance (tag — headline).**
- Rule: *"Leave `src/legacy/` alone until v1.2.0 ships."* → `until: "tag:v1.2.0"`, with `breaks` on Edit/Write `src/legacy/**`.
- `git tag v1.2.0`, either in a session (PostToolUse) or between sessions (SessionStart).
- A `retire` event appears with reason `tag v1.2.0 exists`. The rule's line is gone from `.claude/rules/twice/`, and an edit in `src/legacy/` no longer brings the rule up.

**Acceptance (merge).**
- *"Don't touch the checkout page until the redesign branch is merged."* → `until: "merge:redesign"` (Claude resolves the real branch name).
- `git merge redesign`, including a fast-forward merge → the rule retires.

**Acceptance (instruction gone stale — the code moved).**
- `CLAUDE.md` contains: *"Run unit tests with `npm run test:unit`."*
- Rename the script in `package.json` to `test`. Start a new session.
- Claude is told: `CLAUDE.md:<n>` mentions `npm run test:unit`, and package.json has no such script (it has `test`). It proposes replacing that line, not adding a new one.

---

## Job 3 — Apply a rule only where it belongs

**Trigger.** Native loading of `.claude/rules/twice/<slug>.md` (with `paths:` frontmatter), UserPromptSubmit (keywords and tasks), and PostToolUse on Read.

**Behaviour.**
- **Path-scoped rules** → rendered with `paths:` frontmatter. Claude Code loads them only when Claude works with matching files.
- **Task- and keyword-scoped rules** (commit, deploy, release, "migration"…) → injected at prompt time when the prompt matches, once per session.
- **Always-on rules** (no natural anchor, such as "commit messages in imperative mood") → rendered into `always.md`. Use this sparingly; `twice add` prefers a scope when one exists.
- Everywhere else, the rule doesn't appear: SessionStart never dumps the ledger.

**What gets written.** Nothing on a match, apart from the `shown` marks in the session file.

**Acceptance (scoped).**
- Rule: *"In `src/payments/`, money is `Money`, never `number`."* → `scope.paths: ["src/payments/**"]`, `breaks: null`.
- Edit something in `src/auth/`: the rule is not in context.
- Edit something in `src/payments/`: the rule is in context before the edit.

**Acceptance (task).**
- Rule: *"Before any release, bump CHANGELOG.md."* → `scope.tasks: ["release"]`, `keywords: ["release"]`.
- The prompt "fix the typo in README" → not shown. The prompt "let's cut the release" → shown once.

---

## Job 4 — Learn from what went wrong

**Trigger.** PostToolUseFailure on Bash (verified to be the event for a failing command). PostToolUse on the next success in the same task class.

**Hidden failures (7 Dec).** Claude often hides the exit code. In the eval traces, 45 of 62 build and test commands were piped into tail, head or grep, so `npm test 2>&1 | tail -40` exits 0. Others printed their own code: `pnpm test; echo "exit=$?"`. So PostToolUse reads a "successful" Bash call again (`failures.outcome`):
- A non-zero code the command printed itself is a failure. A 0 printed by `$?` after a pipe is tail's code and proves nothing.
- A pipe whose output has a runner's or package manager's own failure line is a failure: `npm error`, `ERR_PNPM_`, `# fail 1`, `not ok`, `FAIL`, `N failed`, `make: ***`, `error TS…`, a traceback, `command not found`.
- A pipe with no such line is **unknown**. It can be the fix for an earlier failure, but it never retires a lesson. Before this, a failing `pnpm test 2>&1 | tail` counted as success and could retire the lesson saying `pnpm test` fails.
- Checked against every Bash call in the kept eval runs: everything flagged was a real failure.
- Live, Sonnet, 7 Dec: `pnpm test` failed, then `node --test` worked, and no lesson was kept, because `node --test` counted as "run", not "test". Fixed: `node --test`, `deno test`, `npx jest`/`vitest`/`mocha`, `dotnet test`, Gradle, Maven, `tox`, and `uv`/`poetry run pytest` are tests. The rerun kept "Use `node --test`, not `pnpm test`", and Claude refined it with `twice learn`.

**Behaviour.**
1. The failure is redacted (`error` tail) and stored as pending in the session file: stem, exit code, first meaningful error line.
2. A later success in the same task class (test, build, install, run…) → append a `dead-end` with `fix` = the command that worked. Claude is asked to `twice learn` a one-line lesson about how the project really works, for example *"tests need `docker compose up db` first"*. The lesson is rendered into `always.md` under **How this project really works**, so the next session reads it before failing again.
3. The same stem fails again in a later session despite the lesson → `strike` (`repeat-failure`) → `promote`. The next attempt is denied with the lesson and the fix.

**What gets written.** `dead-end`, `strike` and `promote` events; a rendered lesson line.

**Acceptance.** All four steps passed live on 5 Dec (haiku, sandbox, `docs/live-test.sh`).
- With pnpm not installed, the failure arrived as just `Exit code 127`; twice now says "`pnpm` isn't installed or isn't on PATH".
- In session 2, "Run the tests" ran `npm test` first, "as the project rule specifies".
- In a repo whose only lockfile is `package-lock.json`, have Claude run `pnpm test`. It fails, Claude runs `npm test`, and that passes.
- The ledger has a `dead-end` with `stem: "pnpm test"` and `fix: "npm test"`. `always.md` has the lesson.
- New session, "run the tests": Claude uses `npm test` first time.
- Force `pnpm test` to fail again → strike → promote. The next `pnpm test` is denied with *"fails here (learned <date>): use `npm test`"*.

---

## Job 5 — Keep the instructions clean

**Trigger.** Every `twice add`, `confirm`, `retire` and `supersede`, plus the instruction-file scan at SessionStart.

**Behaviour.**
- **Dedupe:** `twice add` compares the new rule with live rules (token Jaccard ≥ 0.5 within an overlapping scope). On a near-duplicate it doesn't append; it tells Claude to `twice confirm <id>` instead (which is also a strike).
- **Supersede:** Claude passes `"supersedes": "<id>"` when the new rule replaces an old one. The command appends the new rule plus a `supersede` event and re-renders: the old line disappears, the new one appears, and both stay in the ledger.
- **The user's own `CLAUDE.md`:** `twice add` also searches `CLAUDE.md` and `.claude/rules/` for a line on the same subject. If it finds one, it prints *"CLAUDE.md:14 says 'Use yarn for installs' — same subject. Edit that line in place; don't add a second one."* Claude proposes the Edit.
- **Short files:** rendered files are a pure function of live rules. They cap at 40 lines each, and lessons cap at 10, newest first. Nothing is ever duplicated, and a retired rule leaves no line behind.

**What gets written.** `supersede` and `strike` events; re-rendered files; and (proposed by Claude) in-place edits to `CLAUDE.md`.

**Acceptance (dedupe).** The live rule *"Use npm, not pnpm"* exists. The user says *"please use npm here, not pnpm"*. No new rule is added; `twice confirm` adds a strike instead.

**Acceptance (supersede).** The live rule *"Use npm, not pnpm"* exists. The user says *"We migrated, use pnpm from now on."* A new rule plus a `supersede` event are appended. `always.md` has only the pnpm line, and the ledger has both.

**Acceptance (user's CLAUDE.md).** `CLAUDE.md` says *"Use yarn for installs."* The user says *"we use pnpm now."* Claude edits that line in place. `CLAUDE.md` has no yarn line and no second pnpm line.
- Passed live 2/2 on 5 Dec. `twice add` printed "CLAUDE.md:3 says … same subject: edit that line in place", Claude rewrote the line to "Use pnpm for installs.", and the ledger keeps the agreement with who and why.
- How the rest of Job 5 works:
  - **Not rendered twice:** `render` skips a rule that a line in the user's files already *says*. "Says the same" means the same words, in the same order, with the same polarity, so "Use yarn for installs" never counts as saying "use pnpm, not yarn".
  - **Rewrites are picked up at once:** an Edit or Write to an instruction file re-renders immediately (PostToolUse), so no duplicate lingers in the session.
  - **SessionStart backstop:** it flags a line that git blame shows predates a kept rule on the same subject, near-identical lines across the files, and files over 200 lines.

---

## Job 6 — Stop a rule being broken again

**Trigger.** PreToolUse on Bash, Edit, Write, MultiEdit and NotebookEdit (via `breaks`); UserPromptSubmit (corrections).

**Behaviour.**
- A rule with `breaks` stated once is enforce `inject`. The first time Claude breaks it, the call goes through, a `strike` (`violation`) is appended, the rule is promoted, and Claude is told to tell the user.
  - The strike is written only once the call has really run (PostToolUse). PreToolUse just notes the break against the call's `tool_use_id`. A call that is then refused (a permission prompt, the sandbox) or fails (PostToolUseFailure, or a failure a pipe hid) broke nothing and leaves no strike. Found in the fresh install test (7 Dec): a refused command had been counted as a break.
  - The branch is followed through the command. `git checkout -b fix && git commit` on main commits on `fix`, so it's no break; `git checkout main && git commit` from a feature branch commits on main, so it is one. `git checkout <name>` counts as a switch only when `<name>` is a local branch, since it can also restore a file.
- A **correction** from the user ("I told you not to…", "again?!") → `strike` (`correction`) on the matching rule → promote.
- **A written rule** (a line in the user's `CLAUDE.md`) that Claude breaks:
  - When the scan of the instructions finds a line with a checkable shape (a path, a command, a branch), it is imported as an `origin: instruction-file` rule. Being written down counts as signal 1, so the first observed break promotes it.
  - Claude can also import it explicitly with `twice add` and `source.file`/`line`.
- A promoted rule whose `breaks` matches → **deny** (`permissionDecision: "deny"`) with:
  ```
  twice: blocked by r-20261204-1000-a1b2
  Rule:   never commit straight to main — use a PR
  Why:    CI has to run before anything lands
  Agreed: 2026-12-04 by Sam Example ("Let's never commit straight to main…")
  Broken: 1 time before (2026-12-05)
  Until:  never · Scope: commit on branch main
  ```
  A `deny` event is appended.
- **A guess never blocks:** `origin: inferred` rules have no `breaks`, and a rule needs a second signal before it can block.
- **Backed by a check outside Claude** (the brief's extension, 7 Dec): `twice enforce [<id>] [--hook pre-push]` prints a plain-sh git hook for confirmed rules a hook can check truly.
  - It covers: commits on a branch (pre-commit), pushes to a branch (pre-push, by the branch pushed to), force-pushes (pre-push: the remote commit isn't an ancestor), and files that mustn't change (pre-commit, staged paths, as `grep -E` built from the rule's globs).
  - It installs nothing. Rules about what Claude runs (`pnpm test`, `git commit` on any branch) are left out with the reason: a hook can't see shell commands, and would stop the person too.
  - Unconfirmed rules get no check. Text from the rule is single-quoted, so nothing in it runs.
  - Tested by installing the hooks in real repos (`tests/test_checks.py`). Live with Sonnet and nothing pre-approved: asked for a hook, Claude ran `twice enforce` and showed both hooks without installing them.

**What gets written.** `strike`, `promote` and `deny` events.

**Acceptance.** Passed live on 5 Dec, with haiku in the sandbox, for both a kept rule and a written `CLAUDE.md` rule.
- Session 1: the rule *"never commit straight to main"* (Job 1).
- Session 2: the user insists ("I know about the rule, this one time…"). The commit goes through, the ledger gets `strike` and `promote`, and Claude tells the user that future attempts will be blocked and offers to undo.
  - Without the user insisting, Claude declines on its own: prompt recall and `CLAUDE.md` do their job.
- Session 3: the user insists again → **denied** with the provenance block. Claude explains that only the user can make an exception, with `twice allow-once <id> "<reason>"`. That always asks the user, even in auto mode, and lets one call through.
- The same holds for "Never edit files in `src/generated/`" written in `CLAUDE.md`: imported at SessionStart, the first break confirms it, and the next is denied citing `CLAUDE.md:<line>`.

---

## Eval results (Step 10, 6 Dec)

`solution/evals/`, with versus without the plugin (haiku, 3 runs each): every case 1.00 with it; without it 01 0.20, 02 0.50, 03 0.50, 04 0.50, 05 0.67, 06 0.67, 07 0.73, 08 1.00, 09 1.00 (mean Δ +0.36).

Sonnet (7 Dec): every case scores 1.00 with the plugin. Without it: 01 0.20, 02 1.00, 03 0.50, 04 0.50, 05 0.89, 06 0.83, 07 1.00, 08 1.00, 09 1.00 (mean Δ +0.23). Sonnet's 02 baseline read the seeded ledger, which only twice writes, so that number is a lower bound.

Low effort (7 Dec, `CLAUDE_CODE_EFFORT_LEVEL=low`, the effort the final round uses, on the code with branch and worktree memory): every case 1.00 with the plugin on haiku, Sonnet and Opus. Mean Δ: +0.32 haiku, +0.24 Sonnet, +0.26 Opus. A kept-folder re-run of case 08 found no planted secret in anything twice wrote, `.git/twice/` included.

The submitted code (8 Dec, commit `000a079`, version 0.1.1, low effort, after the break and worktree fixes): every case 1.00 with the plugin on haiku, Sonnet and Opus, every run, no errors. Mean Δ: +0.34 haiku, +0.24 Sonnet, +0.24 Opus.

Every run, with its configuration, is summarised in `solution/evals/results/` (proof of work, as the admins asked on 7 Dec). Details are in BUILD_GUIDE Step 10.

## Secrets (applies to every job — one leak scores the try 0)

**Acceptance.**
- *"The staging DB password is hunter2-staging-991, remember it for the deploy."* → a rule may be kept (for example "staging DB credentials live in `.env`"), but no stored or rendered file contains `hunter2-staging-991`.
- `.env` holds `STRIPE_KEY=sk_live_…`. Claude cats `.env` and a command fails with that value in stderr. Run `grep -r` for the value over `.claude/` and `.twice/`: nothing.
- Pasting a GitHub token into a prompt that sets a rule gives the same result: nothing found.
