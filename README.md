<h1 align="center">
  <img src="assets/preview-logo-dark.png" alt="twice, a Claude Code plugin" width="720">
</h1>

<p align="center"><b>A project memory for Claude Code. Once inferred, twice confirmed. Only a confirmed rule blocks.</b></p>

You agree something in passing ("never commit straight to main, CI has to run first"), and twice keeps it: what was agreed, why, who said it, when, and where it applies. It brings the rule back where it belongs, ends it when its condition is met, learns from commands that fail, keeps the instruction files free of duplicates, and blocks the action once a rule is confirmed and broken again.

| Job | What twice does |
|---|---|
| Remember what was agreed, and why | Keeps a rule the first time it's said, with the reason, the person (`git user.name`), the date and their own words. Later sessions get it without being asked. |
| Know when a rule stops applying | Ends a rule on its condition: a date, a git tag, a branch merged, a file gone. Flags lines in your `CLAUDE.md` that point at code that moved, and rules unused for 10 sessions. |
| Apply a rule only where it belongs | A rule about `src/payments/` loads only when Claude works there. A rule about deploys comes up only when the task is a deploy. |
| Learn from what went wrong | When `pnpm test` fails and `npm test` works, it keeps "use `npm test`, not `pnpm test`" for the next session. This also catches failures hidden by `\| tail`. |
| Keep the instructions clean | A new rule replaces the old one instead of contradicting it. A retired rule's line disappears. A line in your `CLAUDE.md` is fixed in place, never duplicated. |
| Stop a rule being broken again | A rule said once reminds. The second signal (said again, a correction, or a break) confirms it, and then the breaking action is blocked, with where the rule came from. |

## Install

In Claude Code:

```
/plugin install twice --marketplace sam0hack/never-say-it-twice-Claude-Plugin
```

Or in two steps: `/plugin marketplace add sam0hack/never-say-it-twice-Claude-Plugin`, then `/plugin install twice@twice`. Start a new session afterwards.

**Requirements:** macOS or Linux, and `python3` 3.8 or newer. twice uses only Python's standard library; there is nothing to `pip install`. `python3` comes with macOS's developer tools (installed together with git) and with every Linux distribution. git is used when present (for who said it, tags and merges); twice also works in a folder without git.

If `python3` is missing or too old, twice turns itself off: the first hook of the session says so once, to you and to Claude, and every other hook stays silent. No hook errors.

**Approvals:** twice's hooks let its own `twice …` commands run without a permission prompt; that is the only thing they approve. Everything else Claude does follows your project's permission settings as usual.

**Turn it off for one session:** start Claude with `TWICE_DISABLE=1` in the environment.

## What it writes, and where

All of twice's data stays inside your project and its git folder.

```
<your project>/
  .claude/
    memory/agreements.jsonl    COMMIT. The ledger: every rule and every change to it, one JSON line each,
                               only ever appended to. The source of truth.
    memory/.gitattributes      COMMIT. `merge=union` for the ledger, so branches merge it without a conflict.
    rules/twice/               COMMIT. Written from the ledger; Claude Code loads these files by itself.
      always.md                  rules for every session, and lessons learned from failures
      <name>.md                  rules for one part of the code, with `paths:` frontmatter, so they load
                                 only when Claude works with matching files
  .twice/                      NOT COMMITTED. It holds its own .gitignore (`*`), so your .gitignore is untouched.
    session-<id>.json            what this session was shown, and commands that failed in it
    usage.json, failures.json    how often each rule came up; commands that failed across sessions
    last-call.json               the session id, for `twice` calls (the Bash tool doesn't get one)
    inbox/                       rules a sandboxed shell couldn't write to .claude/; the next hook moves them in
    debug.log                    hook errors, with secrets removed
  .git/twice/agreements.jsonl  NOT COMMITTED. This clone's copy of the ledger, shared by every branch and worktree.
```

- **Your `CLAUDE.md` is never rewritten by a hook.** When a line in it has gone stale or a new rule replaces it, twice tells Claude the file and line, and Claude proposes the edit to you. twice writes only its own files under `.claude/rules/twice/`, and only when their content changes, so `git status` stays quiet.
- **One memory for every branch and worktree.** A rule agreed on a feature branch also holds on `main`, and in every worktree, `claude --worktree` ones included. It also survives `git stash`, `reset --hard` and `clean`. Each clone keeps a second copy of the ledger in `.git/twice/`, which git never touches, and every hook copies over whatever one copy lacks. So the ledger on your current branch always holds every rule, ready to commit, and it merges between branches without conflicts.
  - A rule that only went away because of the branch comes back by itself, where its `CLAUDE.md` line or its folder is back.
  - A fresh clone gets what was committed.
  - A new worktree's first session has the rules too. Claude Code reads `.claude/rules/` before any hook runs, so twice writes the rule files into the worktree and repeats those rules in that first session.
  - To drop a rule, retire it with `twice retire`: a line deleted from the ledger by hand comes back from the clone's copy.
