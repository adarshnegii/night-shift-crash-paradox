#!/usr/bin/env bash
set -euo pipefail
out=${1:?absolute new output directory required}
expected=${2:?exact approved source revision required}
[[ $out == /* && ! -e $out && $expected =~ ^[0-9a-f]{40}$ ]]
case "$out/" in "$(pwd -P)/"*) exit 2;; esac
test "$(git rev-parse HEAD)" = "$expected"
test -z "$(git status --porcelain --untracked-files=all)"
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
python -m coverage run docs/judges/repair-record/verify.py
python -m coverage combine "$tmp"
python -m coverage xml -o "$out/coverage.xml"
includes=()
while IFS= read -r -d "" source; do
  case "$source" in *.test.mjs|*.test.js|*.test.cjs) continue;; esac
  includes+=("--test-coverage-include=$source")
done < <(git ls-files -z -- "*.mjs" "*.js" "*.cjs")
(( ${#includes[@]} > 0 ))
node --test --experimental-test-coverage "${includes[@]}" --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination="$out/lcov.info" sonar-gate.test.mjs "$runner/omega-restart.test.mjs"
test -z "$(git status --porcelain --untracked-files=all)"
python -I "$runner/inventory.py" "$out" "$expected" > "$out/inventory.json"
(cd "$out" && sha256sum coverage.xml lcov.info inventory.json > SHA256SUMS && sha256sum -c SHA256SUMS)
