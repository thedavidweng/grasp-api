#!/usr/bin/env bash
set -euo pipefail

allow_starter=0
if [[ ${1:-} == --allow-starter ]]; then
  allow_starter=1
  shift
fi
if [[ $# != 1 ]]; then
  echo "usage: $0 [--allow-starter] <root>" >&2
  exit 2
fi
root=$1
if [[ ! -d "$root" ]]; then
  printf 'FAIL: not a directory: %s\n' "$root" >&2
  exit 2
fi

failed=0
if [[ ! -f "$root/AGENTS.md" || -L "$root/AGENTS.md" ]]; then
  printf 'FAIL: expected a regular root AGENTS.md\n' >&2
  failed=1
fi

paths=$(mktemp)
trap 'rm -f "$paths"' EXIT
if prefix=$(git -C "$root" rev-parse --show-prefix 2>/dev/null) && [[ -z "$prefix" ]]; then
  # The index is what hooks and CI review. Ignore local generated files.
  git -C "$root" ls-files --cached -z > "$paths"
  if [[ -s "$paths" ]] || git -C "$root" rev-parse --verify -q HEAD >/dev/null; then
    entry=$(git -C "$root" ls-files --stage -- AGENTS.md)
    regular_index_entry=$'^100(644|755) [0-9a-f]+ 0\tAGENTS[.]md$'
    if [[ ! "$entry" =~ $regular_index_entry ]]; then
      printf '%s\n' 'FAIL: expected a regular root AGENTS.md' >&2
      failed=1
    fi
  fi
else
  (CDPATH='' cd -- "$root" && find . \
    \( -type d \( -name .git -o -name node_modules -o -name vendor -o -name dist -o -name build -o -name .venv -o -name .scratch \) -prune \) -o \
    \( -type f -o -type l \) -print0) > "$paths"
fi

while IFS= read -r -d '' path; do
  path=${path#./}
  case "$path" in
    AGENTS.md) continue ;;
    templates/common/AGENTS.md)
      [[ "$allow_starter" == 1 ]] && continue ;;
  esac
  case "$path" in
    .cursor/rules|.cursor/rules/*|*/.cursor/rules|*/.cursor/rules/*|.clinerules/*|*/.clinerules/*)
      printf 'FAIL: competing agent rules: %s\n' "$path" >&2
      failed=1
      continue ;;
  esac
  case "${path##*/}" in
    AGENTS.md|AGENTS.override.md|CLAUDE.md|GEMINI.md|.cursorrules|.windsurfrules|.clinerules)
      printf 'FAIL: competing agent instructions: %s\n' "$path" >&2
      failed=1 ;;
  esac
done < "$paths"
exit "$failed"
