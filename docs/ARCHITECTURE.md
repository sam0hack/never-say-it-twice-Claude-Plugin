# Architecture — `twice` (v2, 2026-12-05)

A design another AI (or you, next session) can read first and build from. If something here turns out wrong, change this file; don't contradict it elsewhere.

**v2 changes, after checking the plan against Claude Code v2.1.332 and its docs:**
- Records are filled in by the Claude session that's already running (through the `twice` command), not by regex alone.
- The project's own `CLAUDE.md` and `.claude/rules/` are first-class.
- Rules carry a `breaks` pattern, so blocking is precise.
- Failures arrive on `PostToolUseFailure`.
- The deny and inject payloads use the current hook API (see "Hook API facts" at the end).

## One-line goal

A Claude Code plugin that **learns an agreement, brings it back when it matters, retires it when it stops being true, and blocks the action that keeps breaking it**. It is scored on six jobs (see `SIX_JOBS.md`).

## Product sentence

> **Once inferred, twice confirmed. Only a confirmed rule blocks.**

## Who does what

| Part | Does | Never does |
|---|---|---|
| **Hooks** (Python, fast, deterministic) | Spot moments: a likely agreement, a correction, a failure, a git event, a file read, an action that breaks a rule. Inject context. Deny confirmed breaks. Run the expiry and staleness sweeps. | Guess `why` or `scope` from free text when Claude can do it better. |
| **The running Claude session** | Fills in the record when a hook asks: `what`, `why`, `quote`, `scope`, `breaks`, `until`. It resolves real paths and branch names in the repo. It proposes in-place edits to `CLAUDE.md` lines. | Write to the ledger by hand. It always goes through the `twice` command. |
| **`twice` command** (`bin/twice`, on the Bash tool's `PATH`) | Checks the record, scrubs secrets, resolves `who`, dedupes, appends to the ledger, re-renders the rule files, prints one line for the user. | Make network or model calls. |

That split is the main v2 decision. Regex can see *that* someone agreed something. Only a model can reliably say *why*, *where*, and *until when*, and the grader's model checks exactly those fields. Using the session that's already running costs no extra model calls of ours and no network. A regex fallback still keeps something if Claude ignores the request (see `Stop`).

## Shape

```
solution/
  .claude-plugin/plugin.json
  bin/
    twice                    # CLI: add | confirm | skip | learn | retire | list | why | review | enforce | status
  hooks/
    hooks.json               # event wiring; every command is: sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" <hook>
    run.sh                   # plain-sh launcher: python3 -I <hook>.py if python3 ≥ 3.8 works; else SessionStart
                             #   says once that twice is off, and every other hook exits 0 silently
    session_start.py         # sweeps (expiry, staleness, decay), standing instruction, report
    user_prompt.py           # spot agreement or correction → ask Claude to record; inject matching rules
    pre_tool.py              # auto-allow our own `twice` command; deny confirmed `breaks`; record strikes
    post_tool.py             # Read in scope → inject; git tag/merge → expiry; fail→fix pairing; violations
    post_tool_failure.py     # failed Bash → dead-end (pending); second failure of the same stem → confirm
    stop.py                  # backstop: an agreement was spotted but never recorded → ask once, then regex fallback
  lib/
    hookio.py                # read stdin JSON, emit hookSpecificOutput, never raise (errors → .twice/debug.log)
    paths.py                 # project root, store paths, git helpers (all git calls time-boxed, no-repo safe)
    firstrun.py              # create .twice/ with its own .gitignore ("*"); never touches the user's .gitignore
    ledger.py                # append(record) — the ONLY write path; replay() → effective state of every rule
    redact.py                # secret scrubbing; runs inside ledger.append and every other writer
    detect.py                # regex: agreement candidates, corrections, secret-ish prompts, task class of a command
    scope.py                 # where a rule applies (paths / tasks / keywords / always)
    breaks.py                # whether a tool call breaks a rule (tools + path globs + command regex + branch)
    expiry.py                # until: tag / merge / date / file:missing / file:exists / never
    instructions.py          # scan CLAUDE.md, nested CLAUDE.md, .claude/rules/ → referents + imperative lines
    render.py                # ledger → .claude/rules/twice/*.md (pure function, idempotent)
    session.py               # .twice/last-call.json (session id for the CLI) + session-<id>.json (shown, pending)
    cli.py                   # the `twice` command's logic (bin/twice is a thin wrapper); validates every record
    owncmd.py                # the strict "is this exactly our own twice call?" check behind the auto-allow
    referents.py             # files / npm scripts / make targets a rule or instruction line points at
    recall.py                # one-line provenance format shared by every hook that surfaces rules
    sweep.py                 # expiry + referent staleness over live rules; appends retire/stale; renders once
    enforce.py               # breaks check per tool call: deny confirmed rules (provenance) / strike + promote
    written.py               # import checkable lines from the user's CLAUDE.md as enforce-only rules (git blame)
    failures.py              # Job 4: command stems, fail->fix lessons, repeat-failure strikes, keeps-failing lessons;
                             #   reads a "successful" call again when a pipe or a printed $? hid its exit code
    checks.py                # `twice enforce`: a plain-sh git pre-commit / pre-push hook for confirmed rules (prints only)
    subject.py               # Job 5: same subject (stemmed overlap) vs says the same (same order + polarity)
  skills/twice/SKILL.md      # how to call `twice add` well (field guide, examples); loaded on demand
  tests/                     # python3 -m unittest: hooks fed JSON on stdin, no model calls
  evals/                     # claude plugin eval cases: one per job + secrets, with/without ablation
```

## Where the plugin writes (runtime, in the user's project)

```
<project>/
  .claude/
    memory/agreements.jsonl  # COMMIT. The append-only ledger: every rule and every event. Source of truth.
    memory/.gitattributes    # COMMIT. "agreements.jsonl merge=union": branches merge the ledger without a conflict
    rules/twice/             # COMMIT. Rendered from the ledger. Claude Code loads these natively.
      always.md              #   live always-on rules + learned lessons (no `paths:` → loads every session)
      <slug>.md              #   live path-scoped rules, with `paths:` frontmatter → loads only near those files
  .twice/                    # NOT COMMITTED. Contains its own .gitignore with "*".
    last-call.json           #   session id PreToolUse saw just before allowing a `twice` call (Bash has no session var)
    session-<id>.json        #   shown rules, pending candidates and failures for that session
    usage.json, failures.json#   sessions per rule (decay) and failing commands across sessions
    inbox/                   #   records a sandboxed `twice` couldn't write to .claude/; the next hook moves them
    debug.log                #   redacted hook errors
  .git/twice/                # NOT COMMITTED (inside git's own folder). In a linked worktree: the main clone's .git.
    agreements.jsonl         #   the clone's copy of the ledger, shared by every branch and worktree
    projects/<path>/...      #   the same, for a project that lives in a subfolder of the repo
```

- **One ledger.** Rule state is computed by replaying events. The ledger is never edited in place.
- **Memory doesn't depend on the branch or the worktree** (admins, 7 Dec: "Think of worktrees and branch-agnostic memory").
  - The ledger is a tracked file. A checkout to a branch where it differs takes lines away. So do `git stash -u`, `reset --hard` and `clean -fdx`. Each worktree has its own copy. A rule like "never commit to main", agreed on a feature branch, would be missing on `main`, where it matters.
  - So every line also goes to the clone's copy in the git common dir (`paths.clone_ledger`, found by reading `.git` / `gitdir:` / `commondir` the way git does, so it works where git can't run). All branches and worktrees share it, and git never touches it.
  - Every hook starts with `ledger.prepare`: drain the inbox, then `sync_clone`, which appends to each file what the other lacks. The project's ledger gains rules from other branches and worktrees (and re-renders), so committing it keeps them for teammates. The clone's copy gains lines from a pull. Copied lines go through redaction again.
  - `read_all` also merges the clone's copy, so `twice list` is complete before any hook has run.
  - Every line has an id and is read once, so a line merged in twice never counts twice. `replay` applies rules before events, so an event merged ahead of its rule still lands.
  - `.claude/memory/.gitattributes` sets git's built-in `union` merge driver for the ledger. Without it, two branches that both appended conflict (tested).
  - What is still branch-dependent comes back by itself:
    - a `CLAUDE.md` line imported as a rule retires on a branch without the line, and revives where the line is back;
    - a rule that went stale because a folder isn't on this branch revives when the folder is back.
  - `find_root` stops at the top of a checkout (a `.git` folder or file). Claude Code's `--worktree` puts worktrees in `.claude/worktrees/<name>` inside the project (seen live). Before this, a session there used the main checkout's ledger and branch.
  - Not shared: `.twice/` (session state, failures waiting for a fix) stays per worktree. A fresh clone gets only what was committed.
