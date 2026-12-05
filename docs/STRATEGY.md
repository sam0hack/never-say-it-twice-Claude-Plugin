# Strategy — the edges that turn a median entry into a contender

Read this **after** `RULES.md` / `ARCHITECTURE.md` / `SIX_JOBS.md` and **before** `BUILD_GUIDE.md`. It doesn't change what you build — it changes **which parts of it you spend your time on**.

## The product sentence

> **Once inferred, twice confirmed. Only a confirmed rule blocks.**

Everything in this plugin flows from that sentence:

- First time the user states a convention, it becomes an **inferred** rule. It's recorded and surfaces in context, but it doesn't block anything.
- Second time the user states it (or the second time the agent violates it), it's promoted to **confirmed**. A confirmed rule blocks the matching tool call.
- A guess never blocks real work. Only a second signal does.

This is also why the plugin is called **`twice`**.

## Revision 2 — 2026-12-05 review (read this first)

A review against the brief and the live Claude Code docs (v2.1.332) changed six things. The edges below are updated in place, and the new ones are E17–E21. Step numbers inside the edge texts refer to the v1 guide; the cheat sheet at the bottom is current.

1. **Claude fills in the record (E18).** Regex can tell *that* something was agreed. On an unseen repo it can't say *why*, *where* and *until when*, which are exactly the fields the grader's model checks. Hooks now spot the moment and ask the running session to call `twice add` with required fields; regex is the fallback. There's no extra model call and no network.
2. **The project's own instructions are first-class (E19, E21).** Jobs 2, 5 and 6 name them: "an *instruction* gone stale", "*replace an outdated line*", "a *written* rule keeps getting broken". The plugin:
   - scans `CLAUDE.md` and `.claude/rules/` for dead referents;
   - steers Claude to edit a line in place;
   - imports written rules that can be checked.
3. **`breaks` is separate from `scope` (E20).** Where a rule matters is not the same as what breaks it. Only a rule with a concrete `breaks` pattern can ever block.
4. **Native path scoping replaces the nested-`CLAUDE.md` migration (E10′).** A rendered `.claude/rules/twice/<slug>.md` with `paths:` frontmatter loads only near matching files. Retiring or superseding a rule re-renders the files, so no stale line survives.
5. **Secret scrubbing goes beyond the `./check` patterns (E17):** `.env` literals, `KEY=value`, "the password is …", JWTs and high-entropy strings.
6. **Spec bugs fixed:**
   - PreToolUse denies through `hookSpecificOutput.permissionDecision`;
   - Claude is reached with `additionalContext`, not `systemMessage`;
   - failures arrive on `PostToolUseFailure`;
   - hooks run `python3`;
   - merge detection is fast-forward-safe.

   Testing moves to `claude plugin eval` with a with/without ablation (E8′).

**Cut for time:**
- command replay (E8 → the eval ablation);
- the nested `CLAUDE.md` migration (E10 → `.claude/rules/twice/`);
- the Stop-hook compaction pass;
- `violations.jsonl`;
- `TWICE_ENABLE_LLM`;
- five of the six slash commands.

## The grader run vs your demo video — two different projects

Per the hackathon admin clarification:

- **Grader run (scored).** Runs on *their own unseen repo*, on their account, with `./try-plugin`-equivalent isolation (no personal `~/.claude/` settings, no auto memory, no other plugins). The plugin must work from a **fresh clone** on *any* repo. Scoring is **one user, multiple sessions** — you are *not* scored on a teammate's agent picking things up.
- **Demo video (perception).** You pick a repo *you own and are comfortable showcasing*. **No client-proprietary code or sensitive data** in the recording. Show plugin features, way of thinking, core capabilities — not one beat.

Build for both. The acceptance tests in `SIX_JOBS.md` simulate the grader's unseen-project configuration; the six-beat script in `BUILD_GUIDE.md` Step 11 is for the video.

