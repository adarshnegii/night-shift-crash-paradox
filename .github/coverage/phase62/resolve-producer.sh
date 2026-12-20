#!/usr/bin/env bash
set -euo pipefail
[[ "$GITHUB_REPOSITORY" == adarshnegii/night-shift-crash-paradox && "$GITHUB_REPOSITORY_ID" == 1501149136 && "$GITHUB_REF" == refs/heads/pilot/coverage-only-20261220 ]]
[[ "$PR_NUMBER" =~ ^(0|[1-9][0-9]{0,7})$ && "$TARGET" =~ ^[a-f0-9]{40}$ && "$BASE" =~ ^[a-f0-9]{40}$ && "$TREE" =~ ^[a-f0-9]{40}$ ]]
root=repos/adarshnegii/night-shift-crash-paradox
script=$(realpath "$(dirname "$0")/target.py")
main=$(timeout 20 gh api "$root/branches/main" --jq .commit.sha)
details=null
if [[ "$PR_NUMBER" != 0 ]]; then details=$(timeout 20 gh api "$root/pulls/$PR_NUMBER"); fi
out=$(python3 -I "$script" --main "$main" --head "$TARGET" --base "$BASE" --pr "$PR_NUMBER" <<<"$details")
branch=$(jq -er .branch <<<"$out")
repo=https://github.com/adarshnegii/night-shift-crash-paradox
[[ "$(timeout 20 git ls-remote --exit-code "$repo" "refs/heads/$branch" | cut -f1)" == "$TARGET" ]]
if [[ "$PR_NUMBER" != 0 ]]; then
  [[ "$(timeout 20 git ls-remote --exit-code "$repo" "refs/pull/$PR_NUMBER/head" | cut -f1)" == "$TARGET" ]]
fi
printf '%s\n' "$out"
