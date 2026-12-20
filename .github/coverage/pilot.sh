#!/usr/bin/env bash
set -euo pipefail
umask 077
out=${1:?new output directory required}
[[ "$out" = /* && ! -e "$out" ]]
kit=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(git rev-parse --show-toplevel)
test "$(git rev-parse --is-shallow-repository)" = false
tmp=$(mktemp -d)
# All source revisions and the combined tree are fixed, not event-supplied.
main=2fff0157df4c51bc3ede98e5206e0838017b9ea3
p7=38779db500b03f9f1b0ff6b8b32ba73db147e503
p8=23fe8cb64421ee48ee8c318f598aafa00b3f446d
if ! git cat-file -e "$p7^{commit}" || ! git cat-file -e "$p8^{commit}"; then
  git -c credential.helper= -c http.extraHeader= fetch --no-tags --no-write-fetch-head https://github.com/adarshnegii/night-shift-crash-paradox.git "$p7" "$p8"
fi
expected=a121fc0b4dbef673294ae6ac81510dc21609f5b6
test "$(git merge-tree --write-tree "$p7" "$p8")" = "$expected"
# Deterministic measurement-only commit; never pushed and never a Sonar revision.
combined=$(printf '%s\n' 'Local synthetic rehearsal of reviewed PR #7 + PR #8 trees' |
  GIT_AUTHOR_NAME='Coverage Pilot' GIT_AUTHOR_EMAIL='coverage-pilot@invalid.example' GIT_AUTHOR_DATE='1797758528 +0000' \
  GIT_COMMITTER_NAME='Coverage Pilot' GIT_COMMITTER_EMAIL='coverage-pilot@invalid.example' GIT_COMMITTER_DATE='1797758528 +0000' \
  git commit-tree "$expected" -p "$p7" -p "$p8")
mkdir "$out"
{ python --version; python -m coverage --version; node --version; git --version; } > "$out/runtime.txt"
run_one() {
  local label=$1 commit=$2 tree=$3 py=$4
  local work="$tmp/$label"
  git -c core.hooksPath=/dev/null worktree add --detach --quiet "$work" "$commit"
  (
    cd "$work"
    [[ $(git rev-parse HEAD) = "$commit" && $(git rev-parse 'HEAD^{tree}') = "$tree" ]]
    [[ -z $(git status --porcelain=v1 --untracked-files=all) ]]
    if [[ "$label" == combined ]]; then
      (cd docs/judges/repair-record; python -IB verify.py)
      printf '%s\n' 'Combined PR #8 packaged-evidence verifier: PASS (data-only)' > "$out/combined-evidence.txt"
    fi
    bash "$kit/measure.sh" "$out/$label"
    [[ -z $(git status --porcelain=v1 --untracked-files=all) ]]
    python -I "$kit/verify.py" "$out/$label" "$label" "$py"
  )
  git -C "$root" -c core.hooksPath=/dev/null worktree remove "$work"
}
run_one main "$main" a1e66d49f65755133b28ca0e24475437ce0084fe 5
run_one pr7 "$p7" 0f9c4e53c35caf5acb943d8906e50e3bc2491f38 19
run_one combined "$combined" "$expected" 19
printf '%s\n' "$main $p7 $p8 $combined $expected" > "$out/layouts.txt"
(cd "$out"; LC_ALL=C sha256sum layouts.txt runtime.txt combined-evidence.txt {main,pr7,combined}/{coverage.xml,lcov.info,counts.txt,identity.json} > SHA256SUMS; sha256sum -c SHA256SUMS)
rmdir "$tmp"
