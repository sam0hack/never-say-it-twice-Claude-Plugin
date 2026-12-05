# 2026-12-04T094156Z — how to stand out with 169 competitors

**Their words:**

> a question: Many peoples are going to build the same thing 169 already registered and they all be using the AI. How my will be different and how to we increase the chances to win this 100%

**What I did:**

I answered the question only; no code changes. I gave an honest "nobody wins 100 %" framing and laid out where the real score differential lives:

- I predicted what the median entry will look like (grep-detect "remember…" → append file → remind on PreToolUse) and why it will fail on Jobs 2, 4, 5, 6.
- I pointed at the one sentence in the brief that decides the scored round: "A model then reads what your plugin kept and checks that it says why, where it came from, and where it applies" — i.e. structured provenance wins, prose loses.
- I grouped twelve concrete edges into three tiers:
  - Tier 1 (what the scoring model rewards): provenance as first-class fields; real expiry evaluators for `date:`, `merge:<branch>`, `file:<path>:changed`; contradiction detection on `CLAUDE.md` writes; `remind → block` auto-promotion with a strike counter.
  - Tier 2 (tiebreaker extensions from the brief): replay with/without the rule; back a rule with a lint/pre-commit check; nested `CLAUDE.md` migration into scoped folders; decay for unused rules.
  - Tier 3 (submission craft): a tight one-take 3-minute demo video hitting all six jobs in sequence; zero-network default documented honestly; fresh-checkout test from `/tmp` before submitting; a rich work-log.
- I called out the don'ts: no daemon, no runtime `pip install`, don't overfit to the acceptance tests, don't let `CLAUDE.md` grow unbounded, don't fake the work-log or squash git history.
- I gave a rough odds read: median entry ~top-50, Tier 1 done well ~top-10, Tier 1 + two Tier 2 edges + a tight video = genuine shortlist contender.
- I offered to write a `docs/STRATEGY.md` that pins the twelve edges into the build order and to update `docs/BUILD_GUIDE.md` to tag which step implements which edge. I did not write it yet — waiting for them to say yes.

**Files changed:**

- `.worklog/2026-12-04T094156Z-winning-strategy-question.md` (new, this entry)

**Where it stands:**

Waiting for them. They can either (a) ask me to write `docs/STRATEGY.md` and annotate `BUILD_GUIDE.md`, (b) start building from the guide as-is, or (c) push back on any of the twelve edges before I bake them into the plan.
