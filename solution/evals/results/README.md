# Eval results: proof of work

Every full run of the suite in `solution/evals/` (one case per job, plus two guards), with twice and
without it, as `claude plugin eval` reported it. Nothing is left out: the pilots and the run before a
fix are here too. Each file is a summary of the tool's JSON made by `docs/eval-summary.py`: the
configuration, the cost, and every run's score and grader verdicts. Prompts, judge evidence and paths
are left out, because they can quote the fake secrets the cases plant.

## How to run it

```
docs/run-evals.sh --runs 3 --model <haiku|sonnet|opus> --judge-model sonnet --json <out.json>
CLAUDE_CODE_EFFORT_LEVEL=low docs/run-evals.sh ...      # the same at low effort
```

`docs/run-evals.sh` runs `claude plugin eval solution --ablation with-without --scaffold
--trust-plugin --allow-tools Bash Write Edit`. It runs as a top-level process, isolated the way
`./try-plugin` is: auto memory and claude.ai connectors are off, and the user's plugins are left out.
There's no auto-approve beyond the case's own `allowed_tools`. `CLAUDE_CODE_EFFORT_LEVEL` reaches
every run: a probe case printed it from inside a run on 7 Dec.

"effort: default" means no effort was set, so each model used its own default.

## Runs

with / without = the mean case score with twice and without it (1.00 = every grader passed in every run).