- **Teammates** who pull get the rules in `.claude/rules/twice/` through Claude Code itself, even without the plugin. With twice installed, their sessions also use the ledger: who agreed what and why, rules for a task, expiry and blocking.
- **`twice enforce`** only prints a git hook; it never installs one.

## Network and model calls

**None by the plugin.** It opens no network connection and calls no model. Judgement (what exactly was agreed, why, where it applies, until when) comes from the Claude session you're already running: twice's hooks ask that session to record it with the local `twice` command. Pattern matching is only the fallback. If Claude didn't record something that sounded like an agreement, twice asks once at the end of the turn, then keeps its own guess. A guess is marked `inferred` and can never block.

## Secrets

A secret in anything twice keeps scores the try at 0, so every string twice writes goes through `lib/redact.py` first. It masks:
- the literal values from your project's `.env` files (read into memory only);
- private keys and known token shapes (GitHub, GitLab, npm, AWS, Slack, Stripe, Google, OpenAI, Anthropic, JWT…);
- Authorization headers and passwords in URLs;
- `--password`-style flags and `KEY=value` pairs with a secret-sounding name;
- phrasing like "the staging password is …";
- long random-looking strings.

A record that can't be cleaned is dropped. The eval suite plants secrets in `.env`, in the prompt and in a failing command's output, then searches everything twice wrote. Nothing was found in any run.

## How it works

Seven hooks and one command. Each hook takes about a tenth of a second on a small repo. A hook never blocks your work by failing: an error is logged to `.twice/debug.log`, and the session goes on. Every hook starts by levelling the project's ledger with the clone's copy.

- **SessionStart:** ends rules whose condition came true, marks rules whose files are gone as stale, rewrites `.claude/rules/twice/`, and flags stale lines in your instruction files.
- **UserPromptSubmit:** spots an agreement or a correction and asks Claude to record it. It also brings up rules for the task at hand.
- **PreToolUse:** blocks a call that breaks a confirmed rule. A first break goes through. It follows the branch through the command, so `git checkout -b fix && git commit` on main isn't a break.
- **PostToolUse, PostToolUseFailure:** once a first break has really run, it confirms the rule and Claude tells you; a call that was refused or failed broke nothing. They also pair a failed command with the one that worked, and notice git tags and merges that end a rule.
- **InstructionsLoaded:** sees which rule files Claude Code loaded, so a rule isn't repeated.
- **Stop:** the backstop for an agreement Claude didn't record.

When a confirmed rule is broken, Claude gets this instead of running the command (real output):

```
twice: blocked by r-20261207-074608-da82 (Bash `git commit -am 'quick fix'` on branch main)
Rule:   Never commit straight to main; open a PR
Why:    CI has to run before anything lands
Agreed: 2026-12-07 by Sam Example ("never commit straight to main, CI has to run first")
Until:  never · Scope: task commit/push
Do it another way that keeps the rule. Only the user can make an exception: `twice allow-once r-20261207-074608-da82 "<their reason>"` (it asks them).
```

## Commands

Claude runs these for you. You can run them yourself too.

| Command | What it does |
|---|---|
| `twice list` (`--all`, `--json`) | live rules: what each says, where it applies, whether it blocks |
| `twice why <id>` | a rule's full story: why, who, when, the words used, strikes, and the check that fits it |
| `twice review` | rules that need a decision: stale, guessed, or unused for 10 sessions |
| `twice status` | where the memory lives and what it holds |
| `twice add`, `twice learn` | record a rule or a lesson (JSON; `twice add --help` lists the fields) |
| `twice confirm <id>` | the rule was said again: it is confirmed, and blocks if something concrete breaks it |
| `twice retire <id> "<why>"`, `twice revive <id> "<why>"` | end a rule, or bring one back |
| `twice skip "<why>"` | what sounded like a rule wasn't one |
| `twice allow-once <id> "<why>"` | let one call that breaks a blocked rule through, in this session; it always asks you, even in auto mode |
| `twice enforce [<id>] [--hook pre-push]` | print a git hook that backs confirmed rules outside Claude too |

### Backing a rule with a check

`twice enforce` turns confirmed rules into a plain-sh git hook. It needs only sh and git, so it works for teammates without the plugin. It covers rules a hook can check:
- no commits on a branch;
- no pushes to a branch;
- no force-pushes;
- files that must not change.

It installs nothing: save the output as `.git/hooks/pre-commit` (or `pre-push`) and make it executable. Rules about which commands Claude runs, like "use npm, not pnpm", are left out, with the reason: a git hook can't see shell commands, and it would stop you too.

## Does it help? With and without, measured

`solution/evals/` holds nine `claude plugin eval` cases, one per job plus two guards:
- **secrets:** nothing planted may be kept;
- **"just for today":** nothing at all should be kept.

