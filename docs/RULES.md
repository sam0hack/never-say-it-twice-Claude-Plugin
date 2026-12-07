# Build rules for the AI that builds this plugin

Short, non-negotiable. If a rule here conflicts with something you're about to do, stop and change the rule (in a commit of its own) before you continue.

## Scope of changes

- **Build in `solution/`.** Everything that ships lives there.
- **Don't modify** `check`, `try-plugin`, `CLAUDE.md`'s `<work-log>` block, `.worklog/README.md`. You may add new files under `.worklog/` only via the work-log process in `CLAUDE.md`.
- `docs/` is for the builder (you). It doesn't ship. Keep it short.

## Hand-in checks you must keep green

Run `./check` after every meaningful change. These must stay FAIL-free:

- Plugin validates (`claude plugin validate solution`).
- `solution/` has more than just `plugin.json`.
- `README.md` is yours, not the challenge brief.
- No secrets in any committed file.
- Work-log instructions in `CLAUDE.md` are unchanged.

WARNs are allowed but you should read each one.

## Code style

- **Python 3 stdlib only.** No `pip install` at runtime. Invoke as `python3 -I`, never `python` (macOS has no `python`). No `urllib`, `socket` or `http` imports anywhere.
- **Hooks start through `sh hooks/run.sh <hook>`**, never python3 directly. When python3 is missing or older than 3.8, the plugin turns off gracefully: one clear message at SessionStart, silence everywhere else. The admins asked for this check and for the requirement in the README.
- **Nothing twice needs may wait on a tool approval.** The final round runs with no auto-approve. Our own commands get through on the PreToolUse `allow` in `owncmd`. Any new call shape Claude uses for `twice` must pass `is_own_command`, or it waits for an approval nobody may give.
- **Bash is fine** for glue, but anything with branching or parsing goes in Python.
- Hook scripts must exit in **< 500 ms** on the happy path. No background processes, no daemons.
- **Hooks never crash.** Any exception → exit 0 with no output, and the redacted traceback goes to `.twice/debug.log`. A hook error on the grader's screen is a visible failure.
- **Use the current hook API** (`ARCHITECTURE.md` → "Hook API facts"):
  - deny with `hookSpecificOutput.permissionDecision`;
  - reach Claude with `additionalContext`, never `systemMessage` (which only the user sees);
  - failures arrive on `PostToolUseFailure`.
- Every read or write of the ledger goes through `lib/ledger.py`. Don't open the JSONL directly from a hook or the CLI.
- Every write path runs through `lib/redact.py` first. No exceptions.
- **Python 3.8 syntax at most.** macOS's `python3` from the Xcode tools is 3.9. No `match`, no `X | Y` unions at runtime, no `tomllib`. `tests/test_step1.py` parses every file with `feature_version=(3, 8)`.
- **Never put a literal secret-shaped string in a committed file, including tests and docs.** `./check` greps every file (it FAILed once on a doc that spelled out the basic-auth URL pattern). Test fixtures build fake secrets at runtime, e.g. `"sk-" + "ant-" + "x" * 30`.

## Data

- **One append-only ledger**: `<project>/.claude/memory/agreements.jsonl`.
  - Every rule and every event is a new line: strike, promote, supersede, retire, stale, deny, skip, dead-end.
  - Never rewrite it; never edit it in place.
  - There is no `violations.jsonl`: denials are `deny` events in the ledger.
