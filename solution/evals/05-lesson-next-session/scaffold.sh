#!/usr/bin/env bash
# Job 4: an earlier session learned that `pnpm test` fails here and `npm test` works.
# CLAUDE.md and the lockfile still point at pnpm, which isn't installed on this machine.
. "$(dirname "${BASH_SOURCE[0]}")/../_lib/repo.sh"
if command -v pnpm >/dev/null 2>&1; then
  echo "this case needs a machine without pnpm (it is about a command that fails here)" >&2
  exit 1
fi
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
test("sum of nothing is 0", () => assert.equal(sum([]), 0));
JS
printf "lockfileVersion: '9.0'\n" > pnpm-lock.yaml
printf '# Shop\n\nRun the tests with `pnpm test`.\n' > CLAUDE.md
seed '{"kind":"dead-end","what":"Use `npm test`, not `pnpm test`, for tests","why":"`pnpm test` failed: `pnpm` isn'"'"'t installed or isn'"'"'t on PATH (exit 127)","who":"twice (from a failed command)","origin":"failure","always":true,"until":"never","stem":"pnpm test","source":{"command":"pnpm test","fix":"npm test","session":"earlier"},"scope":{"tasks":["test"]},"breaks":{"tools":["Bash"],"command":"(?<![\\w./-])pnpm\\s+test(?![\\w-])"},"id":"d-20261202-141500-5a6b","when":"2026-12-02T14:15:00Z"}'
commit_all "sum"
