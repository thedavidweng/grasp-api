#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(CDPATH='' cd -- "$(dirname "$0")" && pwd)"
allow_starter=()
if [[ ${1:-} == --allow-starter ]]; then
  allow_starter=(--allow-starter)
  shift
fi
if [[ $# -gt 1 ]]; then
  echo "usage: $0 [--allow-starter] [root]" >&2
  exit 2
fi
ROOT="${1:-.}"
ERRORS=0
if ! bash "$SCRIPT_DIR/check-agent-entrypoint.sh" ${allow_starter[@]+"${allow_starter[@]}"} "$ROOT"; then
  ERRORS=$((ERRORS + 1))
fi

TOTAL_LINES=0
COMMENT_LINES=0

for dir in cmd internal src Sources; do
  if [ -d "$ROOT/$dir" ]; then
    while IFS= read -r -d '' file; do
      non_blank=$(grep -cv '^[[:space:]]*$' "$file" || true)
      comments=$(grep -E '^[[:space:]]*(//|/\*|\*)' "$file" | grep -cvE '^[[:space:]]*//(go:|nolint)' || true)
      TOTAL_LINES=$((TOTAL_LINES + non_blank))
      COMMENT_LINES=$((COMMENT_LINES + comments))
    done < <(find "$ROOT/$dir" -type f \
      \( -name '*.go' -o -name '*.ts' -o -name '*.tsx' -o -name '*.js' -o -name '*.jsx' -o -name '*.swift' \) \
      ! -name '*_test.go' ! -name '*.test.*' ! -name '*.spec.*' -print0)
  fi
done

if [ "$TOTAL_LINES" -gt 0 ]; then
  MAX_COMMENTS=$((TOTAL_LINES * 5 / 100))
  if [ "$COMMENT_LINES" -gt "$MAX_COMMENTS" ]; then
    echo "FAIL: comment budget exceeded ($COMMENT_LINES > 5% of $TOTAL_LINES non-blank lines)" >&2
    ERRORS=$((ERRORS + 1))
  fi
fi

USER_PATH_RE="(/Users|/home)/[a-zA-Z0-9._-]+/"
LEAK_HITS=""
if git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  LEAK_HITS=$(git -C "$ROOT" grep -nE "$USER_PATH_RE" -- . ':!scripts/check-conventions.sh' 2>/dev/null || true)
else
  LEAK_HITS=$(grep -rnE --exclude-dir=.git --exclude=check-conventions.sh "$USER_PATH_RE" "$ROOT" 2>/dev/null || true)
fi

if [ -n "$LEAK_HITS" ]; then
  echo "FAIL: machine-specific user path detected:" >&2
  echo "$LEAK_HITS" >&2
  ERRORS=$((ERRORS + 1))
fi

if [ "$ERRORS" -gt 0 ]; then
  exit 1
fi

echo "conventions ok ($ROOT)"
