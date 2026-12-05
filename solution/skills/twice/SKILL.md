---
name: twice
description: Record a lasting project agreement, rule, correction or lesson with the `twice` command, so later sessions know who agreed it, why, where it applies and when it ends. Use when the user states a convention ("from now on…", "never…", "always…", "leave X alone until…", "use X, not Y"), says a rule again, corrects something you did against a rule, or when a twice hook asks you to record something.
---

# Recording with twice

`twice` keeps this project's agreements in `.claude/memory/agreements.jsonl`. It's on your PATH, and running it never needs approval.

## When the user agrees something that should outlast this task

1. Look at the repo first so the record is concrete: real folders for "that page", the real branch for "the redesign" (`git branch -a`), the real tag for "the release" (`git tag`). Run these lookups as separate commands.
2. Run `twice` **as its own Bash command**, never chained with `&&`, `;` or `|` to anything else. Pass the JSON in a heredoc with a quoted delimiter, with nothing after `EOF` but other plain `twice` commands:

```bash
twice add <<'EOF'
{"what": "Never commit straight to main; open a PR",
 "why": "CI has to run before anything lands",
 "quote": "let's never commit straight to main, CI has to run first",
 "scope": {"tasks": ["commit", "push"]},
 "breaks": {"tools": ["Bash"], "command": "\\bgit\\s+(commit|push)\\b", "branch": "main"},
 "until": "never"}
EOF
```

`twice add --help` lists every field.

3. Tell the user in one line what was kept and where it applies. The command prints that line.

If it's only about the current task ("for this PR, skip the tests"), don't record it. If a twice hook flagged the message and it isn't a lasting rule, run `twice skip "<why not>"`.

## Getting the fields right

- **what**: one imperative line. **quote**: the user's own words.
- **why**: the user's reason. If they gave none, write the evident one and end it with "(inferred)".
- **scope**: where it matters.
  - `paths` globs for parts of the code;
  - `tasks` for moments (commit, push, test, deploy, release, migrate, …);
  - `keywords` for topics, as distinctive words only: "migration", "checkout", not "main" or "code".

  Use `"always": true` only when nothing narrower fits.
- **breaks**: every concrete action that breaks the rule, so twice can block it once the rule is confirmed. Cover all the ways it can be broken: "never commit to main" is broken by both `git commit` and `git push` while on main. Use `null` when no single action breaks it, as with style rules or "prefer X".
  - File rule: `{"tools": ["Edit","Write"], "paths": ["src/legacy/**"]}`
  - Commit or push while on a branch: `{"tools": ["Bash"], "command": "\\bgit\\s+(commit|push)\\b", "branch": "main"}`
  - A command that's never allowed: `{"tools": ["Bash"], "command": "\\bnpm\\s+publish\\b"}`
- **until**: `never`, `tag:v1.2.0`, `merge:<branch>`, `date:2026-12-31`, `file:<path>:missing` or `file:<path>:exists`.
- Never put a secret's value in any field. Say where it lives instead: "staging DB credentials are in .env".

## The same rule again, or a replacement

`twice add` tells you when a rule looks like an existing one:

- The user said the same rule again: `twice confirm <id> --signal restated`
- They corrected you for breaking it: `twice confirm <id> --signal correction`
- It replaces the old rule: add `"supersedes": "<id>"` and run `twice add` again
- It really is a different rule: add `"distinct": true`

A confirmed rule with a `breaks` pattern blocks that action from then on. The deny message says who agreed it, when and why.

## When something failed and you found what works

```bash
twice learn <<'EOF'
{"lesson": "Run tests with npm test; pnpm isn't set up here", "why": "pnpm test failed: no pnpm-lock.yaml", "stem": "pnpm test", "fix": "npm test", "task": "test"}
EOF
```

## Looking things up

- `twice list` shows live rules.
- `twice why <id>` shows a rule's full provenance.
- `twice review` lists rules that need a human decision.
- `twice retire <id> "<reason>"` ends a rule.
