# 2026-12-05T104959Z — absorb the Twice borrow-map; rename to `twice`

**Their words:**

> what about this https://twice-borrow-map-vwom.pages.cursorusercontent.com/ should we add this to increase the chances to win and make a great plugin ?

Then:

> [pasted: full text content of the "Borrow map" page from https://twice-borrow-map-vwom.pages.cursorusercontent.com/, about 90 lines — a landscape map of six public memory plugins (claude-mem, agentmemory, jevmem, CARL, Live Rules, pro-workflow), a six-beat loop (capture/record/index/recall/block/retire), a requirements-covered table, a 20-row "what to take" list, a "leave behind" table, five "beyond the brief" notes, a sample record JSON, a four-beat demo table, and a final section on hooks and install. Working name "Twice". Says the map is prep, not code.]

Then, after I asked AskQuestion follow-ups, they picked:

- Scope of edits: *All of them — rewrite STRATEGY, ARCHITECTURE, SIX_JOBS, BUILD_GUIDE to absorb the Twice map (Recommended)*
- Rename: *Yes, rename to 'twice' — shorter, matches the product sentence, better install command*

**What I did:**

First try at the URL came back empty — only the shell "This page could not be loaded. Try again" and the title "Twice borrow map". I verified via `curl -sIL` that the host is `*.pages.cursorusercontent.com` with `etag: W/"...cursor-auto-viewer-v11..."` — it's a Cursor-hosted Canvas viewer, not a public plugin or library. That confirmed the content was a per-user artifact, not something to integrate.

They pasted the full page content in the next turn. I gave an honest review: four insights are sharper than what was in our `docs/STRATEGY.md` (twice-confirmed product sentence, `tag:` as the headline expiry type, always-on vs matched rules, superseded-in-place with one file), one is new ("world moved, so rule is stale" referent check), one of their claims is weaker than they framed it (tag-retirement being a unique differentiator — the brief itself hints at it so most serious entries will try), and three things from our plan are worth keeping (structured `source.quote`/`source.session` provenance, six-beat demo arc, dedicated `violations.jsonl`). I also flagged the "do not vendor" line in the map and reinforced it: read the referenced plugins for ideas, don't copy code.

Then I rewrote the four build docs to absorb the map, and renamed the plugin to `twice`:

- Rewrote `docs/STRATEGY.md`: added the product sentence at the top ("once inferred, twice confirmed — only a confirmed rule blocks"), added a landscape table comparing twice to the six public plugins, expanded from twelve to fifteen edges organised the same three tiers. New edges: E3 (always-on vs matched rules), E4 reframed as twice-confirmed promotion (not just strike-counter), E5 superseded-in-place single file, E6 referent-staleness check, E7 dead-ends recalled on command-stem match. Promoted `tag:<name>` to the headline expiry type (E2). Renamed env var in E13 to `TWICE_ENABLE_LLM`. Kept the rough odds read and the edge-to-step cheat sheet.
- Rewrote `docs/ARCHITECTURE.md`: replaced the multi-file store (`decisions.jsonl` + `lessons.jsonl` + `rules.json` + `history.jsonl` + `violations.jsonl`) with a single append-only ledger `agreements.jsonl` filtered by replayed events (`superseded_by`, `retired`, `stale`, `confirm`). Added the new record shape with `source.quote`, `source.session`, `always`, `enforce`, `status`. Listed the five other `kind` values (dead-end, superseded_by, retired, stale, confirm). Rewrote the lifecycle section around four hooks (plus optional Stop). Promoted `tag:<name>` to the headline expiry case in the evaluator order. Added a referent-staleness section using `source.referents` extracted at rule creation. Added the twice-confirmed promotion section with the deny-reason template.
- Rewrote `docs/SIX_JOBS.md`: tightened each job around the single-ledger model. Job 1 explicit about `who: "you"` vs `who: "inferred"` and `source.quote` being the sentence. Job 2 has `tag:` as the headline acceptance test, plus a separate acceptance test for referent-staleness. Job 3 has separate acceptance tests for always-on and scoped rules. Job 4 lands dead-end records on the same subject with dedupe; promotes at strikes >= 2. Job 5 has separate dedupe and supersession acceptance tests, with the ledger staying append-only. Job 6 walks through the inject → inject → block promotion and shows the full provenance deny message.
- Rewrote `docs/BUILD_GUIDE.md`: twelve steps retained but each has updated Edges callouts and sub-points. Step 1 now includes renaming in both manifests. Step 2's `lib/` list has `shown.py` for session-local injected-rule dedupe. Step 3 implements the tag-first expiry order and the always-on injection list. Step 4 is now explicit about the twice-confirmed path (first = inject, second = confirm event + possibly block). Step 5 adds dead-end recall on `Bash` command-stem match. Step 6 adds live expiry sweep on successful `git tag` / merge / branch-delete. Step 7's compaction stays Jaccard-based but all state changes are append-only ledger events. Step 10 renames the env var and adds a Credits section listing the public plugins we read (without vendoring).
- Rewrote `docs/README.md` with the product sentence at the top and the updated reading order.
- Rewrote `.cursor/rules/plugin-build.mdc` with the product sentence, the new single-ledger paths, the renamed env var, the vendoring prohibition, and the updated reading order.
- Updated `docs/RULES.md`: switched Data section to single-ledger description, renamed env var to `TWICE_ENABLE_LLM`, added a new "Vendoring" section banning code copy from the six public plugins, added a new "The twice rule" section pinning the product constraint.
- Renamed the plugin in both manifests: `solution/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` → `name: "twice"` with the new description. Owner name left as `"Your name"` (placeholder, as it came).

Ran `./check` after the edits: still the same two expected FAILs (plugin not built; user-facing README is still the challenge brief), same two WARNs (Claude Code CLI not available here; `.worklog/` entries not committed). Secret scan passes across 18 files. Three worklog entries now visible, all read as non-private.

What I did **not** do: commit anything; vendor any code from the referenced public plugins (I read none of them — only absorbed ideas from the map's text); start building in `solution/`; touch `check`, `try-plugin`, `.worklog/README.md`, or the `<work-log>` block in `CLAUDE.md`.

**Files changed:**

- `docs/STRATEGY.md` (rewritten)
- `docs/ARCHITECTURE.md` (rewritten)
- `docs/SIX_JOBS.md` (rewritten)
- `docs/BUILD_GUIDE.md` (rewritten)
- `docs/README.md` (rewritten)
- `docs/RULES.md` (updated: Data, Network, new Vendoring + twice-rule sections)
- `.cursor/rules/plugin-build.mdc` (rewritten)
- `.claude-plugin/marketplace.json` (renamed to `twice`, updated description)
- `solution/.claude-plugin/plugin.json` (renamed to `twice`, updated description)
- `.worklog/2026-12-05T104959Z-absorb-twice-map-rename.md` (new, this entry)

**Where it stands:**

Done. The design is now coherent around the "twice" product sentence and the single-ledger model. Next session can open `docs/README.md`, walk `BUILD_GUIDE.md` top to bottom, and start on Step 1 (minimum plugin that loads) in a Claude Code session from the repo root. No code written yet in `solution/`.