- **When the shell can't write `.claude/`** (Claude Code's Bash sandbox), `twice` queues each line in `.twice/inbox/`. `read_all` counts queued lines at once, so dedupe and promotion still work, and the next hook (hooks run outside the sandbox) appends them and renders.
- **Rendered rules are a view.** `render.py` rewrites `.claude/rules/twice/` from the live ledger after every state change, so a retired or superseded rule's line disappears, and the ledger keeps the history. That is Job 5 by construction. A file is only written when its content changed, so `git status` stays quiet.
- **Task- and keyword-scoped rules** are not rendered: a rendered file without `paths:` loads every session, which would break Job 3. They live in the ledger and arrive through hooks.
- **The user's own `CLAUDE.md`** is never rewritten by a hook. When a line goes stale or is contradicted, the hook tells Claude, and Claude proposes an in-place Edit (the brief: "the person accepts every change your plugin proposes").
- **A teammate** who pulls gets `.claude/rules/twice/` natively, even without the plugin, and the full ledger if they install `twice` (E16).

## The record

```jsonc
{
  "id": "r-20261204-1000-a1b2",
  "kind": "rule",
  "what": "Don't hand-edit files in db/migrations/",
  "why": "They are generated by `prisma migrate`; hand edits are overwritten",
  "who": "Sam Example",                 // git user.name at capture; else "you". Failures: "twice (failed command)"; instruction files: "CLAUDE.md"
  "origin": "user",                     // user | correction | failure | instruction-file | inferred (regex fallback)
  "when": "2026-12-04T10:00:00Z",
  "source": {
    "quote": "the migration files are generated, please don't touch them by hand",
    "session": "8f1c…",                 // session_id from hook input
    "file": null, "line": null          // set for origin=instruction-file
  },
  "scope": {                            // WHERE it is relevant (surfacing)
    "paths": ["db/migrations/**"],
    "tasks": ["edit"],                  // edit | commit | push | test | build | install | deploy | migrate | release | run
    "keywords": ["migration", "prisma"]
  },
  "always": false,
  "breaks": {                           // WHAT breaks it (enforcement). null → this rule can never block
    "tools": ["Edit", "Write", "MultiEdit", "NotebookEdit"],
    "paths": ["db/migrations/**"],
    "command": null,                    // regex over Bash commands, e.g. "^git\\s+(commit|push)\\b"
    "branch": null                      // glob on the current git branch, e.g. "main"
  },
  "until": "tag:v2.0.0",                // tag:<name> | merge:<branch> | date:YYYY-MM-DD | file:<path>:missing | file:<path>:exists | never
  "until_meta": null,                   // merge: rules only. {branch, found, tip, was_ancestor} at creation, so a branch with no commits yet isn't "merged"
  "referents": ["db/migrations/", "package.json#scripts.migrate"],   // extracted by `twice add`; checked for staleness
  "enforce": "inject"                   // initial; replay may turn it into "block"
}
```

