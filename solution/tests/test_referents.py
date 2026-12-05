"""Step 3/6: what a rule points at, and noticing when it's gone."""

import json
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

from lib import referents  # noqa: E402
from tests.util import make_dir, rm  # noqa: E402


class ReferentTests(unittest.TestCase):
    def setUp(self):
        self.root = make_dir()
        (self.root / "db" / "migrations").mkdir(parents=True)
        (self.root / "scripts").mkdir()
        (self.root / "scripts" / "deploy.sh").write_text("#!/bin/sh\n")
        (self.root / "package.json").write_text(json.dumps({"scripts": {"test:unit": "x", "build": "y"}}))
        (self.root / "Makefile").write_text("release:\n\techo hi\nVAR := 1\n")
        (self.root / ".env").write_text("X=1\n")

    def tearDown(self):
        rm(self.root)

    def test_extract_existing_things_only(self):
        refs = referents.extract(self.root, [
            "Don't hand-edit `db/migrations/`; run `npm run test:unit` and ./scripts/deploy.sh,",
            "then make release. Ignore src/nowhere.ts, `.env`, `src/**/*.ts` and pnpm install.",
        ])
        self.assertEqual(sorted(refs), sorted(["db/migrations/", "package.json#scripts.test:unit",
                                               "scripts/deploy.sh", "Makefile#release"]))

    def test_check(self):
        self.assertIsNone(referents.check(self.root, "package.json#scripts.test:unit"))
        (self.root / "package.json").write_text(json.dumps({"scripts": {"test": "x"}}))
        self.assertEqual(referents.check(self.root, "package.json#scripts.test:unit"),
                         'package.json has no script "test:unit" (has: test)')
        (self.root / "scripts" / "deploy.sh").unlink()
        self.assertEqual(referents.check(self.root, "scripts/deploy.sh"), "scripts/deploy.sh no longer exists")
        self.assertEqual(referents.check(self.root, "Makefile#ship"), 'Makefile has no target "ship"')
        (self.root / "Makefile").unlink()
        self.assertEqual(referents.check(self.root, "Makefile#release"), "Makefile is gone")


if __name__ == "__main__":
    unittest.main()
