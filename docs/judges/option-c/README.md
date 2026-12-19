# 10. Integrated Omega reliability rehearsal

This short, no-model experiment is **separate from the qualifying six-hour run**.
It can be reproduced from these files with reviewed fixtures. The native Omega
SDK first investigated and verified the exact Terra worker, then ran actual
after-INSERT process-kill tests and two separate pinned Google ADK environments.
A supervisor sent SIGKILL to the Omega coordinator at its durable boundary.
A new process reused the completed verification receipts and then pulled the
live exact-revision sponsor verdict before generating the Morning Report.

| What to inspect | Evidence |
|---|---|
| What ran, stopped and resumed | [Trace](rehearsal/trace.jsonl) · [Restart witness](rehearsal/restart-witness.json) |
| Independent SQLite before/after assertions | [Verification](rehearsal/verify.json) |
| Ten separate worker SIGKILLs and 120 retry invocations | [Transaction interruption results](rehearsal/interruption-evidence.json) |
| ADK 2.12.0 and 2.14.0 in fresh environments | [Version comparison](rehearsal/adk-run/verification.json) |
| Fresh read of exact PR #4; not a new analysis | [Sonar observation](rehearsal/sonar.json) · [GitHub check 155897612633](https://github.com/adarshnegii/night-shift-crash-paradox/runs/155897612633) |
| Recommended action and sampled resource use | [Generated Morning Report](rehearsal/Morning-Report.md) |

The original result was **HUMAN REVIEW**, not merge approval. The trusted
Sonar app (12526) reported positive quality for
`93eec8959b138e0bf636b2d41e2de6e770d1052a`; the draft PR was not current with
the protected base. A fresh read can HOLD if an API is unavailable or the
candidate's state has changed. An archived read never clears that HOLD.

**Limits.** The optional integrated Tirion live transport remains untested and
authorization-locked. This rehearsal used no model requests and did not
recover an in-flight request. The earlier genuine Tirion correction is a
[separate exhibit](https://github.com/adarshnegii/night-shift-crash-paradox/tree/59e5f2cb810e9092ebb37f5d9dcee99bfdb05382/docs/judges/terra-correction).
Only the bundled exact public worker profiles are supported; only Terra has a
registered Sonar identity. Google fixed the ADK callback duplication upstream.
Crash Paradox only suppresses duplicate downstream SQLite receipts. Resource
measurements sample process groups and are not production capacity claims.

## Reproduce

Run these commands from this exhibit folder. The archive checks need Linux and
Python 3.12+ with SQLite and take seconds. They verify archived evidence, not a
new API read. Use assertions enabled. The official worker fixtures are included.

```sh
sha256sum -c SHA256SUMS
python3 -IB verify-exhibit.py
```

The full rehearsal needs Linux, Node.js 22.18+, npm, uv, CPython 3.12 and public
registry access on first setup. The final gate requires read-only public HTTPS
access to GitHub and SonarCloud. No key or model is needed for the default
workflow. Keep 2 GiB or more available RAM at start and at least 1 GiB disk free.
The measured rehearsal was about 35 seconds after setup; first install varies.

```sh
npm ci --ignore-scripts --no-audit --no-fund
node --test experiments/optionc/*.test.mjs
for v in 2.12.0 2.14.0; do
  uv venv --python 3.12 "$PWD/adk-envs/$v"
  uv pip sync --python "$PWD/adk-envs/$v/bin/python" "experiments/optionc/evidence/adk/requirements-$v.txt"
done
run_dir="$(mktemp -d)/run"
OPTIONC_ADK_ROOT="$PWD/adk-envs" python3 -B experiments/optionc/rehearse_restart.py "$run_dir" --expanded
cat "$run_dir/Morning-Report.md"
```

If the anonymous GitHub quota is exhausted, the same read-only command accepts
`--github-readonly-gh` on a host with an existing GitHub CLI sign-in. The
quality conditions and twice-consistent snapshot policy are unchanged. See the
[workflow README](experiments/optionc/README.md) for the pinned scope and
[license](LICENSE). Excludes original unsanitized checkpoint and operator
authorization files. A witness digest alone is not provider-signed attestation.
