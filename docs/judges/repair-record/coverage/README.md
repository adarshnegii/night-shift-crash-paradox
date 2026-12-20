# Local coverage for draft 38779db

The later test run covered **471/549 executable lines (85.8%)** and **76/102 branches** across six Python files. The Node gate module recorded **148/176 lines (84.1%)** and **37/53 branches**. See [measurement scope](summary.json), [Python XML](python-cobertura.xml) and [Node LCOV](node-lcov.info).

The PR banner shows 0.0%. The recorded [automatic analysis](https://docs.sonarsource.com/sonarqube-cloud/analyzing-source-code/test-coverage/overview) had no imported coverage measure. These local figures describe selected files at the pinned commit. They do not represent whole-project or new-code coverage. The earlier report one directory up covered fewer Python files. The two percentages cannot measure a trend.

## Reproduce from this directory

Use Bash on Linux with Python 3.12+, Git, Node 24 and a disposable environment. Review the pinned tests before execution. Downloading the public repository and test dependency requires internet access. No model or Sonar login is needed. The tests include Python subprocesses, but coverage of installed hooks and forcibly killed processes is outside this claim.

```bash
set -eu
export COVERAGE_RCFILE="$PWD/coverage-settings.ini"
tmp=$(mktemp -d)
git clone --no-checkout https://github.com/adarshnegii/night-shift-crash-paradox.git "$tmp/src"
cd "$tmp/src"
git fetch origin refs/pull/7/head
git checkout --detach 38779db500b03f9f1b0ff6b8b32ba73db147e503
python3 -m venv "$tmp/env"
source "$tmp/env/bin/activate"
python -m pip install 'coverage==7.18.0'
export COVERAGE_FILE="$tmp/.coverage"
base=docs/judges/reliability-expansion
python -m coverage run -m unittest discover -s . -p test_fixture.py
python -m coverage run -m unittest discover -s "$base/integration-event-reconciler" -p test_reconcile.py
python -m coverage run -m unittest discover -s "$base/strict-local-gate" -p test_private_receiver.py
python -m coverage combine "$tmp"
python -m coverage xml -o "$tmp/python.xml"
node --test --experimental-test-coverage --test-coverage-include=sonar-gate.mjs --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination="$tmp/node.info" sonar-gate.test.mjs
echo "Compare the 19 Python and 12 Node test outcomes and reports in $tmp"
```
