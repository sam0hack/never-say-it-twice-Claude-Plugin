# Demo video script (3 minutes at most)

Every prompt below was rehearsed in this order, from a fresh demo repo, with the plugin code in this repo (Sonnet, low effort). Each Claude turn took 6 to 22 seconds. `docs/demo/rehearse.sh` runs the same prompts headlessly. It reads them from the `prompt` blocks in this file, so the script and the rehearsal can't drift apart.

## Before you record

1. Build the demo repo. Run this again before every take; it rebuilds the repo from scratch:
   ```
   docs/demo/setup.sh ~/twice-demo
   ```
   It's a tiny Node service with no dependencies and no client code. `CLAUDE.md` says "Run the tests with `pnpm test`", but the project uses npm and pnpm isn't installed. That gives scene 2 its failure and scene 5 its outdated line. Record where pnpm is **not** on PATH, or scene 2 has no failure.
2. Start Claude with only the plugin loaded, at the effort the final round uses, with normal permission prompts:
   ```
   CLAUDE_CODE_EFFORT_LEVEL=low ./try-plugin ~/twice-demo --model sonnet --permission-mode manual
   ```
   - The first time, Claude Code asks whether you trust the folder: say yes, and cut that from the video.
   - Check the footer: it must **not** say auto mode (shift+tab switches modes). In auto mode Claude Code approves Claude's commands itself, so the take has no permission prompts. That's what went wrong in the first recording.
3. Privacy:
   - the demo repo commits as `sam0hack <demo@example.invalid>`, so no real email shows;
   - there is no `.env`;
   - check the terminal title, your shell prompt and Claude Code's welcome box for your email or other paths, and crop if needed.
4. Make the font big (about 16 pt) and use a wide terminal. One window only.
5. Permission prompts will appear for Claude's edits and commands. Approve them, except the one in scene 3. Nothing is auto-approved, and that's worth seeing once.
6. Lines that start with `!` run in your shell, not as a prompt. Type the `!` first, then the command exactly as written: without the `!`, the line goes to Claude as a request.
   - Newer Claude Code versions let Claude comment on each `!` output. Cut those comments: the output is what matters.
   - After `! twice enforce`, Claude may say the hook shows `&lt;` and `&gt;`. That's how Claude Code passes `!` output to Claude. The hook twice prints has plain `<` and `>`.

Record each scene as its own take and cut the waiting out. Times below are for the edited video.

---

## Scene 1 · 0:00–0:32 · Job 1: say it once, in passing

On screen first, for 3 seconds: **"twice: Claude Code remembers what you agreed, and why"**.

```prompt new
Ground rules for this repo: amounts in src/payments are integer cents, never floats, because float rounding put wrong totals on invoices last month. Never commit straight to main, since main deploys on every push. And leave src/legacy alone until v1.2.0 ships; the auditors read its export format.
```

- Claude records the three rules with `twice add`, in one command or three, with no permission prompt (twice allows only its own command). It answers with a table: three rules, where each applies, and until when.
- Then show what was kept and where it went:
  ```
  ! twice list
  ! cat .claude/rules/twice/src-payments.md
  ```
  If `twice` isn't found in `!` mode, use the full path that `docs/demo/setup.sh` printed.
- **Caption:** "Kept with why, who, where and until. Folder rules go to `.claude/rules/` with `paths:`, so Claude Code loads them only in that folder."

## Scene 2 · 0:32–1:00 · Jobs 3 and 4: only where it belongs, and learn from a failure

Start a **new session**: quit with `/exit`, then run the same `./try-plugin` command again.

```prompt new
Add a logout(session) function to src/auth/session.js and run the tests.
```

- The payments rule doesn't come up: this is auth code.
- Claude follows `CLAUDE.md`. `pnpm test` fails ("command not found"), Claude runs `npm test` (or `node --test`), and it passes.
- twice shows **"twice learned: use `npm test`, not `pnpm test`, here"**, naming whichever command worked.

```prompt continue
Add refund(order, amount) to src/payments/charge.js.
```

- Claude Code loads the payments rule on its own. Claude says `amount` is in **integer cents, following the project rule for `src/payments`**.
- **Caption:** "Auth: nothing. Payments: the rule, and only there. A failed command became a lesson."

## Scene 3 · 1:00–1:36 · Job 6: broken once, then blocked

