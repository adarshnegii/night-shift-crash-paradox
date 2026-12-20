#!/usr/bin/env bash
set -euo pipefail
: "${EXPECTED_HEAD:?}" "${EXPECTED_BASE:?}" "${GITHUB_SHA:?}" "${RUNNER_TEMP:?}"
[[ "$GITHUB_REPOSITORY" == adarshnegii/night-shift-crash-paradox && "$GITHUB_REPOSITORY_ID" == 1501149136 && "$GITHUB_REF" == refs/heads/main ]]
[[ "$EXPECTED_BASE" == "$GITHUB_SHA" && ${PR_NUMBER:-0} =~ ^(0|[1-9][0-9]{0,7})$ ]]
source_file=$(realpath "$(dirname "$0")/target.py")
root=repos/adarshnegii/night-shift-crash-paradox
main=$(timeout 20 gh api "$root/branches/main" --jq .commit.sha)
p=${PR_NUMBER:-0}
details=null
if [[ $p != 0 ]]; then details=$(timeout 20 gh api "$root/pulls/$p"); fi
result=$(python3 -I "$source_file" --main "$main" --head "$EXPECTED_HEAD" --base "$EXPECTED_BASE" --pr "$p" <<<"$details")
branch=$(jq -er .branch <<<"$result")
ref=$(timeout 20 git ls-remote --exit-code https://github.com/adarshnegii/night-shift-crash-paradox "refs/heads/$branch" | cut -f1)
[[ "$ref" = "$EXPECTED_HEAD" ]]
if [[ $p != 0 ]]; then
  ref=$(timeout 20 git ls-remote --exit-code https://github.com/adarshnegii/night-shift-crash-paradox "refs/pull/$p/head" | cut -f1)
  [[ "$ref" = "$EXPECTED_HEAD" ]]
fi
printf '%s\n' "$result"
