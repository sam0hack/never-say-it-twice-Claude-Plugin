#!/usr/bin/env python3
"""docs/eval-summary.py <aggregate.json> --name <name> --effort <level> [--code <text>] [--note <text>]
docs/eval-summary.py --fingerprint      the fingerprint of the plugin code as it is now

Builder tool (doesn't ship): turn one `claude plugin eval --json` result into a summary that is
safe to commit, in solution/evals/results/<name>.json, and rebuild solution/evals/results/README.md
from every summary there.

Kept: the configuration (Claude Code version, model, effort, judge, runs, concurrency), the cost
and time, and for every case, arm and run: the score, pass/fail of each grader, turns, cost and
any error. Left out: prompts, judge evidence, explanations and file paths. Those can quote the
fake secrets the cases plant, and the paths are this machine's.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
RESULTS = HERE / "solution" / "evals" / "results"
sys.path.insert(0, str(HERE / "solution"))

from lib import redact  # noqa: E402

_NAME = re.compile(r"^[a-z0-9][a-z0-9.-]{2,60}$")


def fingerprint():
    """sha256 over the plugin's shipped code (not tests, evals or results), so a result can name
    the exact code that ran even when it wasn't committed yet."""
    h = hashlib.sha256()
    base = HERE / "solution"
    for top in (".claude-plugin", "bin", "hooks", "lib", "skills"):
        for f in sorted((base / top).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                h.update(f.relative_to(base).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def _clean(text):
    if not isinstance(text, str):
        return text
    return redact.redact(text[:300], HERE)[0]


def _round(x, n=4):
    return round(x, n) if isinstance(x, (int, float)) else x


def summarize(d, effort, code, note):
    suite = d.get("suite") or {}
    out = {
        "claudeVersion": d.get("claudeVersion"),
        "startedAt": d.get("startedAt"),
        "durationSeconds": d.get("durationSeconds"),
        "costUsd": _round(d.get("costUsd"), 2),
        "partial": d.get("partial"),
        "config": {
            "model": suite.get("modelOverride") or "default",
            "effort": effort,
            "judgeModel": suite.get("judgeModel"),
            "ablation": suite.get("ablation"),
            "concurrency": suite.get("concurrency"),
            "plugin": [{"name": p.get("name"), "version": p.get("version")} for p in suite.get("plugins") or []],
            "code": code,
        },
        "note": note,
        "aggregates": {k: _round(v) for k, v in (d.get("aggregates") or {}).items()},
        "cases": [],
    }
    for c in d.get("cases") or []:
        case = {"name": c.get("name"), "runsPerCase": c.get("runsPerCase"), "maxTurns": c.get("maxTurns"),
                "graders": [{"name": g.get("name"), "type": g.get("type")} for g in c.get("graders") or []],
                "aggregates": {k: _round(v) for k, v in (c.get("aggregates") or {}).items()}, "arms": {}}
        for arm, runs in (c.get("arms") or {}).items():
            case["arms"][arm] = [{
                "score": _round(r.get("score")), "passed": r.get("passed"), "turns": r.get("turns"),
                "costUsd": _round(r.get("costUsd")), "durationSeconds": r.get("durationSeconds"),
                "error": _clean(r.get("error")),
                "graders": {g.get("name"): g.get("passed") for g in r.get("graders") or []
                            if g.get("scored", True)},
            } for r in runs]
        out["cases"].append(case)
    return out


def _mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return sum(xs) / len(xs) if xs else None


def _fmt(x):
    return "{:.2f}".format(x) if isinstance(x, (int, float)) else "–"


def index():
    rows, cases = [], {}
    for f in sorted(RESULTS.glob("*.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        a, cfg = s.get("aggregates") or {}, s.get("config") or {}
        with_ = _mean([(c.get("aggregates") or {}).get("score") for c in s["cases"]])
        without = _mean([(c.get("aggregates") or {}).get("scoreWithout") for c in s["cases"]])
        rows.append("| [{}]({}) | {} | {} | {} | {} | {} | {} | {} | {} | ${} | {} |".format(
            f.stem, f.name, (s.get("startedAt") or "")[:16].replace("T", " "), cfg.get("model"), cfg.get("effort"),
            s.get("claudeVersion"), len(s["cases"]), s["cases"][0].get("runsPerCase") if s["cases"] else "–",
            _fmt(with_), _fmt(without), "{:.2f}".format(s.get("costUsd") or 0), s.get("note") or ""))
        for c in s["cases"]:
            ag = c.get("aggregates") or {}
            cases.setdefault(c["name"], {})[f.stem] = "{} / {}".format(_fmt(ag.get("score")), _fmt(ag.get("scoreWithout")))
    names = [f.stem for f in sorted(RESULTS.glob("*.json"))]
    per_case = ["| case | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for case in sorted(cases):
        per_case.append("| {} | {} |".format(case, " | ".join(cases[case].get(n, "") for n in names)))
    text = """# Eval results: proof of work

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
{}

## Per case (with / without)

{}
""".format("\n".join(rows), "\n".join(per_case))
    (RESULTS / "README.md").write_text(text, encoding="utf-8")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("result", nargs="?")
    ap.add_argument("--name")
    ap.add_argument("--effort", default="default")
    ap.add_argument("--code", default=None, help="which plugin code ran, e.g. a commit")
    ap.add_argument("--note", default="")
    ap.add_argument("--index-only", action="store_true")
    ap.add_argument("--fingerprint", action="store_true")
    a = ap.parse_args(argv)
    if a.fingerprint:
        print(fingerprint())
        return 0
    RESULTS.mkdir(parents=True, exist_ok=True)
    if not a.index_only:
        if not a.result or not a.name or not _NAME.match(a.name):
            ap.error("give a result file and --name like 2026-12-07-sonnet-low")
        d = json.loads(Path(a.result).read_text(encoding="utf-8"))
        s = summarize(d, a.effort, a.code, a.note)
        (RESULTS / (a.name + ".json")).write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
    index()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