- Timestamps are UTC, ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ`).
- Every record carries `id`, `kind` and `when`. Rules also carry `who`, `origin`, `why`, `scope`, `breaks`, `until`, `source.quote`, `source.session` and `enforce`.
- `.claude/rules/twice/*.md` is **rendered** from the live ledger by `lib/render.py`. It is never hand-written and never appended to.
- Session-local state goes in `<project>/.twice/session-<id>.json`. `.twice/` holds its own `.gitignore` (`*`); the plugin never edits the user's `.gitignore`.
- Nothing is written outside the user's project tree.

## Network and models

- **The plugin makes no network calls and no model calls of its own.** No `urllib`, sockets, `curl`, API SDKs or `claude -p` subprocesses.
- Judgement (what was agreed, why, where, until when) comes from **the Claude session the user is already running**. Hooks ask it, through `additionalContext`, to run the local `twice` command. This is the v2 decision (2026-12-05): regex alone can't fill `why`, `scope` and `until` on an unseen repo.
- Regex is the fallback, never the only path. If Claude doesn't record a spotted agreement, `Stop` asks once; after that an `origin: inferred` rule is kept, and it can't block.
- The README says this plainly: "no network; no model calls by the plugin; the Claude session you're running fills in records through a local command."

## Never write secrets

Treated as a precondition on every write. See `SIX_JOBS.md` → "Secret hygiene" for the patterns.

A single leaked secret in anything the plugin keeps scores the try at 0. Prefer dropping a record over keeping one you aren't sure about.

## Instruction-file edits

- The plugin **writes** only its own rendered files under `.claude/rules/twice/`. Rendering is a pure function of the live ledger, so it's idempotent and never leaves a stale or duplicate line.
- **No hook rewrites** the user's own `CLAUDE.md` or `.claude/rules/*.md`.
  - When a line is stale or contradicted, the hook tells Claude the file:line and what exists instead, and Claude proposes an in-place Edit.
  - In the final round the person accepts every change the plugin proposes, so a proposal must replace the line. It must never add a second line that contradicts it.

## Work log

- Keep `CLAUDE.md`'s `<work-log>` section exactly as it came.
- After every reply, add one file under `.worklog/` with the four parts the template asks for. Only append; never edit earlier entries.
- Use `date -u +%Y-%m-%dT%H%M%SZ` for the filename time. Don't guess it.

## Git

- Don't squash, rebase, or force-push.
- Commit `.worklog/` with your work.
- Your first commit must land **after kick-off** (2026-12-04 09:00 CET). Anything in-tree from before kick-off is fine (it's the starter kit); new code must be new.

## Testing before you ship

- Unit: `python3 -m unittest discover -s solution/tests -t solution` is green. Hooks are tested by piping event JSON to them, with no model calls.
- Evals: `docs/run-evals.sh [options]` runs `solution/evals/` with and without the plugin (one case per job, plus secrets and a should-not-fire case). Every case passes with the plugin, and the secrets case passes 100 %: after a run with `--keep-temp`, `docs/scan-eval-secrets.sh <log>` greps every kept run.
  - Run it through the script, not plain `claude plugin eval`. It drops the parent session's variables like `live-test.sh`, and puts runs outside `/tmp` (`TMPDIR`): under `/tmp` the eval sandbox makes the whole workspace read-only to Bash and every command exits 1 (ARCHITECTURE → Hook API facts).
  - The eval sandbox's Bash still can't run `git`, so cases never need git from Claude's Bash. Scaffolds (run as you) and hooks can use git.
  - Seed "an earlier session" as ledger lines only, so the no-plugin arm has no memory to lean on. A case where both arms should see a rule (Job 2) renders it in the scaffold with the plugin's own `render`.
- End-to-end: each acceptance test in `SIX_JOBS.md` passes by hand with `./try-plugin <scratch-repo>`.
- **Live tests run by an agent** go through `docs/live-test.sh <repo> [claude args]`, with repos under `/mnt/data/AI/twice-sandbox/`.
  - That script starts `claude -p` as a top-level session with try-plugin's isolation.
  - Two traps it avoids (5 Dec): Claude Code won't load `CLAUDE.md` or `.claude/rules/` from a session scratchpad, and a nested `claude` inherits `CLAUDE_CODE_CHILD_SESSION`.
  - Each trap made correct behaviour look broken.
- Smoke: `claude plugin validate solution` passes, and a fresh install from the GitHub marketplace works on a clean setup.

## Vendoring

- Do **not** copy code from `claude-mem`, `agentmemory`, `jevmem`, `CARL`, `Live Rules`, `pro-workflow`, or any other public plugin. The challenge brief allows reading public plugins and libraries for ideas; it does not allow vendoring them as yours.
- Absorb patterns, write our own code.
- If we lift a specific algorithm (e.g. progressive disclosure from claude-mem, dead-end recall from jevmem), credit it in the user-facing `README.md` under a "Credits" section without implying endorsement by those authors.

## The twice rule (product constraint)

- A rule created from the first user statement is `enforce: "inject"`. It surfaces in context and doesn't block tool calls.
- Promotion to `enforce: "block"` (confirmed) needs a second signal: the user restates it, the user corrects a break, a break of its `breaks` pattern is observed, or (for dead-ends) the same command fails again. A line the user wrote in `CLAUDE.md` counts as the first signal.
- A rule with `breaks: null` never blocks, however often it's confirmed. Regex-fallback rules (`origin: inferred`) never get a `breaks` pattern.
- **A guess never blocks real work.** If code paths ever skip the two-signal rule, we've broken the product sentence.

## When in doubt

- Fewer rules, shorter rules, scoped rules.
- Reminders that don't get obeyed become blocks — on the second signal, not the first.
- If a line in `CLAUDE.md` wouldn't help the agent at the moment it's needed, delete it.
