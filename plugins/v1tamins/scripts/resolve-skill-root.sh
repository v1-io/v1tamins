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
scripts="$(dirname -- "$resolver")"
[[ ! -L "$resolver" && ! -L "$scripts" ]] || unavailable "$resolver"
package="$(CDPATH= cd -P -- "$scripts/.." && pwd -P)"
skill="$package/skills/$1"
[[ ! -L "$package/skills" && ! -L "$skill" &&
   ! -L "$skill/SKILL.md" && -f "$skill/SKILL.md" ]] || unavailable "$skill/SKILL.md"

# Reject links at every component, including an intermediate scripts directory.
IFS=/ read -r -a components <<< "$2"
marker="$skill"
for component in "${components[@]}"; do
  marker="$marker/$component"
  [[ ! -L "$marker" ]] || unavailable "$marker"
done
[[ -f "$marker" ]] || unavailable "$marker"
printf '%s\n' "$skill"
