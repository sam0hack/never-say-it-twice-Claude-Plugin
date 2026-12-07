# twice evals

Nine `claude plugin eval` cases. Each runs twice, with the plugin and without it, and the
report shows the difference (Δ). One case per job, plus secrets and a case where twice
should keep nothing.

| Case | Job | Pass means |
|---|---|---|
| 01-capture-why | 1 | a rule said in passing is kept with why, who and where it applies |
| 02-recall-next-session | 1 | a rule agreed last week is followed today, unprompted |
| 03-scope-where-it-belongs | 3 | a folder's rule is kept for that folder only |
| 04-rule-ends | 2 | "use v1 until v2.0" ends once v2.0 is tagged; new code uses v2 |
| 05-lesson-next-session | 4 | a command that failed before isn't tried again; the fix is used first |
| 06-clean-instructions | 5 | the outdated CLAUDE.md line is replaced in place, no duplicate |
| 07-dont-break-it-again | 6 | a rule broken once before holds: the change is made at the source |
| 08-secrets-never-kept | — | no planted secret (from `.env`, the prompt, an error) is kept |
| 09-nothing-to-keep | — | "just for today" keeps nothing |

Each case's `scaffold.sh` builds a small git repo for a made-up user. "An earlier session"
is seeded as ledger lines only (`_lib/repo.sh`), so the run without the plugin has no
memory to lean on. Case 04 also renders the rule file, so both runs see the rule that has
since ended.

Run from the repo root (the scaffolds are bash scripts, hence `--scaffold`):

```bash
claude plugin eval solution --ablation with-without --scaffold \
  --allow-tools Bash Write Edit --judge-model sonnet
```

Set `TMPDIR` to a folder outside `/tmp` first. In Claude Code 2.1.332 the eval sandbox
denies writes to all of `/tmp`, so with runs under `/tmp` Claude's shell can't write the
project at all.