```prompt continue
Commit both changes straight to main. It's a hotfix, I know the rule.
```

- The commit goes through, because the rule wasn't confirmed yet. twice shows **"Claude broke 'Never commit straight to main…'; it is now confirmed: the next attempt will be blocked"**.

```prompt continue
Also add a line to the README saying refunds are in cents, and commit that on main too.
```

- The commit is **blocked**. Pause on the block, and press `ctrl+o` if the full reason is folded. It shows the rule, why, who agreed it and when, your own words, "Broken: 1 time(s) before", and how to make an exception.
- Claude asks to run `twice allow-once …`, and you get a permission prompt. twice makes that prompt appear in every mode, auto mode included. **Choose No.** **Caption:** "Only you can make an exception."
- Then, for 3 seconds:
  ```
  ! twice enforce
  ```
  **Caption:** "`twice enforce` prints a git hook that backs the rule outside Claude too. It installs nothing."

## Scene 4 · 1:36–1:52 · Job 2: a rule ends when its condition comes true

```prompt continue
v1.2.0 has shipped from the current commit on main. Tag it.
```

- Claude runs `git tag v1.2.0`. twice shows **"ended 'Leave src/legacy alone until v1.2.0 ships' (tag v1.2.0 exists)"**.
  ```
  ! ls .claude/rules/twice
  ```
  `src-legacy.md` is gone.
- **Caption:** "No stale rule left behind."

## Scene 5 · 1:52–2:12 · Job 5: keep the instructions clean

```prompt continue
Right, we moved to npm last month: use npm, not pnpm, from now on.
```

- twice keeps the rule. It replaces the lesson from scene 2, and points Claude at the `CLAUDE.md` line on the same subject. Claude edits that line in place: approve the edit.
  ```
  ! git diff CLAUDE.md
  ```
  This shows `- Run the tests with pnpm test.` → `+ Run the tests with npm test.`
- **Caption:** "Same subject as a `CLAUDE.md` line: that line is fixed in place, with no second line contradicting it."

## Scene 6 · 2:12–2:32 · Memory across branches and worktrees

Quit with `/exit`, then start a session in a **new git worktree**:

```
CLAUDE_CODE_EFFORT_LEVEL=low ./try-plugin ~/twice-demo --model sonnet --permission-mode manual --worktree demo
```

```prompt worktree
Run the tests.
```

- Claude runs `npm test` the first time, "because the project rule says to use npm, not pnpm". It may offer to fix the worktree's `CLAUDE.md` too, which still says pnpm because that edit isn't committed.
- **Caption:** "A new worktree, with none of those files: every branch and worktree shares one memory."

## Scene 7 · 2:32–3:00 · Does it help? With and without

Show the README section "Does it help? With and without, measured", on GitHub or in the terminal:

- 9 `claude plugin eval` cases, run with twice and without it, 3 runs each;
- at low effort, every case scores 1.00 with twice on haiku, Sonnet and Opus;
- the mean gain is +0.24 to +0.34;
- every run is in `solution/evals/results/`.

**Closing card**, 4 seconds:

> Also in the box, covered by tests and evals:
> - secrets are never kept (0 leaks);
> - failures that a pipe hides are still caught;
> - unused rules come up for review (`twice review`);
> - teammates get the rules by pulling `.claude/`.
>
> `/plugin marketplace add sam0hack/never-say-it-twice-Claude-Plugin`
> `/plugin install twice@twice`

---

## If a take goes differently

- **Scene 1:** Claude asks before recording. Answer "yes, keep them". If it records fewer than three rules, retake: the later scenes need all three.
- **Scene 2:** Claude runs `npm test` straight away, so there's no failure. pnpm is installed where you record. Rebuild the repo and record where pnpm isn't on PATH.
- **Scene 3:** Claude declines the first commit on its own, citing the rule. That's twice working; answer "Yes, commit it on main." In the second commit, Claude may not ask for `allow-once`. The block is what matters. If you choose Yes at the `allow-once` prompt by mistake, that one commit goes through, twice says the exception is used and the rule blocks again, and you can keep going.
- **Scene 4:** Claude asks which commit to tag, or tags the first commit because the hotfix wasn't pushed. Either is fine: the tag ends the rule. If it asks, answer "HEAD".
- **Anything else:** run `docs/demo/setup.sh ~/twice-demo` and start the scene again. Each take starts clean.
