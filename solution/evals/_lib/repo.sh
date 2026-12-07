# Shared by the case scaffolds (sourced, not a case). Builds a small git repo in the
# run's working directory, owned by a made-up user, and seeds "earlier sessions".
#
# Earlier sessions are seeded as ledger lines only (.claude/memory/agreements.jsonl),
# never as rendered .claude/rules/ files: the no-plugin baseline gets the same files,
# and a ledger nobody reads is what "nothing kept it" looks like. With the plugin,
# SessionStart renders the ledger and repeats what it rendered.
set -euo pipefail

init_repo() {
  git init -q -b main
  git config user.name "Sam Example"
  git config user.email "sam@example.invalid"
  git config commit.gpgsign false
  git config tag.gpgsign false
  printf 'node_modules/\n.env\n' > .gitignore
}

# commit_all <message> [date]: an old date makes lines older than rules kept "now".
commit_all() {
  git add -A
  if [ $# -ge 2 ]; then
    GIT_AUTHOR_DATE="$2" GIT_COMMITTER_DATE="$2" git commit -qm "$1"
  else
    git commit -qm "$1"
  fi
}

# seed '<json line>' ...: append records to the ledger, as an earlier session would have.
seed() {
  mkdir -p .claude/memory
  printf '%s\n' "$@" >> .claude/memory/agreements.jsonl
}

node_project() {
  mkdir -p src test
  cat > package.json <<'JSON'
{
  "name": "shop",
  "version": "1.0.0",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test"
  }
}
JSON
}
