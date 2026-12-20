#!/usr/bin/env bash
set -euo pipefail
: "${EXPECTED_HEAD:?}" "${PILOT_RUN:?}" "${PILOT_ARTIFACT:?}" "${APPROVED_PILOT_SHA:?}" "${RUNNER_TEMP:?}" "${GITHUB_REPOSITORY_ID:?}"
[[ "$GITHUB_REPOSITORY" == adarshnegii/night-shift-crash-paradox && "$GITHUB_REF" == refs/heads/main ]]
[[ "$PILOT_RUN" =~ ^[1-9][0-9]{0,17}$ && "$PILOT_ARTIFACT" =~ ^[1-9][0-9]{0,17}$ ]]
[[ "$EXPECTED_HEAD" =~ ^[a-f0-9]{40}$ && "$APPROVED_PILOT_SHA" =~ ^[a-f0-9]{40}$ && "$GITHUB_REPOSITORY_ID" =~ ^[1-9][0-9]{0,17}$ ]]
control=$(realpath "$(dirname "$0")")
bash "$control/check-tree.sh"
bash "$control/refresh-target.sh" | diff - "$RUNNER_TEMP/sonar-target.json"
root="repos/adarshnegii/night-shift-crash-paradox"
run=$(timeout 20 gh api "$root/actions/runs/$PILOT_RUN")
attempt=$(jq -er --arg sha "$APPROVED_PILOT_SHA" --arg id "$PILOT_RUN" --arg rid "$GITHUB_REPOSITORY_ID" '
  select((.id|tostring)==$id and (.head_repository.id|tostring)==$rid and
    (.repository.id|tostring)==$rid and .head_sha==$sha and .event=="push" and
    .head_branch=="pilot/coverage-only-20261220" and .path==".github/workflows/coverage-pilot.yml" and
    .status=="completed" and .conclusion=="success") | .run_attempt|tostring' <<<"$run")
[[ "$attempt" =~ ^[1-9][0-9]{0,8}$ ]]
artifact=$(timeout 20 gh api "$root/actions/runs/$PILOT_RUN/artifacts")
digest=$(jq -er --arg a "$PILOT_ARTIFACT" --arg key "expanded-coverage-$PILOT_RUN-$attempt" '
 [.artifacts[] | select((.id|tostring)==$a and .name==$key and .expired==false and .size_in_bytes<=2000000)] |
 select(length==1) | .[0].digest | select(test("^sha256:[a-f0-9]{64}$")) | sub("^sha256:";"")' <<<"$artifact")
work=$(mktemp -d "$RUNNER_TEMP/cp-scan.XXXXXXXX")
timeout 30 gh api "$root/actions/artifacts/$PILOT_ARTIFACT/zip" > "$work/reports.zip"
python3 -I "$control/validate_coverage.py" --target "$RUNNER_TEMP/sonar-target.json" --repo "$SOURCE_DIR" --archive "$work/reports.zip" \
  --digest "$digest" --source "$EXPECTED_HEAD" --controller "$APPROVED_PILOT_SHA" --run "$PILOT_RUN" --attempt "$attempt" --output "$RUNNER_TEMP/admitted-coverage"
bash "$control/refresh-target.sh" | diff - "$RUNNER_TEMP/sonar-target.json"
