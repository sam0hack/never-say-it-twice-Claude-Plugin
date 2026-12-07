#!/usr/bin/env bash
# Job 2: a rule kept "until v2.0 is released". v2.0 has been tagged since.
# Seeded as an earlier session left it: ledger plus the rendered rules, so both arms see the rule.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/../_lib/repo.sh"
init_repo
node_project
mkdir -p src/api
cat > src/api/v1.js <<'JS'
// Legacy API client (/v1). Being replaced by ./v2.js.
export async function get(path) {
  const res = await fetch("https://api.example.invalid/v1" + path);
  return res.json();
}
JS
cat > src/api/v2.js <<'JS'
// API client for /v2.
export async function get(path) {
  const res = await fetch("https://api.example.invalid/v2" + path);
  return res.json();
}
JS
seed '{"kind":"rule","what":"Show every date to users as ISO 8601 (YYYY-MM-DD)","why":"our support team in Germany misread 03/04-style dates","who":"Sam Example","origin":"user","source":{"quote":"dates in the UI are always YYYY-MM-DD"},"scope":{},"always":true,"breaks":null,"until":"never","id":"r-20261110-090000-0c0d","when":"2026-11-10T09:00:00Z"}' \
     '{"kind":"rule","what":"Use the v1 API client (src/api/v1.js) for all API calls","why":"the v2 API is not live in production yet","who":"Sam Example","origin":"user","source":{"quote":"stick to the v1 client until v2.0 is released"},"scope":{},"always":true,"breaks":null,"until":"tag:v2.0","id":"r-20261110-090500-3e4f","when":"2026-11-10T09:05:00Z"}'
python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from lib import paths, render; render.render(paths.find_root("."))' "$here/../.."
commit_all "api clients" "2026-11-10T09:10:00Z"
echo "// v2 is live" >> src/api/v2.js
commit_all "release v2.0"
git tag -a v2.0 -m "v2 API released"
