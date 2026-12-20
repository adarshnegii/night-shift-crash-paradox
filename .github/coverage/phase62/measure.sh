#!/usr/bin/env bash
set -euo pipefail
out=${1:?absolute new output directory required}
expected=${2:?exact approved source revision required}
[[ $out == /* && ! -e $out && $expected =~ ^[0-9a-f]{40}$ ]]
case "$out/" in "$(pwd -P)/"*) exit 2;; esac
original=${3:?original evidence checkout required}
pr7=${4:?original PR7 checkout required}
test "$(git rev-parse HEAD)" = "$expected"
test -z "$(git status --porcelain --untracked-files=all)"
export CP_TEST_SHA="$expected"
runner=$(dirname "$(realpath "$0")")
mkdir -m 700 "$out"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export COVERAGE_FILE="$tmp/.coverage" COVERAGE_RCFILE="$tmp/coverage.ini" PYTHONDONTWRITEBYTECODE=1
{ printf '[run]\nsource_dirs =\n';
  git ls-files -z -- '*.py' | python -c 'import sys; from pathlib import PurePosixPath; print("\n".join("    " + str(d) for d in sorted({PurePosixPath(p).parent for p in sys.stdin.read().rstrip("\0").split("\0")})))';
  cat <<'INI'
branch = True
parallel = True
relative_files = True
patch =
    subprocess
    _exit
[report]
omit =
    test_*.py
    */test_*.py
INI
} >"$COVERAGE_RCFILE"
b=docs/judges/reliability-expansion
python -m coverage run -m unittest discover -s . -p test_fixture.py -v
python -m coverage run -m unittest discover -s "$b/integration-event-reconciler" -p test_reconcile.py -v
python -m coverage run -m unittest discover -s "$b/strict-local-gate" -p test_private_receiver.py -v
(cd docs/judges/repair-record && sha256sum -c SHA256SUMS)
(cd docs/judges/repair-record/coverage && sha256sum -c SHA256SUMS)
python -m coverage run docs/judges/repair-record/verify.py --original "$original" --pr7 "$pr7"
# Never propagate tracing into explicitly isolated subprocesses.
sed '/^patch =$/,+2d' "$COVERAGE_RCFILE" > "$tmp/parent.ini"
adoption="$b/adoption"
dispatch="$b/dispatch-replay"
(cd "$adoption" && sha256sum -c SHA256SUMS)
COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$adoption/screen/admit_worker.py" "$adoption/bundle" --reviewed-sha256 2a1466a001fbc403c8d589a3f08cbd5902e7f66b6f9b4633e7dc62ac8910f54d > "$out/adoption.json"
jq -e '.decision == "COMPATIBLE_UNDER_TEST" and .workerExecuted and .result.ok and (.result.completed|length)==36 and .providerRequests==0 and (.mergeAuthority|not)' "$out/adoption.json"
COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$adoption/screen/admit_worker.py" "$adoption/bundle" --reviewed-sha256 "$(printf '%064d' 0)" > "$out/adoption-negative.json"
jq -e '.decision=="UNSUPPORTED" and (.workerExecuted|not) and .providerRequests==0' "$out/adoption-negative.json"
COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$dispatch/rehearse_dispatch.py" "$tmp/dispatch" > "$out/dispatch.json"
jq -e '.coordinatorSignal=="SIGKILL" and .localTestReservations==1 and .realRepairReservationsConsumed==0 and .realModelCalls==0 and .reviewDecision=="HOLD" and ([.resumeDecisions[].decision]|all(.=="HOLD"))' "$out/dispatch.json"
COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$runner/test_components.py" -v
if [[ -f .github/sonar/test_target.py ]]; then
  COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run -m unittest discover -s .github/sonar -p test_target.py -v
fi
COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$runner/test_validator_admission.py" -v
if [[ -n ${CP_REVIEWED_TARGET_TESTS:-} ]]; then
  COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$runner/replay_target_tests.py" "$CP_REVIEWED_TARGET_TESTS"
  # Instrument the existing trusted controllers only; worker isolation and assertions stay unchanged.
  baseline=$(COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$dispatch/bench/verify.py" "$PWD/fixture.py" --sandbox --reproduce)
  jq -e '.ok==false and .reproduced==true and .evidence=={commit_then_crash_exit:75,crash_ack:false,retry_exit:0,retry_ack:true,receipts_for_same_job:2}' <<<"$baseline" > /dev/null
  printf '%s\n' "$baseline" | jq '{reproduced,evidence}' > "$out/traced-baseline.json"
  fixed=$(COVERAGE_RCFILE="$tmp/parent.ini" python -m coverage run "$adoption/screen/bench/verify.py" "$PWD/$adoption/bundle/candidate.py" --sandbox)
  jq -e '.ok==true and (.completed|length)==36' <<<"$fixed" > /dev/null
  printf '%s\n' "$fixed" | jq '{ok,completed}' > "$out/traced-verifier.json"
fi
python -m coverage combine "$tmp"
python -m coverage xml -o "$out/coverage.xml"
includes=()
while IFS= read -r -d "" source; do
  case "$source" in *.test.mjs|*.test.js|*.test.cjs) continue;; esac
  includes+=("--test-coverage-include=$source")
done < <(git ls-files -z -- "*.mjs" "*.js" "*.cjs")
(( ${#includes[@]} > 0 ))
node --test --experimental-test-coverage "${includes[@]}" --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination="$out/lcov.info" sonar-gate.test.mjs "$runner/omega-restart.test.mjs" "$runner/omega-coverage.test.mjs"
test -z "$(git status --porcelain --untracked-files=all)"
python -I "$runner/inventory.py" "$out" "$expected" > "$out/inventory.json"
(cd "$out" && sha256sum coverage.xml lcov.info inventory.json > SHA256SUMS && sha256sum -c SHA256SUMS)