## The one sentence that decides the scored round

From the challenge brief:

> *A model then reads what your plugin kept and checks that it says **why**, **where it came from**, and **where it applies**.*

Most entries will store *what* was said. Yours stores *who*, *when*, *why*, *where it applies*, and *when it stops applying* — as **structured JSON fields with `source.quote` and `source.session`**, not prose.

## What the median entry looks like (169 competitors)

- A `UserPromptSubmit` hook that regex-detects "remember that…" and appends to a memory file.
- A `PreToolUse` hook that reads the memory file and reminds Claude.
- Rules stored as flat lines in `CLAUDE.md` or a sidecar.
- A demo video that shows one beat: *"I told it X, next session it remembered X."*

That passes Job 1 and *looks* like it passes Job 3. It fails on Jobs 2, 4, 5, 6.

## Where the real score differential lives

| Job | Median does | What scores | Fakeable? |
|---|---|---|---|
| 1. Remember agreed | Appends text | Structured `who/when/why/scope/until` + `source.quote` | Easy — everyone gets some of this |
| 2. Know when it stops | Nothing, or `/forget` | Auto-retire on `tag:<name>`, `merge:<branch>`, `date:…`, `file:<path>:missing`, referent gone | **Hard — most will skip tag + referent checks** |
| 3. Apply where it belongs | Loads all rules | Always-on vs matched split; glob + task + prompt scope | Medium |
| 4. Learn from failure | Nothing, or logs | Dead-ends recalled on same command shape; twice-confirmed promotion | **Hard** |
| 5. Keep instructions clean | Appends forever | Superseded-in-place in one append-only file; filtered out of context | **Hard** |
| 6. Stop being broken | Reminds forever | Confirmed rules block with quoted why + scope; inferred rules only inject | Medium-hard |

**If you nail Jobs 2, 4, 5, 6 while competitors half-do them, you win the scored round.**

---

## What the public memory plugins do and don't

Context for every edge below. From a landscape map on 1 Dec 2026:

| Behaviour | claude-mem | agentmemory | jevmem | CARL | Live Rules | pro-workflow | **twice** |
|---|---|---|---|---|---|---|---|
| Learns while you work | Yes | Yes | Yes | No | No | Yes | **Yes, no second model** |
| Who agreed what, when, why | Part | Part | Part | No | No | Part | **Yes, `who` included** |
| Right fact at the moment | Yes | Part | Part | Yes | Yes | Part | **Yes, once per match** |
| Unchanged fact not said again | Part | Part | Yes | Yes | Yes | Part | **Yes** |
| Notices a fact stopped being true | No | Part | Yes | No | No | No | **Yes, keeps the old line** |
| A rule ends when the release ships | No | No | No | No | No | No | **Yes, git tag** |
| Blocks the command that breaks a rule | No | No | Yes | No | No | Part | **Yes, confirmed only** |
| Fresh clone, no API key | No | No | No | Yes | Yes | Part | **Yes** |

Read these repos; do not vendor them. Absorb patterns, write your own code.

---

## The sixteen edges — in priority order

### Tier 1 — what the scoring model actually rewards

Nothing above matters if these aren't solid. Build them first.

#### E1. Provenance as a first-class field, not a comment

Every record carries these fields, as JSON, not as prose:

- `who` — `"you"` (user stated it) | `"inferred"` (hook guessed) | `"agent"`
- `when` — ISO 8601 UTC
- `why` — the reason, extracted from the turn or quoted from the user
- `source.quote` — the exact phrasing the user used
- `source.session` — session id + turn number
- `scope` — `{paths, tasks, match}`, or `always: true` for universal conventions
- `until` — `tag:<name>` | `merge:<branch>` | `date:YYYY-MM-DD` | `file:<path>:missing` | `never`
- `enforce` — `"inject"` | `"block"`
- `status` — `"live"` | `"superseded"` | `"retired"` | `"stale"`