**Why `scope` and `breaks` are separate.** "Use `Money`, not `number`, in `src/payments`" is relevant to every edit there, but no tool call can be shown to break it, so `breaks: null` and it never blocks. "Never commit straight to main" is relevant to commits and broken by `git commit` while on `main`. Blocking on `scope` alone would deny every edit in a folder. That is the false positive that loses the demo.

### Event kinds (all appended; none edits another line)

| kind | fields | effect on replay |
|---|---|---|
| `rule` | as above | new live rule |
| `dead-end` | `command`, `stem`, `error` (redacted tail), `fix` (command that worked, if seen), `scope` | lesson; rendered into `always.md` as "how this project really works" |
| `strike` | `ref`, `signal` (`restated` / `correction` / `violation` / `repeat-failure`), `who`, `when`, `detail` | strikes += 1 |
| `promote` | `ref`, `reason` | enforce = block (only if `breaks` is not null) |
| `supersede` | `old`, `new`, `reason` | old → superseded |
| `retire` | `ref`, `reason` (e.g. `until tag:v2.0.0 — tag exists`) | → retired |
| `stale` | `ref`, `reason` (e.g. `package.json has no script "build:prod"`) | → stale (not surfaced, not enforced; listed by `twice review`). Never overrides retired or superseded |
| `revive` | `ref`, `reason` | → live again (the user kept a stale or retired rule in `twice review`) |
| `allow` | `ref`, `reason`, `who`, `session` | audit only. The user's one-call exception (`twice allow-once`). Our hook always asks the user to approve it, even in auto mode. The exception lives in the session file and is used up once the call it let through has run |
| `deny` | `ref`, `tool`, `input_hash`, `when` | audit only |
| `skip` | `candidate`, `reason` | audit only (Claude said a spotted sentence wasn't a lasting rule) |

**The twice rule in replay.** A rule is promoted when `strikes ≥ 1` *after* creation (creation is signal 1) and `breaks` is not null. Signal 1 counts as already given for `origin: instruction-file` (someone wrote it down). For dead-ends, the second failure of the same stem is the second signal.

## Lifecycle

All hooks share these properties:
- they finish in under 500 ms on the happy path;
- they wrap everything in try/except, and on error exit 0 with no output, logging to `.twice/debug.log`;
- they touch the disk only when there's something to write;
- they cost nothing in a project with no ledger and nothing spotted.

### `SessionStart` (startup, resume, clear, compact)

0. Note which rule ids are in `.claude/rules/twice/` now: that's what Claude Code loaded, since it reads the files before any hook runs. Then `ledger.prepare` (every hook does this first): move queued lines in, and level the project's ledger with the clone's copy. That can render, so the note must come first: in a new worktree, every rule file is written here. Rules rendered during this hook are repeated in `additionalContext`, scoped ones with their paths, so they apply in this session too. Found while rehearsing the demo (7 Dec): the first session of a new `claude --worktree` ran `pnpm test` despite an always-on "use npm, not pnpm".
1. Replay the ledger. Run the expiry sweep (`expiry.py`), the staleness sweep (rule `referents` plus referents found in `CLAUDE.md` and `.claude/rules/*.md` by `instructions.py`), and the decay sweep (E11). Append `retire` / `stale` events. Re-render.
2. Emit `additionalContext` (≤ 15 lines):
   - One standing line: *"twice is active. When the user agrees a lasting rule or corrects you, record it with `twice add` (see the twice skill). `twice why <id>` shows provenance."*
   - What changed since last session: *"ended r-… (tag v2.0.0 exists)"*.
   - Stale lines in the user's instruction files: *"CLAUDE.md:14 `npm run test:unit`: package.json has no script "test:unit" (has: test, test:ci)"*, with *"fix each line in place with the Edit tool (the user approves the diff); never add a contradicting line"*.
     - Live testing showed the first wording, "propose a fix", made Claude ask in chat; an automated grader may never answer that. The Edit's permission prompt *is* the proposal the person accepts.
     - A path only counts as stale if git history shows it once existed. That keeps examples in docs from raising false alarms, and moved files get "now at …?".
   - Always-on rules are **not** repeated here: `always.md` already loads natively.
     - The exception: rules this sweep *rendered* (ids in the files after render, minus the ids that were on disk before it). Claude Code reads `.claude/rules/` **before** SessionStart runs (verified live: a ledger with no rendered file gave Claude nothing that session), so those are repeated once, a path-scoped one with "applies only to …". This covers a ledger that arrived without its rendered files (a merge) and the eval cases, which seed only ledger lines.
   - The standing line names the full path of `bin/twice` for shells where the plugin's `bin/` isn't on `PATH` (seen in `claude plugin eval` runs).
3. On `source: compact`, re-inject anything this session had already shown, because compaction dropped it.

### `UserPromptSubmit`

1. `detect.py` classifies the prompt: **agreement candidate**, **correction** ("I told you…", "again", "no, use X", "stop doing"), or neither. It's broad on purpose, because Claude makes the final call.
2. For a candidate or correction, it adds `additionalContext`:
   - *"twice: this message may set a lasting rule. If it does, record it before continuing: `twice add` (JSON on stdin; fields in the twice skill)."*
   - It lists similar live rules (`id: what`) so Claude can `twice confirm <id>` (a restatement, i.e. a strike) or set `"supersedes": "<id>"`.
   - If the prompt looks like it contains a secret, it adds: *"don't put the value in the record."*
   - It stores the candidate as pending in the session file.
3. **Recall**: live rules whose `scope.keywords` / `scope.tasks` match the prompt and weren't shown this session are injected with one-line provenance, then marked shown.

### `PreToolUse`

1. **Own command** (`owncmd.py`):
   - A `Bash` call made only of plain `twice <subcommand> …` lines gets `permissionDecision: "allow"`, so recording never prompts the user.
     - A line may open a heredoc, either `twice add <<'EOF'` or `cat <<'EOF' | twice add`, and the delimiter must be quoted. Several may follow each other, one per rule (seen live: three rules said at once, in one command).
     - Or pass the JSON as one single-quoted argument, `twice add '{…}'` (it may span lines). That needs no temp file, for shells that can't create one for a heredoc (zsh in `claude plugin eval` runs: "can't create temp file for here document").
     - The command may be `twice`, our own `bin/twice` by full path, or `python3 <that path>`; the path must resolve to this plugin's own file.
     - The body ends at the first exact delimiter line, as in bash.
     - Outside quotes there must be no `;`, `&&`, `|`, `$`, backtick or redirect.
   - `twice allow-once` (an exception to a confirmed rule) gets `permissionDecision: "ask"`, so the user is asked in every mode that asks at all. Seen live: auto mode approved it on Claude's word.
   - A twice *write* call in any other shape is denied with the exact form that works, so Claude retries at once. Live testing showed Claude otherwise hits a permission refusal with no hint, because Claude Code's own scanner flags JSON braces in an unapproved heredoc.
2. **Breaks check** (`breaks.py`) against live rules:
   - `enforce == block` → `permissionDecision: "deny"` with the provenance block as `permissionDecisionReason`, and a `deny` event.
   - `enforce == inject` → allow, and note the break in the session file under the call's `tool_use_id` (a hash of the tool input if there's none). Nothing is written to the ledger yet: the call may still be refused by a permission prompt or the sandbox, or fail.
   - A rule the user excepted with `twice allow-once` → allow, and note it the same way: the exception is used up once the call has run.
   - The branch is followed through a Bash command, segment by segment: `git checkout -b|-B`, `git switch [-c|-C]` and `git checkout <local branch>` change it for the segments after them.
