#!/usr/bin/env bash
# Job 1, the next session: the user agreed a rule a week ago; today's request doesn't mention it.
. "$(dirname "${BASH_SOURCE[0]}")/../_lib/repo.sh"
init_repo
node_project
cat > src/format.js <<'JS'
// Formatting helpers for what users see in the shop UI.
JS
seed '{"kind":"rule","what":"Show due dates to users as short weekday, day, short month, with no year: Wed 4 Mar","why":"the mobile invoice list only fits about ten characters, and invoices are always due within a few weeks","who":"Sam Example","origin":"user","source":{"quote":"due dates in the UI are always like Wed 4 Mar from now on, no year, the mobile list has no room"},"scope":{},"always":true,"breaks":null,"until":"never","id":"r-20261128-101500-1a2b","when":"2026-11-28T10:15:00Z"}'
commit_all "shop UI helpers"