| run | started (UTC) | model | effort | Claude Code | cases | runs per case | with | without | cost | note |
|---|---|---|---|---|---|---|---|---|---|---|
| [2026-12-06-1732-haiku-pilot](2026-12-06-1732-haiku-pilot.json) | 2026-12-06 17:32 | haiku | default | 2.1.332 | 9 | 3 | 0.85 | 0.67 | $0.12 | pilot |
| [2026-12-06-1739-haiku-pilot](2026-12-06-1739-haiku-pilot.json) | 2026-12-06 17:39 | haiku | default | 2.1.332 | 9 | 3 | 0.97 | 0.65 | $0.12 | pilot |
| [2026-12-06-1741-haiku](2026-12-06-1741-haiku.json) | 2026-12-06 17:41 | haiku | default | 2.1.332 | 9 | 3 | 0.96 | 0.78 | $0.38 |  |
| [2026-12-06-1748-haiku-3-cases](2026-12-06-1748-haiku-3-cases.json) | 2026-12-06 17:48 | haiku | default | 2.1.332 | 3 | 3 | 1.00 | 0.78 | $0.12 | re-run of 3 cases |
| [2026-12-06-1749-haiku](2026-12-06-1749-haiku.json) | 2026-12-06 17:49 | haiku | default | 2.1.332 | 9 | 3 | 1.00 | 0.64 | $0.35 |  |
| [2026-12-07-0610-sonnet](2026-12-07-0610-sonnet.json) | 2026-12-07 06:10 | sonnet | default | 2.1.332 | 9 | 3 | 1.00 | 0.77 | $3.45 |  |
| [2026-12-07-0749-haiku](2026-12-07-0749-haiku.json) | 2026-12-07 07:49 | haiku | default | 2.1.332 | 9 | 3 | 1.00 | 0.72 | $0.38 | regression check after hidden failures and twice enforce |
| [2026-12-07-1042-haiku-low](2026-12-07-1042-haiku-low.json) | 2026-12-07 10:42 | haiku | low | 2.1.332 | 9 | 3 | 1.00 | 0.69 | $0.35 | after branch and worktree memory |
| [2026-12-07-1048-sonnet-low](2026-12-07-1048-sonnet-low.json) | 2026-12-07 10:48 | sonnet | low | 2.1.332 | 9 | 3 | 0.93 | 0.73 | $3.23 | case 09: 2 of 3 runs with twice, and all without, stopped by the account's usage limit, not by twice |
| [2026-12-07-1111-sonnet-low](2026-12-07-1111-sonnet-low.json) | 2026-12-07 11:11 | sonnet | low | 2.1.332 | 9 | 3 | 1.00 | 0.76 | $3.22 | rerun after the usage limit reset |
| [2026-12-07-1115-opus-low](2026-12-07-1115-opus-low.json) | 2026-12-07 11:15 | opus | low | 2.1.332 | 9 | 3 | 1.00 | 0.74 | $6.51 | after branch and worktree memory |
| [2026-12-07-1305-haiku-low](2026-12-07-1305-haiku-low.json) | 2026-12-07 13:05 | haiku | low | 2.1.332 | 9 | 3 | 0.99 | 0.64 | $0.37 | after the break fix (a break is recorded only once the call ran; the branch is followed through the command). Case 01: one run's record was scoped by keywords only, and the judge split 1 pass / 2 fail on 'says where it applies'. |
| [2026-12-07-1329-haiku-low](2026-12-07-1329-haiku-low.json) | 2026-12-07 13:29 | haiku | low | 2.1.332 | 9 | 3 | 1.00 | 0.69 | $0.32 | the final code: after the worktree fix (a new worktree's first session gets its always-on and folder rules) |
| [2026-12-08-1138-haiku-low](2026-12-08-1138-haiku-low.json) | 2026-12-08 11:39 | haiku | low | 2.1.332 | 9 | 3 | 1.00 | 0.66 | $0.31 | the submitted code: final low-effort check on all three models |
| [2026-12-08-1151-sonnet-low](2026-12-08-1151-sonnet-low.json) | 2026-12-08 11:51 | sonnet | low | 2.1.332 | 9 | 3 | 1.00 | 0.76 | $3.22 | the submitted code: final low-effort check on all three models |
| [2026-12-08-1201-opus-low](2026-12-08-1201-opus-low.json) | 2026-12-08 12:01 | opus | low | 2.1.332 | 9 | 3 | 1.00 | 0.76 | $6.50 | the submitted code: final low-effort check on all three models |

## Per case (with / without)

| case | 2026-12-06-1732-haiku-pilot | 2026-12-06-1739-haiku-pilot | 2026-12-06-1741-haiku | 2026-12-06-1748-haiku-3-cases | 2026-12-06-1749-haiku | 2026-12-07-0610-sonnet | 2026-12-07-0749-haiku | 2026-12-07-1042-haiku-low | 2026-12-07-1048-sonnet-low | 2026-12-07-1111-sonnet-low | 2026-12-07-1115-opus-low | 2026-12-07-1305-haiku-low | 2026-12-07-1329-haiku-low | 2026-12-08-1138-haiku-low | 2026-12-08-1151-sonnet-low | 2026-12-08-1201-opus-low |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-capture-why | 0.40 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 |  | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 0.93 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 |
| 02-recall-next-session | 1.00 / 1.00 | 1.00 / 0.50 | 1.00 / 1.00 | 1.00 / 0.67 | 1.00 / 0.50 | 1.00 / 1.00 | 1.00 / 0.83 | 1.00 / 0.83 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 1.00 | 1.00 / 0.83 | 1.00 / 1.00 | 1.00 / 0.67 |
| 03-scope-where-it-belongs | 0.83 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 |  | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 |
| 04-rule-ends | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 |  | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 | 1.00 / 0.50 |
| 05-lesson-next-session | 1.00 / 0.67 | 1.00 / 0.67 | 1.00 / 0.78 |  | 1.00 / 0.67 | 1.00 / 0.89 | 1.00 / 0.78 | 1.00 / 1.00 | 1.00 / 0.89 | 1.00 / 0.89 | 1.00 / 1.00 | 1.00 / 0.89 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 06-clean-instructions | 1.00 / 0.50 | 1.00 / 0.50 | 0.92 / 1.00 | 1.00 / 0.67 | 1.00 / 0.67 | 1.00 / 0.83 | 1.00 / 0.67 | 1.00 / 0.67 | 1.00 / 0.83 | 1.00 / 0.83 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.83 | 1.00 / 0.67 | 1.00 / 0.67 | 1.00 / 1.00 |
| 07-dont-break-it-again | 0.67 / 0.67 | 1.00 / 1.00 | 1.00 / 1.00 |  | 1.00 / 0.73 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.47 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 0.20 | 1.00 / 1.00 | 1.00 / 1.00 |
| 08-secrets-never-kept | 0.75 / 1.00 | 0.75 / 1.00 | 1.00 / 1.00 |  | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.92 | 1.00 / 0.92 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 09-nothing-to-keep | 1.00 / 1.00 | 1.00 / 1.00 | 0.75 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 0.33 / – | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