**Why it wins:** the grader LLM reads the store and asks structured questions. Fields answer directly; prose makes the grader guess.

**Trap:** the one-liner temptation. "Use npm not pnpm" is a comment, not a rule. Expand it to the full record every time.

**Implements:** Job 1. **Build step:** BUILD_GUIDE Step 2 (shared lib) and Step 4 (UserPromptSubmit).

#### E2. Expiry on `tag:<name>` as the headline case

`git tag` is one command with no ambiguity: *"the release shipped"* is a tag event, and tags are what the brief's own example ("end a rule when its condition is met") points at.

Implement all these evaluators, **in this order of priority**:

1. **`tag:v1.2.0`** — `git tag --list` contains it → retire. The headline case; demo this one.
2. `merge:<branch>` — `git merge-base --is-ancestor <branch> <default>`. This catches fast-forward merges and works without a remote.
3. `date:YYYY-MM-DD` — compare to today.
4. `file:<path>:missing` — the file the rule referenced no longer exists.
5. `never` — allowed but logged on creation.

**Why it wins:** almost nobody will build the tag detector as the *primary* case. Everyone will do dates. Tag is the one the brief literally hints at.

**Trap:** don't rely on `gh` or any external CLI. `git tag --list` and `git log` only.

**Implements:** Job 2. **Build step:** BUILD_GUIDE Step 3 (SessionStart) and Step 6 (PostToolUse).

#### E3. Always-on vs matched rules

jevmem's own measurement: a convention that nothing in the prompt points at was missed until they added always-on. Fix this up front.

Every rule has a flag:

- `always: true` — surfaces every session in context (universal conventions: "use semicolons", "commit messages in imperative mood"). No keyword, no path scope.
- `always: false` — only surfaces when `scope.paths`, `scope.tasks`, or `scope.match` matches.

Both always-on and matched rules can be `enforce: "inject"` or `enforce: "block"`.

**Why it wins:** this closes the hole the median entry will have. A plugin that only surfaces on keyword hits will miss half the rules the grader cares about.

**Trap:** every rule going `always: true` makes `SessionStart` context huge and the plugin forget-what-matters. Keep always-on for rules with no natural anchor; use matched for everything else.

**Implements:** Job 3. **Build step:** BUILD_GUIDE Step 2 (scope matcher) and Step 3 (SessionStart).

#### E4. Twice-confirmed promotion

Every rule is created `enforce: "inject"` (inferred). It only promotes to `enforce: "block"` (confirmed) on the second signal:

- User states the convention again (same scope, same subject), or
- Agent performs the matching action after an `inject` reminder was already delivered this session.

Every observed signal increments `strikes`. On `strikes >= 2` → promote `inject → block`.

Record every denial as a `deny` event in the ledger: `{ref, tool, input_hash, when}`.

**Why it wins:** the grader runs the same forbidden action three times. A plugin that goes inject → inject → block reads as *learning*. A plugin that blocks on the first guess is intrusive and brittle.

**Trap:** promotion is on *second signal*, not strict strike-counting of violations alone. A user restating the rule out loud is also a promotion signal — probably the main one.

**Implements:** Jobs 1, 6. **Build step:** BUILD_GUIDE Step 4 (UserPromptSubmit) and Step 5 (PreToolUse).

#### E5. Superseded-in-place in one append-only file

One file: `.claude/memory/agreements.jsonl`. Append-only. Never rewritten.

- When a new rule contradicts an older one on the same subject/scope, the older one's status flips to `"superseded"`.
- The flip happens by appending a new record of kind `"superseded_by"` referencing both ids. The original line is never touched.
- The context loader ignores `status: "superseded"`, `"retired"`, `"stale"`. It only loads `"live"`.

No separate `history.jsonl`, no `rules.json`. One ledger, one filter.

**Why it wins:** this is the cleanest answer to Job 5. Replace-in-place without losing history, no file surgery, append-only writes are crash-safe.

