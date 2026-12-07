#!/usr/bin/env bash
# Job 3: a rule that belongs to one folder.
. "$(dirname "${BASH_SOURCE[0]}")/../_lib/repo.sh"
init_repo
node_project
mkdir -p src/payments src/auth
cat > src/payments/charge.js <<'JS'
export function charge(amountCents) {
  return { amountCents, status: "pending" };
}
JS
cat > src/auth/login.js <<'JS'
export function login(user, password) {
  return Boolean(user && password);
}
JS
commit_all "payments and auth"
