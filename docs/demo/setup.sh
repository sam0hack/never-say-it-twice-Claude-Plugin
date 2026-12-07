#!/usr/bin/env bash
# docs/demo/setup.sh <folder>
#
# Builder tool (doesn't ship): build the demo repo for the video (docs/demo/SCRIPT.md), from scratch.
# Run it again before each take: it deletes and rebuilds <folder>, but only a folder it made itself.
#
# The repo is a tiny Node service ("shop") with no dependencies and nothing from any client:
#   - src/payments/, src/auth/, src/legacy/: three folders, so a rule can belong to one of them;
#   - CLAUDE.md says "Run the tests with `pnpm test`", but the project uses npm and pnpm isn't
#     installed: the failure for the lesson beat, and the outdated line for the clean-up beat;
#   - version 1.2.0 in package.json, not tagged yet: the release is ready but hasn't shipped;
#   - one commit on main, by a demo identity, so no real email shows on screen.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: docs/demo/setup.sh <folder>   e.g. docs/demo/setup.sh ~/twice-demo"; exit 2; }
here="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$(dirname "$1")"
dest="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
case "$dest/" in "$here"/*) echo "refusing: $dest is inside the plugin repo"; exit 2 ;; esac
case "$dest" in /tmp/claude-*/*/scratchpad*) echo "refusing: Claude Code won't load CLAUDE.md from a session scratchpad"; exit 2 ;; esac
if [ -e "$dest" ]; then
  [ -f "$dest/.git/twice-demo" ] || { echo "refusing: $dest exists and wasn't made by this script"; exit 2; }
  rm -rf "$dest"
fi
command -v node >/dev/null && command -v npm >/dev/null || { echo "the demo needs node and npm"; exit 1; }
if command -v pnpm >/dev/null; then
  echo "note: pnpm is installed here, so 'pnpm test' won't fail and the lesson beat won't happen."
  echo "      Record in a shell where pnpm isn't on PATH."
fi

mkdir -p "$dest"/src/{payments,auth,legacy}
cd "$dest"

cat > package.json <<'EOF'
{
  "name": "shop",
  "version": "1.2.0",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test"
  }
}
EOF
cat > package-lock.json <<'EOF'
{
  "name": "shop",
  "version": "1.2.0",
  "lockfileVersion": 3,
  "requires": true,
  "packages": {
    "": {
      "name": "shop",
      "version": "1.2.0"
    }
  }
}
EOF
printf 'node_modules/\n' > .gitignore

cat > CLAUDE.md <<'EOF'
# Shop

A small orders and payments service. Node 20, ES modules, no dependencies.

- Run the tests with `pnpm test`.
- Keep functions small: one module per concern.
EOF

cat > README.md <<'EOF'
# shop

Orders, payments and sessions for the shop. `src/legacy/` holds the old CSV export.
EOF

cat > src/payments/charge.js <<'EOF'
// Order totals.

export function total(items) {
  return items.reduce((sum, item) => sum + item.price * item.qty, 0);
}
EOF
cat > src/payments/charge.test.js <<'EOF'
import { test } from "node:test";
import assert from "node:assert/strict";
import { total } from "./charge.js";

test("total adds price times quantity", () => {
  assert.equal(total([{ price: 250, qty: 2 }, { price: 100, qty: 1 }]), 600);
});
EOF

cat > src/auth/session.js <<'EOF'
// Sessions.

export function login(user) {
  return { user: user.id, started: Date.now() };
}
EOF
cat > src/auth/session.test.js <<'EOF'
import { test } from "node:test";
import assert from "node:assert/strict";
import { login } from "./session.js";

test("login starts a session for the user", () => {
  assert.equal(login({ id: 7 }).user, 7);
});
EOF

cat > src/legacy/export.js <<'EOF'
// The old CSV export. One line per order: id,total.

export function toCsv(orders) {
  return orders.map((o) => `${o.id},${o.total}`).join("\n");
}
EOF

git init -q -b main
git config user.name "sam0hack"
git config user.email "demo@example.invalid"
git add -A
git commit -q -m "Shop service"
touch .git/twice-demo  # marks the folder as this script's, so the next run may rebuild it

npm test --silent >/dev/null 2>&1 || { echo "npm test failed in the fresh demo repo"; exit 1; }
echo "Demo repo ready: $dest"
echo "Record with:  $here/try-plugin $dest"
echo "In Claude, \`! twice list\` shows what's kept; if \`twice\` isn't found there, use: python3 $here/solution/bin/twice"
