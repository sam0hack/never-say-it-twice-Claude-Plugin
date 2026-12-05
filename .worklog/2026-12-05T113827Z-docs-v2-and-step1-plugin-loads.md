# 2026-12-05T113827Z — docs patched to v2; Step 1 (plugin loads) built and tested

**Their words:**

> yes, patch the docs and start Step 1

**What I did:**

Before rewriting, I checked the plugin manifest reference. Files in a plugin's `bin/` are on the Bash tool's `PATH`. Shell-form hook commands must quote `"${CLAUDE_PLUGIN_ROOT}"`. `author` is expected in `plugin.json`.

I patched the builder docs to "v2" so they match what I'd found:
- `docs/ARCHITECTURE.md` (rewritten):
  - who does what: hooks spot the moment, the running Claude session fills in the record through a `twice` command, and the command validates and writes;
  - a record shape with `breaks` separate from `scope`, and `origin`;
  - event kinds and the twice rule in replay;
  - rendered `.claude/rules/twice/` files;
  - a corrected lifecycle (PostToolUseFailure, Stop backstop);
  - fast-forward-safe merge expiry, wider secret scrubbing (including `.env` literals);
  - a "Hook API facts" section.
- `docs/SIX_JOBS.md` (rewritten): updated behaviour and acceptance tests for all six jobs, plus a secrets acceptance test.
- `docs/BUILD_GUIDE.md` (rewritten): 15 steps with a day-by-day plan to submit Tuesday 8 Dec.
- `docs/RULES.md`: code-style rules (python3, hooks never crash, current hook API, Python 3.8 syntax, no literal fake secrets in committed files); the data layout; "no network, no model calls by the plugin, the running session fills in records"; instruction-file edits; testing; the twice rule.
- `docs/STRATEGY.md`: a "Revision 2" section; E8 and E10 replaced; E2, E4, E5, E7, E13 and E16 corrected; new E17–E21; the cheat sheet updated.
- `docs/README.md` and `.cursor/rules/plugin-build.mdc`: brought in line.

Step 1 (the minimum plugin that loads):
- The manifest gained `author`, `repository` and `keywords`. The marketplace owner is the GitHub handle `sam0hack`.
- `hooks/hooks.json` wires SessionStart to `python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/session_start.py"`.
- `lib/hookio.py` (safe stdin, current output format, never crashes, logs only file:line on error), `lib/paths.py` (project root shared by hooks and the command, time-boxed git), `lib/firstrun.py` (`.twice/` that ignores itself).
- `bin/twice` with `status` and `--version`; `solution/.gitignore` for bytecode caches.
- `tests/test_step1.py`: 15 tests, including Python 3.8 syntax, no network imports, nothing written to a fresh project, never crashing on bad input, and the kill switch.

Results:
- The unit tests are green.
- `claude plugin validate solution` passes.
- Two short haiku runs with try-plugin's isolation flags on a scratch repo (a small amount of their Claude usage): Claude quoted the SessionStart line exactly. Started from a subfolder, it ran bare `twice status`, which found the project root.
- `./check` FAILed once on my own ARCHITECTURE.md: a literal basic-auth URL example matched its secret regex. I reworded it and added a rule to RULES.md. `./check` now shows only the expected README FAIL and the uncommitted-work WARN.

I did not commit anything.

**Files changed:**

- `docs/ARCHITECTURE.md`, `docs/SIX_JOBS.md`, `docs/BUILD_GUIDE.md` (rewritten)
- `docs/RULES.md`, `docs/STRATEGY.md`, `docs/README.md`, `.cursor/rules/plugin-build.mdc` (edited)
- `.claude-plugin/marketplace.json`, `solution/.claude-plugin/plugin.json` (edited)
- `solution/.gitignore`, `solution/bin/twice`, `solution/hooks/hooks.json`, `solution/hooks/session_start.py`, `solution/lib/__init__.py`, `solution/lib/paths.py`, `solution/lib/firstrun.py`, `solution/lib/hookio.py`, `solution/tests/__init__.py`, `solution/tests/test_step1.py` (new)
- `.worklog/2026-12-05T113827Z-docs-v2-and-step1-plugin-loads.md` (new, this entry)

**Where it stands:**

Step 1 is done and verified. Nothing is committed yet: their first commit since kick-off is still to come, and I've asked whether to make it. Next is Step 2: ledger, redact, scope, breaks and expiry.
