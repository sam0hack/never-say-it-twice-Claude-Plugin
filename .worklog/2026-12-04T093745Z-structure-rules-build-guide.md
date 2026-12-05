# 2026-12-04T093745Z — structure, rules and build guide for another AI

**Their words:**

> create a structure and rule and guild to build this for other AI. based on README.md  and this "Never say it twice
>
> [pasted: the hackathon brief from the Proxify challenge page, about 90 lines — timeline, rules, six core capabilities, submission form questions, FAQ]"

**What I did:**

I read the starter kit (`README.md`, `CLAUDE.md`, `check`, `try-plugin`, `.claude-plugin/marketplace.json`, `solution/.claude-plugin/plugin.json`, `.claude/settings.json`, `.worklog/README.md`) to understand the hand-in rules, how `./check` scores the repo, and what `./try-plugin` loads and leaves out.

I then wrote a four-doc brief another AI (or future-me in Claude Code) can follow to build the plugin:

- `docs/README.md` — reading order index.
- `docs/RULES.md` — hard constraints: only touch `solution/`/`docs/`/`.worklog/`, keep `./check` green, stdlib Python only, no runtime `pip install`, no network by default, secret-redaction on every write, don't edit the work-log block in `CLAUDE.md`, don't squash/force-push, first commit lands after kick-off.
- `docs/ARCHITECTURE.md` — folder layout under `solution/` (`hooks/`, `skills/`, `agents/`, `commands/`, `lib/`), the runtime store under `<user-project>/.claude/memory/` (`decisions.jsonl`, `lessons.jsonl`, `rules.json`, `index.json`, `violations.jsonl`, `history.jsonl`), concrete JSON record shapes with `who`/`when`/`why`/`scope`/`expires`, and the mapping from the six jobs onto Claude Code hook events (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`).
- `docs/SIX_JOBS.md` — one spec per scored job (trigger, behaviour, what it writes, acceptance test you can run by hand), plus a shared "Secret hygiene" section with the patterns to strip.
- `docs/BUILD_GUIDE.md` — a thirteen-step build order (minimal plugin loads → shared `lib/` → each hook in turn → `CLAUDE.md` compaction → slash commands → optional skill → README → demo video → hand-in) with an exit test after each step.

I also added `.cursor/rules/plugin-build.mdc` (alwaysApply) so an agent opening this repo in Cursor automatically gets the hard constraints and the pointer into `docs/`.

I didn't write any plugin code (no files under `solution/` beyond what shipped). I didn't touch `check`, `try-plugin`, `CLAUDE.md`'s work-log block, or `.worklog/README.md`.

I ran `./check`: it prints two expected FAILs (`solution/` still holds only `plugin.json`; `README.md` is still the challenge brief) and two WARNs (no Claude Code CLI on this host; no work-log entries yet — this one is the first). The secret scan passed across 14 files.

**Files changed:**

- `docs/README.md` (new)
- `docs/RULES.md` (new)
- `docs/ARCHITECTURE.md` (new)
- `docs/SIX_JOBS.md` (new)
- `docs/BUILD_GUIDE.md` (new)
- `.cursor/rules/plugin-build.mdc` (new)
- `.worklog/2026-12-04T093745Z-structure-rules-build-guide.md` (new, this entry)

**Where it stands:**

Done, for the thing they asked for — the structure, rules and build guide now exist. The plugin itself isn't built; the next session should open `docs/README.md` and walk `BUILD_GUIDE.md` top to bottom, starting with Step 1 (a minimum plugin that loads).
