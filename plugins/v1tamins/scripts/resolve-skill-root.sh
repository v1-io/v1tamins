#!/usr/bin/env bash
# Use the resolver shipped with the selected package. Never search the target
# repository, another installation or a version cache for a missing resource.
set -euo pipefail

if [[ $# -ne 2 || ! $1 =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ||
      ! $2 =~ ^[a-zA-Z0-9_.-]+(/[a-zA-Z0-9_.-]+)*$ ||
      $2 =~ (^|/)\.{1,2}(/|$) ]]; then
  echo "Usage: $0 <skill-name> <marker-relpath>" >&2
  exit 2
fi

unavailable() {
  echo "Missing or unsafe skill resource in the selected package: $1" >&2
  exit 1
}

resolver="${BASH_SOURCE[0]}"
# Preserve the logical working directory so ./ cannot hide a linked scripts directory.
source_dir="$(dirname -- "$resolver")"
scripts="$(CDPATH= cd -L -- "$source_dir" && pwd -L)"
[[ "$scripts" -ef "$source_dir" ]] || unavailable "$resolver"
[[ ! -L "$resolver" && ! -L "$scripts" ]] || unavailable "$resolver"
package="$(CDPATH= cd -P -- "$scripts/.." && pwd -P)"
skill="$package/skills/$1"
[[ ! -L "$package/skills" && ! -L "$skill" &&
   ! -L "$skill/SKILL.md" && -f "$skill/SKILL.md" ]] || unavailable "$skill/SKILL.md"

# Reject links at every component, including an intermediate scripts directory.
remaining="$2"
marker="$skill"
while :; do
  marker="$marker/${remaining%%/*}"
  [[ ! -L "$marker" ]] || unavailable "$marker"
  [[ "$remaining" == */* ]] || break
  remaining="${remaining#*/}"
done
[[ -f "$marker" ]] || unavailable "$marker"
printf '%s\n' "$skill"
