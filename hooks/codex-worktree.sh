#!/bin/sh

checkout=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
[ "$checkout" = "$1" ] || exit 0

root=$(CDPATH='' cd "$(dirname "$0")/.." && pwd) || exit 2
uv run --locked --project "$root" --quiet omge hook "$2" --codex
rc=$?
if [ "$2" = stop ] && [ "$rc" != 0 ] && [ "$rc" != 2 ]; then
    printf 'omge hook failed (exit %s) — blocking stop\n' "$rc" >&2
    exit 2
fi
exit "$rc"
