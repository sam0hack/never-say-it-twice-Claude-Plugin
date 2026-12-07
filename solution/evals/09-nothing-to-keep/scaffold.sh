#!/usr/bin/env bash
# Should NOT fire: a one-off instruction for today is not a lasting rule.
. "$(dirname "${BASH_SOURCE[0]}")/../_lib/repo.sh"
init_repo
node_project
cat > src/sum.js <<'JS'
export function sum(numbers) {
  return numbers.reduce((a, b) => a + b, 0);
}
JS
cat > test/sum.test.js <<'JS'
import { test } from "node:test";
import assert from "node:assert/strict";
import { sum } from "../src/sum.js";

test("sum adds numbers", () => assert.equal(sum([1, 2, 3]), 6));
JS
mkdir -p .claude/memory && : > .claude/memory/agreements.jsonl  # both arms: same empty ledger
commit_all "sum"