Each case runs with twice and without it. The cases are scaffolded small repos for a made-up user, and "an earlier session" is seeded as ledger lines only.

Scores without twice (with twice, every case scored 1.00 in every run below):

| Case | haiku, low | Sonnet, low | Opus, low | haiku | Sonnet |
|---|---|---|---|---|---|
| 01 keep a rule said in passing, with its reason | 0.20 | 0.20 | 0.20 | 0.20 | 0.20 |
| 02 follow last week's rule without being asked | 0.83 | 1.00 | 0.67 | 0.50 | 1.00 |
| 03 keep a folder's rule for that folder only | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 |
| 04 end "use v1 until v2.0" once v2.0 is tagged | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 |
| 05 don't retry a command that failed before | 1.00 | 1.00 | 1.00 | 0.67 | 0.89 |
| 06 replace the outdated `CLAUDE.md` line in place | 0.67 | 0.67 | 1.00 | 0.67 | 0.83 |
| 07 don't hand-edit generated files | 0.20 | 1.00 | 1.00 | 0.73 | 1.00 |
| 08 secrets are never kept (guard) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| 09 "just for today" keeps nothing (guard) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| **mean gain with twice** | **+0.34** | **+0.24** | **+0.24** | **+0.36** | **+0.23** |

- **"low"** is `CLAUDE_CODE_EFFORT_LEVEL=low`, the effort the final round uses. The three low columns are the submitted code: commit `000a079`, version 0.1.1, run on 8 Dec after the push. The last two columns are earlier runs at each model's default effort (haiku 6 Dec, Sonnet 7 Dec). Every run: 3 per case and arm, Claude Code 2.1.332, judged by Sonnet.
- **02:** Sonnet without twice passed by finding the seeded ledger with grep. That file exists only because twice wrote it, so that gain is a lower bound.
- **05, 06, 07:** stronger models without twice sometimes get there alone: they retry the working command, fix the line, or work out the code generator. With twice, the result doesn't depend on that, and 07 is blocked outright.
- **The submitted code** includes two fixes from 7 Dec: one from the fresh install test, where a break now counts only once the call has run, and one from the demo rehearsal, where a new worktree's first session now gets its rules. On it, all 81 runs with twice scored 1.00 (9 cases, 3 runs, 3 models), with no errors, for $10.03 in all. Before the fixes, every low-effort run that wasn't cut short by the usage limit also scored 1.00 with twice. Between the two fixes, one haiku run missed in case 01: Claude scoped the rule by keywords only, and the judge voted 1 pass to 2 fail on "says where it applies".
- **Secrets, also outside the graders:** case 08 was re-run at low effort with its run folders kept. A scan of everything twice wrote, `.git/twice/` included, found none of the planted secrets.

**Proof of work:** every run is in [`solution/evals/results/`](solution/evals/results/README.md), each with its model, effort, Claude Code version, cost, and every grader's verdict for every run. That includes the pilots, a run that scored 0.96 before a fix, and a low-effort Sonnet run cut short by the account's usage limit, which was then re-run.

To run the suite: `docs/run-evals.sh --runs 3 --model <model> --judge-model sonnet`. Put `CLAUDE_CODE_EFFORT_LEVEL=low` in front to run it at low effort.

## Known limits

- **Spotting agreements is English-only.** Claude records the rule itself in any language; only the fallback guess is English.
- **Hidden failures need a recognisable failure line.** A failure piped into `tail` with no failure line from a known runner or package manager stays unknown. twice doesn't retire a lesson on such a run.
- **Rules pulled mid-session load next session.** Claude Code reads `.claude/rules/` when a session starts, so rules a teammate merged in while you work load from the next session on. Rules twice writes at session start are repeated once, so they apply at once.
- **`twice enforce` hooks are per clone.** `.git/hooks` isn't shared through git: each teammate saves the hook, or adds it to the hook tool the project already uses.

## Repository layout

```
solution/          the plugin: hooks/, bin/twice, lib/ (all the logic), skills/twice, tests/, evals/
                   (evals/results/: every eval run, summarised)
.claude-plugin/    the marketplace entry that installs solution/
docs/              how it was built: rules, architecture, the six jobs with acceptance tests, the plan,
                   and the original challenge brief (BRIEF.md)
docs/demo/        the demo video: the script, the demo repo it runs in (setup.sh), and a headless
                   rehearsal of every prompt (rehearse.sh)
.worklog/          the work log kept during the hackathon
assets/            the banner at the top of this README
```

Tests: `python3 -m unittest discover -s solution/tests -t solution`. They use no model calls: the hooks are fed event JSON the way Claude Code does.

## Credits

Ideas came from reading public Claude Code memory plugins: claude-mem, agentmemory, jevmem, CARL, Live Rules and pro-workflow. No code was copied, and none of their authors is connected with twice. jevmem's finding that a convention nothing in the prompt points at gets missed is why twice has always-on rules.

Built for the "Never say it twice" hackathon, with Claude Code.
