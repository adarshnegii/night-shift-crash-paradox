#!/usr/bin/env bash
# Source is data only. Never run programs, hooks or package installers from it.
set -euo pipefail
: "${SOURCE_DIR:?}" "${EXPECTED_HEAD:?}" "${EXPECTED_BASE:?}"
[[ "$(git -C "$SOURCE_DIR" rev-parse HEAD)" = "$EXPECTED_HEAD" ]]
[[ "$(git -C "$SOURCE_DIR" rev-parse --is-shallow-repository)" = false ]]
git -C "$SOURCE_DIR" merge-base --is-ancestor "$EXPECTED_BASE" "$EXPECTED_HEAD"
[[ -z "$(git -C "$SOURCE_DIR" status --porcelain --untracked-files=all)" ]]
[[ ! -e "$SOURCE_DIR/sonar-project.properties" ]]
[[ ! -e "$SOURCE_DIR/.scannerwork" ]]
git -C "$SOURCE_DIR" ls-files --stage -z | python3 -I -c 'import sys
for x in sys.stdin.buffer.read().split(b"\0"):
    if x and x.split(b" ",1)[0] not in {b"100644",b"100755"}: sys.exit("HOLD: unsupported symlink or submodule in scanned tree")'