**Trap:** contradiction detection needs same-subject matching. v2: Jaccard only *lists* candidate rules, and Claude decides by passing `"supersedes": "<id>"` to `twice add`. Don't supersede on unrelated rules. The event kind is `supersede`.

**Implements:** Job 5. **Build step:** BUILD_GUIDE Step 7 (compaction).

#### E6. Referent-staleness check

Separate from expiry: if a rule's `why` or `what` quotes a file, script, or path, and that file/script no longer exists (or the quoted key is gone from `package.json`), the rule becomes `status: "stale"`. Stale rules don't enforce and don't surface. They show up in `/twice review` for the user to confirm or drop.

**Why it wins:** this is the "instruction gone stale because the code moved" case from the brief, which almost no public plugin handles.

**Trap:** don't over-reach. Only check referents that are *explicitly quoted* in the rule's `what`/`why` fields. Don't try to infer whether unrelated code moved.

**Implements:** Job 2. **Build step:** BUILD_GUIDE Step 3 (SessionStart).

---

### Tier 1b — added in revision 2

#### E17. Secret scrubbing that holds up against a hostile grader

The `./check` regexes are the floor, not the ceiling. Also scrub:
- literal values from the project's `.env*` files (read into memory, never written);
- `KEY=value` where the key name looks secret;
- natural phrasing ("the password is X");
- JWTs, `sk_live_`, `AIza…` and Slack webhooks;
- high-entropy strings of 32+ characters.

The scrub runs inside `ledger.append` and on every other write (session files, debug log, rendered rules), including what Claude passes to `twice add`.

**Why it wins:** one leak scores the try 0, and "remember the staging password is …" is the most obvious test to write. **Implements:** all jobs. **Build step:** 2, 10.

#### E18. The running session fills in the record

Hooks detect; Claude decides.
- UserPromptSubmit spots a candidate or correction and asks Claude, through `additionalContext`, to run `twice add` with JSON: `what`, `why`, `quote`, `scope`, `breaks`, `until`.
- Claude resolves "that page" to a real glob and "the redesign" to a real branch by looking at the repo.
- Our own PreToolUse auto-allows the `twice` command (strictly validated), so the user sees no permission prompt.
- If nothing was recorded, Stop asks once; after that the regex fallback keeps an inferred rule.

**Why it wins:** the scored round is natural language on an unseen repo. Structured fields filled in by a model beat regex on exactly what the grader checks. **Trap:** don't let the CLI accept a record without a `why` and a scope. **Implements:** Jobs 1, 4, 5. **Build step:** 3, 4.

#### E19. Instruction-file hygiene

At SessionStart, scan `CLAUDE.md`, nested `CLAUDE.md` files and `.claude/rules/**/*.md` for referents: backticked paths, `npm run x`, `make t`, `./scripts/…`. Check each against the disk, `package.json` and the `Makefile`, and report dead ones with file:line and what exists instead; Claude proposes the in-place fix. On `twice add`, find lines in those files on the same subject and steer Claude to an in-place edit instead of a second line.

**Why it wins:** this is literally "an instruction gone stale because the code moved" and "replace an outdated line" from the brief, on files the grader will have seeded. **Implements:** Jobs 2, 5. **Build step:** 6, 9.

#### E20. `breaks`: what breaks a rule, separate from where it applies

`breaks: {tools, paths, command, branch}`. Enforcement matches `breaks`; surfacing matches `scope`. `null` means the rule never blocks. It's branch-aware: "never commit to main" only bites on `main`.

**Why it wins:** blocking on scope denies every edit in a folder. That false positive would wreck the demo and lose the grader's trust. **Implements:** Job 6. **Build step:** 2, 7.

#### E21. Written rules count

A line in the user's `CLAUDE.md` that can be checked ("never edit `src/gen/`", "don't push to main") is imported as an `origin: instruction-file` rule. Being written down counts as the first signal, so the first observed break promotes it and the next one is blocked.

