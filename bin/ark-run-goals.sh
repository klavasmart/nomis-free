#!/usr/bin/env bash
set -Eeuo pipefail
file="${1:-missions/pack_bootstrap.txt}"
repo="${2:-.}"
runner="${ARK_RUNNER:-bin/ark-ds-pro}"
[[ ! -f "$file" ]] && { echo "нет файла миссий: $file"; exit 1; }
echo ">>> Ark runner: $runner ; repo=$repo ; missions=$file"
while IFS= read -r line; do
  goal="$(echo "$line" | sed 's/#.*$//' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
  [[ -z "$goal" ]] && continue
  echo; echo "=== MISSION === $goal"
  "$runner" "$goal" "$repo" || true
done < "$file"
echo ">>> Все миссии из $file отправлены Арку."
