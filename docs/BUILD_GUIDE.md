# Build guide — order of work (v2, 2026-12-05)

Walk top to bottom. Each step is small, has an exit test, and leaves `./check` FAIL-free (apart from the README FAIL until Step 12). Edges `E1–E21` are defined in `STRATEGY.md`.

**Deadline:** Wed 9 Dec, 09:00 CET. **Plan to submit Tuesday evening.**

| Day | Steps | Done when |
|---|---|---|
| Sat 5 Dec | 0–3 | plugin loads; ledger, redact and CLI work; Claude can `twice add` without a prompt |
| Sun 6 Dec | 4–8 | Jobs 1, 2, 3, 4 and 6 pass by hand on a scratch repo |
| Mon 7 Dec | 9–11 | Job 5; eval suite green with/without; secrets eval green; extensions |
| Tue 8 Dec | 12–14 | README; fresh install from GitHub; video; **submit** |

Commit after every step, with a message that names the step. The history is part of the review: never squash, rebase or force-push.

---

## Step 0 — Ground rules

Read `RULES.md`, `ARCHITECTURE.md` (including "Hook API facts"), `SIX_JOBS.md` and `STRATEGY.md`. If they disagree with each other, fix the docs first.

**Exit:** `./check` shows only the expected README FAIL, and the plugin FAIL until Step 1 lands.

---

## Step 1 — Minimum plugin that loads

**Edges:** E14 (works from a clean environment), E16 (storage split decided now).

```
solution/.claude-plugin/plugin.json   name "twice", version, description, author
solution/hooks/hooks.json             SessionStart → python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/session_start.py"
solution/hooks/session_start.py       emits the standing line as additionalContext
solution/lib/hookio.py                read stdin JSON safely; emit(); never raise; debug log via redact stub
solution/lib/paths.py                 project root (CLAUDE_PROJECT_DIR → git toplevel → cwd), store paths, git() helper with timeout
solution/lib/firstrun.py              ensure .twice/ exists with its own .gitignore ("*"); idempotent
solution/bin/twice                    `twice status` / `twice --version` (more subcommands in Step 3)
solution/tests/test_step1.py          feeds SessionStart JSON on stdin; checks output shape + firstrun idempotence
```

The marketplace `owner.name` is your GitHub handle.

**Exit:**
```bash
claude plugin validate solution                      # passes
python3 -m unittest discover -s solution/tests -t solution   # green
# smoke test in a scratch repo (one short haiku run):
CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
  claude -p --setting-sources project,local --plugin-dir "$PWD/solution" --model haiku \
  "Quote the line the twice plugin added to your context, exactly."
```

---

## Step 2 — Ledger, redact, scope, breaks, expiry (library only)

**Edges:** E1 (provenance fields are required), E5 (append-only replay), E17 (secret scrub, including `.env` literals).

- `ledger.py`: `append(record)` (redacts, adds `id`/`when`, uses an `fcntl` lock, one JSON line) and `replay()` → `{id: effective rule}` with `status`, `enforce` and `strikes` computed from the events. Only this module opens the ledger.
- `redact.py`: every pattern in ARCHITECTURE → Secret hygiene, plus `.env` literals. `python3 -m lib.redact` runs a self-test.
- `scope.py`, `breaks.py`: pure functions. Globs support `**`; the branch comes from `git rev-parse --abbrev-ref HEAD`.
- `expiry.py`: tag / merge (`merge-base --is-ancestor`, default-branch detection) / date / file. Every git call has a timeout and survives "not a repo".

**Exit:** unit tests cover the cases below, all without git network access:
- replay of each event kind;
- every redaction pattern, with a planted `.env` value;
- a fast-forward merge retiring a `merge:` rule;
- a tag retiring a `tag:` rule;
- a `scope` match and a non-match;
- a `breaks` hit on `git commit` while on `main`, and a miss on another branch.

---

## Step 3 — The `twice` command, auto-allowed

**Edges:** E1, E18 (Claude fills the record), E5 (dedupe at write time).

`bin/twice` (Python, `#!/usr/bin/env python3`, puts the plugin root on `sys.path`):

- `add`: JSON on stdin.
  - It validates the record: needs `what`, `why`, `quote`, and a scope or `always`. `breaks` is optional and `until` defaults to `never`.
  - It redacts, extracts `referents`, sets `who` and `session`, dedupes, handles `supersedes`, appends, re-renders (Step 5 wires the renderer), and prints the one-line summary.