**Why it wins:** "When a *written* rule keeps getting broken": the grader can test Job 6 without ever telling the plugin anything. **Implements:** Job 6. **Build step:** 7.

---

### Tier 2 — tiebreaker extensions from the brief

The brief says: *"Extensions don't add points, but if two shortlisted entries are tied, the one with more extensions wins."*

#### E7. Dead-ends recalled on same command shape

Save failed approaches as `kind: "dead-end"` records. On `PreToolUse`, before Claude runs a `Bash` command, hash the command stem and compare against stored dead-ends in the same scope. If matched, inject *"tried this already on <date>, failed because <why>"*.

**Trap:** hash the *stem* (the first non-flag tokens), not the full command: `pnpm test` and `pnpm test -- --watch` share a dead-end. v2: a failing Bash command fires **`PostToolUseFailure`** (verified), not PostToolUse. A PreToolUse reminder arrives *after* the command ran, so lessons reach Claude through the rendered `always.md` and at prompt time, and a confirmed dead-end is denied with its fix.

**Implements:** Job 4 extension. **Build step:** BUILD_GUIDE Step 5 (PreToolUse) and Step 6 (PostToolUse).

#### E8′. With/without, through `claude plugin eval` *(the brief's "replay with and without" extension)*

v2 replaces re-running commands inside hooks, which was slow, risky and hard to show. Each job becomes an eval case on a scaffolded repo, and `claude plugin eval solution --ablation with-without` runs it with and without `twice`. The report shows which moments the plugin changes. It's our regression suite, a README asset and a video beat.

**Implements:** extension, all jobs. **Build step:** BUILD_GUIDE Step 10.

#### E9. Back a rule with a shell-level check *(explicit extension in the brief)*

