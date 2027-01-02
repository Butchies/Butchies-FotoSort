#!/bin/sh
# Zugang von außen wieder entfernen
. "$(cd "$(dirname "$0")" && pwd)/env.sh"
[ -f "$MAIN" ] && grep -q "^Include $INC" "$MAIN" || exit 0
grep -v "^Include $INC" "$MAIN" > "$MAIN.neu" && cat "$MAIN.neu" > "$MAIN"
rm -f "$MAIN.neu" "$INC"
"$HTTPD" -f "$MAIN" -k graceful || :
