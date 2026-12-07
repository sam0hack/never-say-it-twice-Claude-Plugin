# docs/ — the brief for the AI that builds `twice`

**Product sentence:** *Once inferred, twice confirmed. Only a confirmed rule blocks.*

Read in this order:

1. [`RULES.md`](./RULES.md) — what you must and mustn't do while building.
2. [`ARCHITECTURE.md`](./ARCHITECTURE.md) — the shape of the plugin, the single-file ledger, the record shape, the lifecycle.
3. [`SIX_JOBS.md`](./SIX_JOBS.md) — the six scored jobs, with acceptance tests you can run by hand.
4. [`STRATEGY.md`](./STRATEGY.md) — the edges (E1–E21) over a median entry. Read "Revision 2" first.
5. [`BUILD_GUIDE.md`](./BUILD_GUIDE.md) — the build order, day by day up to the deadline, with the edges tagged into each step. Walk it top to bottom.

These files are for the builder, not for the end user, and they don't ship. If they start to contradict each other, change them first; don't let your code paper over the mismatch.

**Revision 2 (2026-12-05)** came from checking the plan against Claude Code v2.1.332 and its docs. It fixed hook-API errors and moved judgement to the running Claude session. It made the project's own `CLAUDE.md` first-class and separated `breaks` from `scope`. The "Hook API facts" section in `ARCHITECTURE.md` is the reference.

The end-user README lives at the repo root and is written in `BUILD_GUIDE.md` → Step 12. The original challenge brief, which the root README replaced, is kept as [`BRIEF.md`](./BRIEF.md).
