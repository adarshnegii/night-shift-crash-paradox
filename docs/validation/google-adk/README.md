# A retry called a completed task twice. Did both receipts survive?

This is a separate, local validation of Crash Paradox against [Google ADK issue #7524](https://github.com/google/adk-python/issues/7524). One workflow node fails once. A sibling has already recorded an artifact. When the workflow retries on ADK 2.12.0, that sibling can run again. Our comparison changes only the receipt handler within a given SDK release.

**Result:** Five jobs produced ten calls to each handler on ADK 2.12.0. An append-only SQLite handler saved ten receipts. The unmodified Crash Paradox handler saved five. It did not stop ADK from making duplicate calls. On ADK 2.14.0, Google's fix prevented the duplicate calls in this fixture.

[Open the offline comparison](Crash-Paradox-ADK-Comparison.html) · [Affected observations](evidence/adk-2.12.0.json) · [Corrected observations](evidence/adk-2.14.0.json) · [Upstream fix by ShaoLOWu](https://github.com/google/adk-python/commit/3b74a99bd0e4e405fadd712e7253af2b0dcbe25d)

| ADK release | Receipt handler | Calls from five jobs | Persisted receipts | Duplicate receipts |
|---|---|---:|---:|---:|
| 2.12.0 | Append-only | 10 | 10 | 5 |
| 2.12.0 | Crash Paradox | 10 | 5 | 0 |
| 2.14.0 | Append-only | 5 | 5 | 0 |
| 2.14.0 | Crash Paradox | 5 | 5 | 0 |

## Run it as a judge

From the directory containing this README, run:

```sh
sha256sum -c SHA256SUMS
python3.12 -IB verify.py evidence
```

These two commands use the captured observations, not the live SDK. The verifier checks both frozen worker files and every trial, including ADK's stored node-output count. The manifest is an integrity check, not a signature or independent observer. Open the HTML locally; GitHub's file viewer may show its source rather than rendering it.

For a **new live measurement**, on Linux with CPython 3.12, its venv module, space for two temporary installations and network access to public PyPI:

```sh
python3.12 run_pair.py fresh-results
python3.12 -B render_comparison.py fresh-results my-comparison.html
```

Both output names must be new. If repeating, use different names; do not overwrite evidence. The runner constructs two isolated Python environments, installs version-pinned binary packages and runs the same ordinary application retry with real local SQLite storage. No model, key, payment, cloud session or login is used. The runner exits nonzero if the observed counts differ. A failed reproduction is not a passing result; keep its output and note the SDK, Python version and platform. An offline measurement is also supported if you have already installed the two pinned environments: see `python3.12 run_pair.py --help`.

## What was counted

Each table row contains five separate retry trials, each with a fresh database and one logical job. One additional no-fault trial per release and handler gave one call and one receipt in all four controls. This makes 20 retry observations plus four controls, not 24 independent bugs. Handler order alternates. The verifier checks actual handler invocations, ADK's persisted node outputs and application rows read back from the reopened effects database. A fixed logical job key and an identical payload identify the retried operation.

## Which part is ours?

**Upstream:** [#7524](https://github.com/google/adk-python/issues/7524) documents a retry arriving before a completed sibling’s event had been persisted. [PR #7526](https://github.com/google/adk-python/pull/7526) and [commit 3b74a99](https://github.com/google/adk-python/commit/3b74a99bd0e4e405fadd712e7253af2b0dcbe25d), authored by ShaoLOWu in Google ADK, record the upstream contribution and the landed fix. That fix is an ancestor of the tested 2.14.0 source revision; this experiment does not establish the first release that contained it. The [2.14.0 release notes](https://github.com/google/adk-python/releases/tag/v2.14.0) credit that fix. Release source anchors: [2.12.0](https://github.com/google/adk-python/tree/38381f65f2bee0f70a89f938ee64e51b34916fa7) and [2.14.0](https://github.com/google/adk-python/tree/93814c3475916bf873236f4e30f6915b4b9c8698).

**Crash Paradox:** The application-level defense and crossover measurement are our contribution. [candidate.py](https://github.com/adarshnegii/night-shift-crash-paradox/blob/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1/candidate.py) and [database.py](https://github.com/adarshnegii/night-shift-crash-paradox/blob/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1/database.py) are byte-identical to the frozen public revision. The application recorded just one SQLite receipt per logical operation when ADK called it twice. The other scripts and visual are supplemental AI-assisted judge tooling, not additional Tirion product edits.

**Boundary:** This is a controlled application exception in two historical SDK releases. It is not an OS crash, a patch to ADK, proof of exactly-once remote effects, a live production deployment, a Sonar analysis, an Omega execution or part of the [earlier six-hour qualifying run](https://github.com/adarshnegii/night-shift-crash-paradox/tree/7efbe8692ec8aac4361d69670d903eed357f40a0/runs/2026-12-18). Some transitive dependency versions differ between releases; the comparison is release-level, not a change-isolated benchmark. Version pins are not platform wheel hashes. Only a matching trial matrix supports the table above. No pass is guaranteed under every scheduler.
