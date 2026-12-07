# 2026-12-07T153354Z — README banner; the code's version matches the manifest again

**Their words:**

> commited and pushed

> add image on readme from assets preview-logo-dark.png to make it more pro

**What I did:**

After "commited and pushed", I checked:
- local and GitHub were the same commit (9f80a70);
- a fresh clone from GitHub had fingerprint d59e2bc7346f52d6, the code of the final eval;
- `docs/demo/` and the last eval summary were on GitHub.

Their second message came in while I was checking.

They had since made three more commits (pushed, eb40e63): `plugin.json` at version 0.1.1 with an `icon` field, and `solution/.claude-plugin/logo/logo.png`.

The README banner:
- `assets/preview-logo-dark.png` is a 1800×700 dark banner: the logo, "twice", "Claude Code plugin".
- I put it at the top of the README inside a centered `<h1>`, with alt text, so the page keeps a real title without printing the name twice.
- I centered the tagline under it, and added `assets/` to the repo layout list.

Install check of eb40e63 from GitHub, in a new empty Claude config:
- the marketplace add and the install worked, and version 0.1.1 installed;
- the installed copy was identical to GitHub's `solution/`;
- `claude plugin validate` passed;
- hooks, lib, bin and skills are byte-identical to the evaluated push 9f80a70.

But one unit test failed on GitHub's code: `test_version_matches_manifest`. `plugin.json` said 0.1.1 and `solution/lib/__init__.py` still said 0.1.0. I set `VERSION = "0.1.1"`. All 184 tests pass, and `./check` shows no FAIL. The one WARN is the made-up demo email in the 133142Z entry, which I can't edit.

The plugin fingerprint is now a38d9ff14d4a5a98. It differs from the evaluated one only in the version string, the manifest's icon and the logo file.

**Files changed:**

- `README.md` (banner, centered tagline, `assets/` in the layout)
- `solution/lib/__init__.py` (`VERSION = "0.1.1"`)
- `.worklog/2026-12-07T153354Z-readme-banner-and-version-fix.md` (new, this entry)

**Where it stands:**

Waiting for them: commit `assets/`, the README and the version fix, and push. GitHub's repo has a failing test until then. I didn't commit or push.
