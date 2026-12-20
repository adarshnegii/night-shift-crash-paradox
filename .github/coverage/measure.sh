#!/usr/bin/env bash
# Run from the checked-out source root, with coverage.py 7.18.0 installed.
set -euo pipefail
out=${1:?supply new absolute output directory}
[[ $out == /* && ! -e $out ]]
mkdir -m 700 "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export COVERAGE_FILE="$tmp/.coverage" COVERAGE_RCFILE="$tmp/coverage.ini" PYTHONDONTWRITEBYTECODE=1
cat > "$COVERAGE_RCFILE" <<'INI'
[run]
source = .
branch = True
parallel = True
relative_files = True
patch = subprocess
    _exit
[report]
include =
    fixture.py
    candidate.py
    database.py
INI
base=docs/judges/reliability-expansion
suites=(. test_fixture.py)
if [[ -d $base ]]; then
  test -x "$base/strict-local-gate/pre-receive" || { echo "Missing executable Git hook" >&2; exit 1; }
  journal="$base/integration-event-reconciler"
  policy="$base/strict-local-gate"
  printf '    %s\n' "$journal/reconcile.py" "$policy/enforce.py" "$policy/sponsor_gate.py" >> "$COVERAGE_RCFILE"
  suites+=("$journal" test_reconcile.py "$policy" test_private_receiver.py)
fi
python_count=0
set -- "${suites[@]}"
while (( $# )); do
  test -f "$1/$2"
  python -m coverage run -m unittest discover -s "$1" -p "$2" -v 2>&1 | tee "$tmp/result"
  count=$(awk '/^Ran [0-9]+ tests? in /{print $2}' "$tmp/result")
  [[ $count =~ ^[1-9][0-9]*$ ]]
  python_count=$((python_count+count))
  shift 2
done
python -m coverage combine "$tmp"
python -m coverage xml -o "$out/coverage.xml"
node --test --experimental-test-coverage --test-coverage-include=sonar-gate.mjs --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination="$out/lcov.info" sonar-gate.test.mjs | tee "$tmp/node"
node_count=$(awk '$2=="tests" && $3~/^[0-9]+$/ {print $3}' "$tmp/node")
[[ $node_count =~ ^[1-9][0-9]*$ ]]
printf 'python=%s\nnode=%s\n' "$python_count" "$node_count" > "$out/counts.txt"