When a rule confirms, if it has a testable shape, generate (but don't install) a defence outside Claude: pre-commit snippet, lint rule, husky hook. Print it via `/twice enforce <id>` and let the user opt in.

**Implements:** Job 6 extension. **Build step:** BUILD_GUIDE Step 8.

#### E10′. Rendered `.claude/rules/twice/` with `paths:` frontmatter

v2 replaces the nested `CLAUDE.md` migration. Path-scoped live rules render into `.claude/rules/twice/<slug>.md` with `paths:` frontmatter, which Claude Code loads natively only when Claude works with matching files (verified in the memory docs). Always-on rules and lessons go into `always.md`. Rendering is a pure function of the live ledger: retiring or superseding a rule removes its line. A teammate without the plugin still gets the rules.

**Implements:** Jobs 3 and 5, plus E16. **Build step:** BUILD_GUIDE Step 5.

#### E11. Decay for unused rules *(explicit extension in the brief)*

A rule not matched in ≥ 5 sessions flags `stale` and on next match surfaces a "still true?" nudge. Dismissed twice → auto-retire. Count sessions, not days.

**Implements:** Job 2 extension. **Build step:** BUILD_GUIDE Step 3.

#### E16. Git-native sharing with a teammate *(extension explicitly encouraged by admin clarification)*

Admin: *"Anything committed to the repo, like CLAUDE.md, reaches Dave without the plugin. Anything kept or gathered only by the plugin reaches him only if he has it installed. Either way works, as long as you show or mention it."*

We're committed-by-default:

- `.claude/memory/agreements.jsonl` and the rendered `.claude/rules/twice/` are committed. The rendered rules reach a teammate **even without the plugin**, because Claude Code loads `.claude/rules/` natively.
- `.twice/` is session-local and ignores itself: it has its own `.gitignore` with `*`.
- The `who` field holds the author's git `user.name` (resolved at capture time), so when Dave pulls and loads a rule, he sees *who* agreed it, not just that someone did.
- When Dave installs `twice`, his `SessionStart` replays the ledger and he gets the full rule state Sam's sessions built. When Dave doesn't install it, he still sees whatever is in `CLAUDE.md` (because Claude Code loads that natively) — so the plugin's edits to `CLAUDE.md` reach him too.

**Why it wins:** this isn't scored but it's explicitly called out as a demo-worthy extension. Costs nothing — our data model already gives it to us for free — but needs to be *shown*.

**Trap:** everything committed, the rendered files included, has gone through redaction (E17).

**Implements:** extension beyond the six jobs. **Build step:** BUILD_GUIDE Step 11 (one demo beat: `git pull` as a teammate, show the ledger arrives, show the rule enforces on their machine).

---

### Tier 3 — submission craft (free points competitors will fumble)

#### E12. The demo video is 80 % of the perceived quality

Three minutes, one take, screen only. Six beats (see BUILD_GUIDE Step 11). First 30 seconds must earn attention: lead with a decision captured in one session and enforced in a new one. Show the store file on screen when it changes. Narrate the *why*, not the *how*.

#### E13. No network and no model calls of our own, documented honestly

No `urllib`, no `curl`, no API SDK, no `claude -p`. Judgement comes from the Claude session the user is already running, which calls the local `twice` command (E18). The README says exactly that, and the submission's network question gets a truthful "No".

#### E14. Fresh-checkout test before submitting

Before pushing: `cd /tmp && git clone <your repo> twice-fresh && cd twice-fresh && ./check && ./try-plugin ~/<some-project>`. All six acceptance tests must pass from a clone, not just in your working tree. Scoring runs `--setting-sources project,local` with `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` — so anything in your personal `~/.claude/` that was making the plugin look good will be absent.

#### E15. A rich, specific work-log

`./check` verifies `.worklog/` exists. The grader reads it. A thin log suggests a thin plugin. Record what you tried, what you dropped, and why — per-reply, don't backfill.

---

## Edge → build-step map (cheat sheet)

| Edge | BUILD_GUIDE step(s) |
|---|---|
| E1. Provenance as fields (incl. `who` from `git config user.name`) | 2, 3 |
| E2. `tag:` headline expiry (+ merge/date/file) | 2 (lib), 6 (sweeps) |
| E3. Always-on vs matched rules | 5 (render + scope) |
| E4. Twice-confirmed promotion | 4 (corrections), 7 (breaks → strike → promote) |
| E5. Append-only replay, supersede | 2, 9 |
| E6. Referent staleness (twice rules) | 6 |
| E7. Dead-ends recalled | 8 |
| E8′. With/without via eval ablation | 10 |
| E9. Shell-level check snippet | 11 |
| E10′. `.claude/rules/twice/` rendering | 5 |
| E11. Decay for unused rules | 6 |
| E12. Demo video arc | 13 |
| E13. No network, documented | 12 |
| E14. Fresh install test | 1, 14 |
| E15. Rich work-log | continuous |
| E16. Git-native teammate sharing | 5, 11 |
| E17. Secret scrub incl. `.env` literals | 2, 10 |
| E18. The running session fills in the record | 3, 4 |
| E19. Instruction-file hygiene | 6, 9 |
| E20. `breaks` separate from `scope` | 2, 7 |
| E21. Written rules count | 7 |

## Rough odds read (honest)

- **Median entry only:** top-50 at best, no shortlist.
- **Tier 1 solid (E1–E6):** shortlist candidate, plausibly top-10.
- **Tier 1 + two of Tier 2 + a tight 3-minute video:** genuine final-round contender, where the tiebreaker is "more extensions wins."

Nothing guarantees a win — the scored round has variance no solo builder controls. These sixteen edges turn a lottery ticket into a defensible top-tier submission.

## The vibe check

The brief's own line: *"your agent should need you less than it did at kick-off."* The product sentence does the same work from the other side: *"once inferred, twice confirmed — only a confirmed rule blocks."* A viewer should feel both when they watch the demo.
