"""Step 2: the ledger — append-only writes, replay, and the twice rule."""

import json
import sys
import threading
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import ledger, paths, redact  # noqa: E402
from tests.util import Fake, make_dir, rm  # noqa: E402

COMMIT_RULE = {
    "kind": "rule", "what": "Never commit straight to main; use a PR",
    "why": "CI has to run before anything lands", "who": "Sam Example", "origin": "user",
    "source": {"quote": "let's never commit straight to main", "session": "s1"},
    "scope": {"tasks": ["commit"]},
    "breaks": {"tools": ["Bash"], "command": r"\bgit\s+(commit|push)\b", "branch": "main"},
    "until": "never",
}
MONEY_RULE = {
    "kind": "rule", "what": "In src/payments money is Money, never number",
    "why": "float rounding bugs in totals", "who": "Sam Example", "origin": "user",
    "source": {"quote": "use Money there", "session": "s1"},
    "scope": {"paths": ["src/payments/**"]}, "breaks": None, "until": "never",
}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.root = make_dir()
        redact._env_cache.clear()

    def tearDown(self):
        rm(self.root)

    def raw(self):
        return paths.ledger_path(self.root).read_text(encoding="utf-8")

    def test_append_assigns_id_and_when_and_writes_one_line(self):
        stored = ledger.append(self.root, COMMIT_RULE)
        self.assertTrue(stored["id"].startswith("r-"))
        self.assertRegex(stored["when"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        lines = self.raw().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["what"], COMMIT_RULE["what"])

    def test_append_never_writes_a_secret(self):
        rec = dict(MONEY_RULE, why="the staging password is {} by the way".format(Fake.password),
                   source={"quote": "token " + Fake.github})
        stored = ledger.append(self.root, rec)
        self.assertIsNotNone(stored)
        data = self.raw()
        self.assertNotIn(Fake.password, data)
        self.assertNotIn(Fake.github, data)

    def test_mostly_secret_record_is_dropped(self):
        rec = dict(MONEY_RULE, what=Fake.github, why=Fake.random_token, source={"quote": Fake.aws})
        self.assertIsNone(ledger.append(self.root, rec))
        self.assertFalse(paths.ledger_path(self.root).exists())

    def test_born_inject_even_if_record_claims_block(self):
        ledger.append(self.root, dict(COMMIT_RULE, enforce="block"))
        (s,) = ledger.state(self.root).values()
        self.assertEqual((s["status"], s["enforce"], s["strikes"]), ("live", "inject", 0))

    def test_second_signal_promotes_rule_with_breaks(self):
        rid = ledger.append(self.root, COMMIT_RULE)["id"]
        s, promoted = ledger.add_strike(self.root, rid, "violation", detail="git commit on main")
        self.assertTrue(promoted)
        self.assertEqual((s["enforce"], s["strikes"]), ("block", 1))
        s2, promoted2 = ledger.add_strike(self.root, rid, "correction")
        self.assertFalse(promoted2, "promote is appended once")
        kinds = [r["kind"] for r in ledger.read_all(self.root)]
        self.assertEqual(kinds, ["rule", "strike", "promote", "strike"])

    def test_rule_without_breaks_never_blocks(self):
        rid = ledger.append(self.root, MONEY_RULE)["id"]
        for _ in range(3):
            s, promoted = ledger.add_strike(self.root, rid, "restated")
            self.assertFalse(promoted)
        self.assertEqual((s["enforce"], s["strikes"]), ("inject", 3))
        ledger.append(self.root, {"kind": "promote", "ref": rid, "reason": "forged"})
        self.assertEqual(ledger.state(self.root)[rid]["enforce"], "inject")

    def test_inferred_rule_never_blocks(self):
        rid = ledger.append(self.root, dict(COMMIT_RULE, origin="inferred"))["id"]
        s, promoted = ledger.add_strike(self.root, rid, "violation")
        self.assertFalse(promoted)
        self.assertEqual(s["enforce"], "inject")

    def test_supersede_retire_stale_revive_deny(self):
        old = ledger.append(self.root, dict(MONEY_RULE, what="Use npm, not pnpm"))["id"]
        new = ledger.append(self.root, dict(MONEY_RULE, what="Use pnpm, not npm"))["id"]
        ledger.append(self.root, {"kind": "supersede", "old": old, "new": new, "reason": "migrated"})
        commit = ledger.append(self.root, COMMIT_RULE)["id"]
        ledger.append(self.root, {"kind": "retire", "ref": commit, "reason": "tag v2 exists"})
        ledger.append(self.root, {"kind": "stale", "ref": commit, "reason": "later stale must not win"})
        ledger.append(self.root, {"kind": "deny", "ref": new, "tool": "Bash"})
        st = ledger.state(self.root)
        self.assertEqual((st[old]["status"], st[old]["superseded_by"]), ("superseded", new))
        self.assertEqual(st[new]["status"], "live")
        self.assertEqual(st[new]["denies"], 1)
        self.assertEqual((st[commit]["status"], st[commit]["status_reason"]), ("retired", "tag v2 exists"))
        ledger.append(self.root, {"kind": "revive", "ref": commit, "reason": "user kept it"})
        self.assertEqual(ledger.state(self.root)[commit]["status"], "live")
        self.assertEqual([r["id"] for r in ledger.live(ledger.state(self.root))], [new, commit])

    def test_broken_lines_and_unknown_refs_are_ignored(self):
        rid = ledger.append(self.root, COMMIT_RULE)["id"]
        with open(str(paths.ledger_path(self.root)), "a") as fh:
            fh.write("{not json\n\n[1,2]\n")
        ledger.append(self.root, {"kind": "strike", "ref": "r-nope", "signal": "violation"})
        ledger.append(self.root, {"kind": "mystery", "ref": rid})
        st = ledger.state(self.root)
        self.assertEqual(list(st), [rid])
        self.assertEqual(st[rid]["strikes"], 0)

    def test_concurrent_appends_keep_every_line_whole(self):
        def worker(n):
            for i in range(40):
                ledger.append(self.root, {"kind": "skip", "candidate": "t{}-{}".format(n, i)})
        threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        lines = self.raw().splitlines()
        self.assertEqual(len(lines), 320)
        for line in lines:
            json.loads(line)


if __name__ == "__main__":
    unittest.main()