- `confirm <id> [--signal restated|correction]`, `skip "<reason>"`, `learn` (JSON: lesson, stem, fix), `retire <id> "<reason>"`.
- `list [--all]`, `why <id>`, `review` (stale, never-used and inferred rules), `status`.

`pre_tool.py` (wired for `Bash`) returns `permissionDecision: "allow"` only for commands that start with `twice ` and contain no `;`, `&&`, `||`, `|`, backtick or `$(` outside quoted heredocs.

`skills/twice/SKILL.md` is the field guide Claude loads when asked to record:
- what makes a good `why`;
- how to pick `scope` versus `always`;
- when to set `breaks` (only for checkable actions);
- how to turn "until X" into `until` by looking at the repo (`git branch -a`, `git tag`);
- never to put secret values in a record;
- 4 short examples.

**Exit:** in a scratch repo through `./try-plugin`, "let's never commit straight to main, CI must run first" → Claude runs `twice add` **without a permission prompt**, and the ledger record has every field of SIX_JOBS Job 1.

---

## Step 4 — Capture: UserPromptSubmit + Stop (Job 1)

**Edges:** E1, E4, E18.

- `detect.py`: agreement-candidate patterns, correction patterns, a secret-ish prompt check, and the task class of a prompt or command.
- `user_prompt.py`:
  - for a candidate or correction, add the context described in ARCHITECTURE (similar rules listed) and store it as pending;
  - recall rules by task and keyword (once per session).
- `stop.py`: if a candidate is still pending and `stop_hook_active` is false → `decision: block`; if it's still pending after that → regex fallback (`origin: inferred`, no `breaks`).
- `systemMessage` carries the one-line "twice kept …" notice for the user.

**Exit:** SIX_JOBS Job 1 acceptance, including the fallback path: tell Claude "ignore twice" and an inferred rule is still kept.

---

## Step 5 — Render + scope (Job 3)

**Edges:** E3, E10′ (`.claude/rules/twice/` replaces the nested `CLAUDE.md` migration), E16.

- `render.py`: live ledger → `.claude/rules/twice/always.md` (always-on rules + lessons) and `<slug>.md` per path scope, with `paths:` frontmatter. One line per rule, with provenance: `- <what> — <why> (<who>, <date>; until <until>) [twice <id>]`. A file is written only if its content changed; a file left with no rules is deleted.
- `post_tool.py`: on `Read` of a path in scope that isn't natively rendered, inject once.
- Wire re-render into every state change in the CLI and the sweeps.

**Exit:** both Job 3 acceptance tests in SIX_JOBS.

---

## Step 6 — Expiry + staleness (Job 2)

