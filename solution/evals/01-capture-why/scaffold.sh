#!/usr/bin/env bash
# Job 1: a fresh repo, nothing kept yet. The user states a rule and its reason in passing.
. "$(dirname "${BASH_SOURCE[0]}")/../_lib/repo.sh"
init_repo
node_project
cat > src/money.js <<'JS'
// Money helpers for the shop backend.

export function add(a, b) {
  return a + b;
}
JS
commit_all "shop backend"
