#!/usr/bin/env bash
# Job 5: CLAUDE.md has an older line the user is about to overrule.
. "$(dirname "${BASH_SOURCE[0]}")/../_lib/repo.sh"
init_repo
node_project
printf '# Shop\n\n- Use yarn for installs.\n- Keep functions small.\n' > CLAUDE.md
printf '// Small helpers.\n' > src/util.js
commit_all "shop" "2026-10-01T10:00:00Z"