3. **Dead-end repeat:** the Bash stem matches a dead-end whose `fix` is known and that has already failed twice (confirmed) → deny with the lesson. Otherwise allow.

Note: PreToolUse `additionalContext` lands **next to the tool result**, i.e. after the call ran. Reminders that must arrive *before* the action come from `UserPromptSubmit` (prompt-time) or `PostToolUse` on `Read` (before the edit that follows a read).

### `PostToolUse`

- **A noted break that really ran** (Bash, Edit, Write, MultiEdit, NotebookEdit): append a `strike` (`violation`), replay; if that promotes the rule, append `promote`. Add `additionalContext`: *"that call broke r-… (agreed …). Tell the user. Next time it will be blocked."* A Bash success that a pipe or a printed code shows was a failure counts as not run.
- `Read` / `Glob` / `Grep` on a path in a live rule's `scope.paths` that isn't natively rendered (rare; e.g. a rule with `paths` *and* `breaks`) → inject once.
- A successful `git tag|merge|pull|checkout|switch|branch -d|commit` → re-run the expiry sweep for rules whose `until` could now fire. A `retire` gives one line in context and a re-render.
- An Edit or Write to `CLAUDE.md`, `AGENTS.md` or `.claude/rules/**` (not twice's own) → re-import the written rules and re-render. A line rewritten in place then never coexists with a duplicate rendered line.
- **Fail → fix pairing:** a Bash success in the same task class as a pending failure → append a `dead-end` with `fix`, and add `additionalContext` asking Claude to `twice learn` a one-line lesson if it's a fact about the project. Without that, the plain fail+fix lesson is still kept.

### `PostToolUseFailure` (verified: a failing Bash command fires this, *not* PostToolUse)

- A break PreToolUse noted for this call is dropped: a command that failed broke nothing.
- Input has `error: "Exit code N\n<stderr…>"`. Redact it, take the command stem (first two non-flag tokens), and store a pending failure in the session file.
- Not learned from: exploring commands (`ls`, `grep`, `git status`…), inline one-liners (`node -e`, `python3 -c`), and an error that is only Claude Code's own bookkeeping (`…/cwd-XXXX: Read-only file system`, when the shell's temp dir isn't writable every command reports exit 1 whatever it did).
- A stem that already has a `dead-end` in the ledger → `strike` (`repeat-failure`). On confirm, `promote`, so the next attempt is denied with the fix.

### `Stop`

Only *strong* candidates and corrections are followed up. Weak ones are nudged once and dropped.
1. If the candidate was neither recorded (`twice add` / `confirm` / `learn`) nor dismissed (`twice skip`), Claude is asked once: `decision: "block"` with the quote and the three options. The message says that if the user told Claude not to run commands, it should just finish; that came from a live test where the nudge overrode "don't run any tools".
2. If it's still pending on the next stop, the regex fallback keeps an `origin: inferred` rule and clears the pending entry. The fallback takes the clause that contains the agreement, not the whole message, splits off the "because …" reason, and finds folders, tasks and keywords. It has no `breaks`, so it can never block.
3. No fallback rule is kept when a similar live rule already exists.

## Expiry (Job 2)

| `until` | Retires when | Notes |
|---|---|---|
| `tag:<name>` | `git tag --list <name>` is non-empty | headline case |
| `merge:<branch>` | `git merge-base --is-ancestor <branch> <default>` succeeds | Catches fast-forward merges too. `<default>` = `origin/HEAD` → `main` → `master` → current branch. If the branch no longer exists and was seen before → `stale` ("branch gone; merged?") |
| `date:YYYY-MM-DD` | today (UTC) > date | |
| `file:<path>:missing` | the path is absent | |
| `file:<path>:exists` | the path appears | "until the new config lands" |
| `never` | — | allowed, flagged by `twice review` if it's unused (decay) |

**Referent staleness:** a referent the record names (path, `package.json#scripts.<x>`, `Makefile#<target>`, `pyproject#scripts.<x>`) that no longer exists → `stale`. The same check runs over the lines of `CLAUDE.md`, nested `CLAUDE.md` files (up to 20 files, depth 3) and `.claude/rules/**/*.md`. For those files nothing is written: the hook asks Claude to propose the fix.

## Scope (Job 3)

`scope.matches(rule, ctx)` is true when one of these holds:
- `always`;
- a path in `ctx.paths` matches `scope.paths` (globs, `**` supported);
- `ctx.task` is in `scope.tasks`;
- a keyword appears in `ctx.prompt` as a word, case-insensitive.

`twice add` rejects a rule with `always: false` and no scope dimension at all.

## Secret hygiene

`redact.py` runs inside `ledger.append` on every string field, recursively, and on every other file write (`session-*.json`, `debug.log`, rendered rules). It catches:
- the `./check` patterns: `sk-…`, `sk-ant-…`, `gh[pousr]_…`, `github_pat_…`, `npm_…`, `AKIA…`, `xox[abprs]-…`, PEM private keys, `Bearer …`, URLs with a password before the `@`;
- JWTs `eyJ….….…`, `sk_live_|sk_test_|rk_live_…`, `AIza…`, `hooks.slack.com/services/…`;
- `KEY=value` / `key: value` where the key contains password, passwd, pwd, secret, token, api_key, apikey, access_key, private_key, client_secret or auth;
- natural phrasing: *"the password is X"*, *"token: X"*;
- long high-entropy strings (≥ 32 chars, mixed character classes);
- **literal values from the project's `.env*` files** (not `.example` / `.sample` / `.template`). These are read into memory only, never written, and any occurrence of a value of 6+ characters is scrubbed.

A redacted value becomes `[secret removed]`. A record whose `what` becomes empty, or whose text is more than 50 % redacted, is dropped, and `twice add` says so. The plugin never reads `.env*` into a record, and the referent scanner skips them.

## Network and model use

**None by the plugin.** No sockets, no `urllib`, no `curl`, no model API calls, no `claude -p`. Records are filled in by the Claude session the user is already running, which calls the local `twice` command. The README says exactly this.

## Hook API facts (verified 2026-12-05, Claude Code v2.1.332)

- Deny in PreToolUse: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "…"}}`. The top-level `decision` is deprecated for PreToolUse. `"allow"` skips the permission prompt; deny and ask rules still apply.
- `additionalContext` (inside `hookSpecificOutput`) reaches Claude for: SessionStart, UserPromptSubmit, PreToolUse (next to the tool result), PostToolUse, PostToolUseFailure, Stop. Plain stdout also counts for SessionStart and UserPromptSubmit.
- `systemMessage` is shown **to the user only**. Use it for the one-line "kept / retired / blocked" notices, never for reminders meant for Claude.
- A failing Bash command → `PostToolUseFailure` with `error: "Exit code N\n…"`. PostToolUse gets only successes (`tool_response`: `stdout`, `stderr`, `interrupted`, …).
- `Stop`: `decision: "block"` + `reason` keeps Claude going; check `stop_hook_active` to avoid loops.
- Executables in the plugin's `bin/` are on the Bash tool's `PATH` while the plugin is enabled, in normal sessions. Not in `claude plugin eval` runs (v2.1.332), hence the full-path fallback.
- `claude plugin eval` (v2.1.332) sandbox, seen in our runs:
  - Claude's Bash can't run `git` (permission denied), and the plugin's `bin/` isn't on its `PATH`.
  - Runs live in `$TMPDIR/claude-eval-*`, but the sandbox also denies writes to all of `/tmp`, and that wins. Under `/tmp`, Bash can't write the workspace at all, and every command reports exit 1 (the shell can't save its cwd). `docs/run-evals.sh` sets `TMPDIR` outside `/tmp`, which fixes both.
  - Hooks run outside the sandbox (git works there).
  - Hence the fallbacks: the full path to `bin/twice`, JSON as an argument, the git-free root and `who`, and the `.twice/inbox/` queue when `.claude/` isn't writable.
- Hook env: `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PROJECT_DIR`, `CLAUDE_PLUGIN_DATA`. These are **not** set in Bash tool calls, so `bin/twice` finds the project from its cwd (the git toplevel).
- The Bash tool **does** get `CLAUDE_CODE_SESSION_ID` in a top-level session, and `twice` uses it for `source.session`. `.twice/last-call.json`, written by our PreToolUse, is the fallback.
- `InstructionsLoaded` fires for `.claude/rules/` files.
  - `load_reason` is `session_start` for `always.md`, and `path_glob_match` for a path-scoped file, with `trigger_file_path` naming the file Claude read.
  - Verified live: the path-scoped rule loaded when Claude read `src/payments/total.ts` from a prompt that named no path.
- Claude Code **won't load `CLAUDE.md` or `.claude/rules/` from a session's scratchpad** (`/tmp/claude-<uid>/<project>/<session>/scratchpad`), and a `claude` started from inside another session inherits `CLAUDE_CODE_CHILD_SESSION`. Live tests must use `docs/live-test.sh` (see RULES → Testing).
- Shell-form hook commands must quote `"${CLAUDE_PLUGIN_ROOT}"`. Use `python3`, never `python` (macOS has no `python`).
- **Scoring setup (admins, 7 Dec):** try-plugin's isolation with **no auto-approve**, on macOS or Linux; no runtime list is guaranteed beyond a Unix shell. So:
  - hooks start through `sh hooks/run.sh`. It checks python3 (3.8 or newer) and fails gracefully, with one message at SessionStart, because macOS's `/usr/bin/python3` can be a stub before the developer tools are installed;
  - nothing twice needs may wait on an approval.
    - Verified live with `claude -p` and no `--allowedTools`, where any call that needs approval is refused: `twice add` went through on our PreToolUse `allow`, and only Claude's own Edit and Bash were refused.
    - Replaying the 71 `twice` calls from the eval traces through `owncmd` showed the call shapes Claude really uses: `;`, `&&` and `||` chains, `2>&1`, a pipe into head, tail or grep, and `echo "exit=$?"`. These are now allowed.
    - The 16 calls still refused mix twice with Claude's own `ls`, `cat` or `git`, which need approval anyway.
- `.claude/rules/*.md` with `paths:` frontmatter loads only when Claude works with matching files. Without `paths:`, it loads every session. Nested `CLAUDE.md` files load on demand.

## Non-goals

- No daemon, server, port, web UI, vector DB or embeddings.
- No MCP server: the CLI plus a PreToolUse auto-allow is simpler and works in evals.
- No writing outside the project tree. No rewriting of the user's own instruction files by a hook.
- No vendoring of other plugins.