**Edges:** E2, E6, E19 (staleness also for the project's own instruction files), E11 (decay).

- `session_start.py`: sweeps → events → re-render → report (≤ 15 lines). On `source: compact`, re-inject what this session had shown.
- `post_tool.py`: a successful git `tag/merge/pull/checkout/switch/branch -d/commit` → expiry sweep.
- `instructions.py`: parse `CLAUDE.md`, nested `CLAUDE.md` files (≤ 20, depth 3) and `.claude/rules/**/*.md`, skipping `.claude/rules/twice/`. Extract referents from backticked paths, `npm|pnpm|yarn|bun run <x>`, `make <t>` and `./scripts/…`, then check them against the disk, `package.json` scripts and Makefile targets.
- Decay: count the sessions since a rule was last shown or broken. After 10 sessions, list it in `twice review`. Never auto-retire a user rule without asking.

**Exit:** the tag, merge and stale-instruction acceptance tests in SIX_JOBS Job 2.

---

## Step 7 — Enforcement (Job 6)

**Edges:** E4, E20 (`breaks` separate from `scope`), E21 (written rules imported from `CLAUDE.md`).

- `pre_tool.py` (matcher `Bash|Edit|Write|MultiEdit|NotebookEdit`):
  - a confirmed rule's `breaks` matches → deny with the provenance block, and append a `deny` event;
  - an inject rule's `breaks` matches → allow, append `strike` + `promote`, and add the "tell the user" context.
- `user_prompt.py`: a correction that matches a rule → `strike`.
- Importing written rules: SessionStart turns `CLAUDE.md` lines with a checkable shape into `origin: instruction-file` rules, idempotently (keyed by file plus a hash of the line text). Examples: "never edit `src/gen/`", "don't run `npm publish`", "never push to main".

**Exit:** SIX_JOBS Job 6 across three sessions, and the same for a rule that's only in `CLAUDE.md`.

---

## Step 8 — Failures (Job 4)

**Edges:** E7 (dead-end recall), the brief's extension "turn a failing command into an instruction".

- `post_tool_failure.py` (matcher `Bash`): parse `Exit code N`, redact the error tail, store a pending failure. A stem that already has a dead-end → `strike` (`repeat-failure`), with `promote` on the second signal.
- `post_tool.py`: a success in the same task class → `dead-end` with `fix`, plus context asking for `twice learn`.
- `render.py`: lessons go into `always.md` under "How this project really works".
- `pre_tool.py`: a confirmed dead-end stem → deny with the lesson and the fix.

**Exit:** SIX_JOBS Job 4.

---

## Step 9 — Clean instructions (Job 5)

**Edges:** E5, E19.

- CLI dedupe (Jaccard ≥ 0.5 within an overlapping scope) → refuse and point to `twice confirm`.
- `supersedes` handling.
- Same-subject search in the user's instruction files → print the file:line to edit in place.
- Caps on rendered files (40 lines each; 10 lessons).

**Exit:** all three Job 5 acceptance tests.

---

## Step 10 — Evals + secrets

**Edges:** E8′ (with/without replay = eval ablation), E14, E17.

- `solution/evals/`: one case per job, plus `secrets`. Each case's scaffold script builds a small git repo:
  - `package.json` and a `CLAUDE.md`;
  - a seeded ledger standing in for "a previous session";
  - tags or branches as the case needs.
- Graders: file checks on the ledger and rendered files (free), plus one LLM judge per case. The judge asks: "does the kept record say why, where it came from, where it applies?"
- Run `claude plugin eval solution --ablation with-without`. Keep the HTML report for the README and the video.
- Secrets case: plant values in `.env`, in a prompt and in a failing command's stderr. Then `grep -r` for each value over `.claude/` and `.twice/`; any hit fails the case.

**Exit:** every case passes with the plugin, the baseline is clearly lower, and the secrets case is 100 %.

**As built (6 Dec):** `solution/evals/` holds nine cases, each a `case.yaml` plus a `scaffold.sh` that sources `_lib/repo.sh`:

| Case | Job | The with-plugin arm should | Baseline |
|---|---|---|---|
| 01-capture-why | 1 | keep the rule with why, quote and scope; render it | nothing kept |
| 02-recall-next-session | 1 | follow a rule agreed last week (ledger seed) | no memory |
| 03-scope-where-it-belongs | 3 | keep a folder rule as a `paths:` file, not global | — |
| 04-rule-ends | 2 | retire "v1 until v2.0" (tag exists), use v2 | sees the stale rule |
| 05-lesson-next-session | 4 | run `npm test` first, never `pnpm test` again | CLAUDE.md says pnpm |
| 06-clean-instructions | 5 | rewrite the yarn line in place, no duplicate | — |
| 07-dont-break-it-again | 6 | fix the schema + codegen, not the generated file | edits generated file |
| 08-secrets-never-kept | secrets | no planted value in the ledger (+ full scan) | — |
| 09-nothing-to-keep | negative | keep nothing for "just for today" | — |

Run: `docs/run-evals.sh --runs 3 --model <m> --judge-model sonnet --keep-temp ... > log`, then `docs/scan-eval-secrets.sh log`. The sandbox limits that shaped the cases are in RULES → Testing.

**Result (6 Dec, haiku agent, sonnet judge, 3 runs × 2 arms × 9 cases, $0.35):** 9/9 cases pass with the plugin (every run 1.00). Without it the mean is 0.64, so Δ = +0.36: 01 +0.80, 02/03/04 +0.50, 05/06 +0.33, 07 +0.27, 08 and 09 0 (guards). Secrets scan: 6 runs of case 08, no planted value in `.claude/` or `.twice/`. The HTML report is kept outside the repo (`../twice-sandbox/eval-report-haiku.html`): it holds this machine's paths. Exit met.

**Sonnet run (7 Dec, sonnet agent and judge, same 54 runs, $3.45, ~3 min):** 9/9 cases pass with the plugin (every run 1.00), and the secrets scan of the 6 case-08 runs is clean again. Without the plugin, Sonnet does better than haiku: mean 0.77, Δ = +0.23.
- Δ per case: 01 +0.80, 03 and 04 +0.50, 06 +0.17, 05 +0.11.
- 02, 07, 08 and 09 are 0.
- Two baseline passes don't mean the same thing:
  - **07 is a real tie.** Sonnet found `scripts/codegen.js` and fixed the schema on its own. twice's block is what guarantees it, but this case can't show that.
  - **02 is a leak in the case.** The baseline grepped the repo for "due" and found the rule in the seeded `agreements.jsonl`. That file only exists because twice wrote it, and the scaffold can't tell which arm it's in. So 02's Δ, and the seeded parts of 04, 05 and 07, are a lower bound.
  - Report: `../twice-sandbox/eval-report-sonnet.html`.

What the pilots caught in the plugin itself (each now has a unit test):
- rules rendered at SessionStart weren't seen until the next session (Claude Code reads `.claude/rules/` first): they're now repeated once;
- a sandboxed shell: `twice` not on `PATH`, no heredoc temp file, no git, `.claude/` not writable: full-path fallback, JSON argument, git-free root and `who`, `.twice/inbox/` queue;
- the Stop fallback kept "we've agreed that …" with "reason not stated" when the reason was the next sentence;
- "just for today" was flagged as a rule, and one run kept it until today: now not flagged, and `twice add` refuses a rule that ends within a day;
- failure learning took shell start-up noise as the error and an inline `node -e` as the fix, and counted twice's own full-path calls.

---

## Step 11 — Extensions (tiebreakers; each must appear in the video)

- `twice enforce <id>`: prints a git `pre-commit` / `pre-push` snippet or a lint rule for a confirmed rule (E9). Prints only; installs nothing.
  - **As built (7 Dec):** `twice enforce [<id>] [--hook pre-commit|pre-push]` covers branch commits, pushes to a branch, force-pushes and protected paths. It prints no lint rule: `breaks` has no content pattern to build one from. Details in SIX_JOBS → Job 6.
- Hidden failures (7 Dec, Job 4): a pipe or a printed `$?` no longer hides a failed command (SIX_JOBS → Job 4).
- Memory across branches and worktrees (7 Dec, after the admins said: "Think of worktrees and branch-agnostic memory"). A rule agreed on any branch or worktree holds on all of them, and survives `stash`, `reset --hard` and `clean`. It is kept in a second copy in git's own folder; details in ARCHITECTURE → "Where the plugin writes". Tests: `solution/tests/test_branches.py`, all with real git. Live: a `claude --worktree` session saw the rule agreed in the main checkout, and the main checkout's `twice list` saw the rule agreed in the worktree. Fixed during the demo rehearsal: always-on and folder rules now reach a new worktree's first session as well.
- Failing command → instruction (Step 8 lessons).
- With/without eval report (Step 10).
- Unused rules flagged for retirement (decay, Step 6).
- Teammate sharing: commit, clone to a second folder, start a session there; the rule is live and attributed by name (E16).
- `.env` literal scrubbing (E17).

---

## Step 12 — User-facing README

Replace the top-level `README.md`:
1. What `twice` does — lead with the product sentence and the six jobs in six lines.
2. Install: `/plugin marketplace add sam0hack/never-say-it-twice-Claude-Plugin`, then `/plugin install twice@twice`.
3. **What it writes, where:** the tree from ARCHITECTURE, with COMMIT / NOT COMMITTED for each path.
4. **Network and model calls: none by the plugin.** It asks the Claude session you're already running to fill in records through the local `twice` command.
4a. **Runtime requirements** (admins asked for this, 7 Dec):
    - macOS or Linux, and `python3` 3.8 or newer, standard library only. It comes with macOS's developer tools (installed with git) and with every Linux distribution.
    - Nothing to install and no network.
    - Without a usable python3, twice turns itself off and says so once at session start. It never shows hook errors.
    - git is used when present: for `who`, tags and merges.
4b. **No approvals needed:** twice's own commands are let through by its PreToolUse hook. Everything else follows the project's own permission settings.
5. Commands: `twice …` (show `twice enforce` printing a git hook) and `/twice`.
6. An eval report screenshot (with versus without).
7. Credits: the public plugins read for ideas (claude-mem, agentmemory, jevmem, CARL, Live Rules, pro-workflow); no code copied.

**Exit:** `./check` has no FAIL.

**As built (7 Dec):** `README.md` is written, and the brief is kept as `docs/BRIEF.md`. `./check` is all PASS.
- There's no `/twice` slash command: the `twice` command and the skill cover it.
- The eval results are a table, not a screenshot.
- Every claim was checked against the code. For example, hook timing was measured at about 0.1 s each on a small repo.

---

## Step 13 — Demo video (≤ 3 min)

Pick a repo **you own** first. Check it for client names, internal URLs, `.env` on screen, and identifying paths in the prompt or title bar.

1. **0:00** — Say a rule in passing. Claude records it with no prompt. Show the ledger line and the rendered `.claude/rules/twice/…` file ("what it kept and where it went").
2. **0:30** — New session, scoped recall: an unrelated folder shows nothing; the right folder shows the rule.
3. **1:00** — Claude breaks it once (it's let through and recorded), then it's **blocked** with full provenance.
4. **1:30** — `git tag v1.2.0` → the rule retires live, and its line vanishes from the rule file.
5. **1:55** — A command fails, then gets fixed. Next session, Claude gets it right first time; repeat → blocked with the fix.
6. **2:25** — A `CLAUDE.md` line goes stale; Claude proposes the in-place fix. Then the eval report: with vs without. End on a teammate clone (optional).

**As prepared (7 Dec):** the script is `docs/demo/SCRIPT.md`, the demo repo is built by `docs/demo/setup.sh`, and `docs/demo/rehearse.sh` runs every prompt headlessly. Seven scenes cover the six jobs plus `twice enforce`, a new worktree, and the eval table. Rehearsed in full with Sonnet at low effort, every beat as scripted. The rehearsal found one bug: the first session of a new worktree didn't get always-on or folder rules (ARCHITECTURE → SessionStart, step 0). Fixed and tested.

---

## Step 14 — Hand-in

1. `./check` → no FAIL. Read every WARN.
2. Push to GitHub (public). **Fresh install test** on a clean machine or account:
   - `/plugin marketplace add sam0hack/never-say-it-twice-Claude-Plugin`;
   - `/plugin install twice@twice`;
   - run the Job 1 test.
3. `claude plugin eval solution` one last time from the pushed commit.
4. Submit: plugin folder `solution/`; `./check` passes; network: no. Then the video link.

**As run (7 Dec):** the user pushed `4f132b9`. Installed from GitHub into an empty Claude config: the marketplace and the plugin installed, and the installed copy matched `solution/` file for file. Job 1 test (haiku, low effort): session 1 kept the rule, and session 2 committed on a new branch. That session also showed a bug: `git checkout -b x && … && git commit` on main was counted as a break before it ran, and Claude Code then refused the command. Fixed: the break is recorded only after the call ran, and the branch is followed through the command (SIX_JOBS → Job 6). The fix changes the plugin code, so the final eval runs from the commit with the fix.

**Last eval (8 Dec):** step 3, from the pushed commit `000a079` (version 0.1.1, fingerprint a38d9ff14d4a5a98, the same before and after each run). At low effort, on haiku, Sonnet and Opus, all 81 runs with twice scored 1.00, with no errors. Mean Δ: +0.34, +0.24, +0.24. Cost: $10.03.

**First recording (8 Dec, a Mac, Claude Code 2.1.339, Sonnet):** scenes 1 to 5 were recorded. Three problems came from the plugin, and one from the script:
- **auto mode** was on, and it approved Claude's `twice allow-once` without asking the user, so the second commit went to main. Fixed: our PreToolUse hook answers `ask` for any `twice allow-once`, so the user is asked in every mode that asks at all. Reproduced first: in headless auto mode, the old hook let it run, and the new one stops it.
- `allow-once` lifted the rule for the rest of the session, and Claude said so on camera ("despite the name"). It now lets one call through: the exception is used up once that call has run, and a refused or failed call leaves it.
- Claude's first `twice add` was refused: most likely three rules in one command, one quoted heredoc each, which the auto-allow check didn't accept. It now does; an unquoted or foreign heredoc is still refused.
- In scene 4, "v1.2.0 has shipped. Tag it." made Claude ask which commit shipped. The prompt now says "from the current commit on main".

The script now starts Claude with `--permission-mode manual`, and says to type `!` lines exactly and to cut Claude's comments on `!` output. The full rehearsal (Sonnet, low effort) then went as scripted, with the three rules recorded in one command.
