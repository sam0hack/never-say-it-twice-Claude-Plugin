# 2026-12-04T094444Z — strategy doc + edge tags into BUILD_GUIDE

**Their words:**

> Please continue. Respond to the user or make tool calls.

(Previous turn had already asked a strategy question; I'd offered three follow-up options via AskQuestion in that reply. On this turn I presented the options as a structured question and they picked *"Write docs/STRATEGY.md and tag the twelve edges into BUILD_GUIDE.md steps (Recommended)"*.)

**What I did:**

I wrote `docs/STRATEGY.md`: the twelve edges from the previous answer, pinned into three tiers with per-edge notes on *why it wins*, *traps*, *which job it implements*, and *which BUILD_GUIDE step builds it*. Also included:

- The one-sentence framing from the brief that decides the scored round (structured provenance over prose).
- A table predicting what the median entry will look like.
- A job-by-job table showing where the real score differential lives.
- An edge-to-build-step cheat sheet.
- A rough odds read: median = top-50, Tier 1 solid = plausibly top-10, Tier 1 + two Tier 2 + tight video = final-round contender.

Then I threaded the edge tags into `docs/BUILD_GUIDE.md`: each of Steps 2, 3, 4, 5, 6, 7, 8, 10, 11, 12 now has a one-line **Edges:** callout at the top naming the strategy edges that step implements, so the next session can't forget which parts of a given step carry the scoring weight. Step 8's command list gained `/memory enforce <id>` (edge E6). Step 12 gained an explicit fresh-checkout-from-/tmp sub-step (edge E11).

Updated `docs/README.md` reading order to put `STRATEGY.md` between `SIX_JOBS.md` and `BUILD_GUIDE.md`. Updated `.cursor/rules/plugin-build.mdc` to list `docs/STRATEGY.md` in the same spot, so a Cursor-side agent auto-reads it before `BUILD_GUIDE.md`.

Ran `./check`: two FAILs unchanged (plugin not built, user-facing README not rewritten — both expected until the build steps run), no new WARNs, 17 files scanned for secrets, all clean, both work-log entries now visible to `./check` and read as non-private. One WARN about `.worklog/` being uncommitted — I didn't commit; that's for the user to do (they haven't asked me to).

**Files changed:**

- `docs/STRATEGY.md` (new)
- `docs/README.md` (updated: added Strategy to reading order)
- `docs/BUILD_GUIDE.md` (updated: Edges callouts on Steps 2, 3, 4, 5, 6, 7, 8, 10, 11, 12; new slash command and fresh-checkout substep)
- `.cursor/rules/plugin-build.mdc` (updated: added Strategy to reading order)
- `.worklog/2026-12-04T094444Z-strategy-doc-and-edge-tags.md` (new, this entry)

**Where it stands:**

Done, for what they picked. The next session can open `docs/README.md`, read through `STRATEGY.md` once, then start `BUILD_GUIDE.md` Step 1. The strategy edges will show up in the right steps without having to cross-reference the strategy doc each time.
