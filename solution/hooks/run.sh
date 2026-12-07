#!/bin/sh
# Starts one of twice's hooks: sh run.sh <hook>, where <hook> is a .py file in this folder.
#
# twice needs python3, 3.8 or newer, standard library only. Without a usable one the plugin
# steps aside: SessionStart says so once, to you and to Claude, and every other hook exits 0
# with no output, so the session never shows a hook error. Plain sh, nothing else assumed.
dir=$(dirname "$0")
hook=$1

usable() { python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; }

if ! command -v python3 >/dev/null 2>&1 || { [ "$hook" = session_start ] && ! usable; }; then
  cat >/dev/null 2>&1
  if [ "$hook" = session_start ]; then
    printf '%s\n' '{"systemMessage": "twice is off for this session: it needs Python 3.8 or newer as `python3`, and none was found. Install Python 3 (on macOS, `xcode-select --install` adds it along with git), then start a new session.", "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "The twice plugin is off for this session because python3 (3.8 or newer) is not available. Do not run `twice` commands: nothing is being remembered."}}'
  fi
  exit 0
fi
python3 -I "$dir/$hook.py" 2>/dev/null
exit 0
