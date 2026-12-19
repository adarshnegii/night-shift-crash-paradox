# Crash Paradox: Google ADK three-way crossover

**Private review only.** This separate experiment uses real historical Google ADK SDK releases, as opposed to replaying extracted call patterns. It did not produce or replace the six-hour evidence, run Omega, ask Tirion for repairs, or generate a Sonar analysis. Both included workers are byte-identical to existing, public GitHub revisions; neither was changed.

| Google ADK | SQLite handler | Jobs | Callbacks | Persisted receipts | Duplicates |
|---|---|---:|---:|---:|---:|
| 2.12.0 (affected) | Append only | 5 | 10 | 10 | 5 |
| 2.12.0 (affected) | Frozen d4d2b6c | 5 | 10 | 5 | 0 |
| 2.12.0 (affected) | Terra 93eec89 | 5 | 10 | 5 | 0 |
| 2.14.0 (upstream fix) | Append only | 5 | 5 | 5 | 0 |
| 2.14.0 (upstream fix) | Frozen d4d2b6c | 5 | 5 | 5 | 0 |
| 2.14.0 (upstream fix) | Terra 93eec89 | 5 | 5 | 5 | 0 |

Each row contains five independent retry trials and excludes one no-fault control for that release/handler. Across both releases the archived run therefore contains **36 ADK observations**, not 36 separate defects. Every no-fault control had one callback and one receipt. Each trial had separate ADK session and receipt-store databases. We checked actual callback invocations, stored ADK outputs, and exact job/payload rows in reopened read-only SQLite. Both guarded handlers contained the duplicate writes in this fixture; **neither prevented Google ADK from invoking a callback twice**. Terra matched the frozen worker at this boundary; this is not evidence that it is more capable.

## Separate worker fault controls

For each release environment and guarded worker we ran another six invocations with an independent SQLite store, **24 subprocess invocations total**. These simulated exit-code fault controls are not SDK trials or actual OS kills.

- A fresh precommit fault exited 75 without ACK, and a read-only connection could query an empty receipts table. The frozen worker executes the INSERT and rolls it back. The Terra worker exits **before executing the INSERT**; the zero-row result does not prove Terra can recover from an interrupted, already-executed but uncommitted INSERT.
- A postcommit fault exited 75 without ACK and left exactly A. Retrying unchanged, including with the precommit flag, ACKed without adding a row.
- Same ID with a conflicting payload exited 65 without ACK and without changing the row. Distinct B with the same payload ACKed and added a separate row.

## Reproduce

For an offline integrity and semantic check, run `sha256sum -c SHA256SUMS && python3.12 -IB verify.py` from the extracted directory. No accounts, keys, model requests or network are needed for this check.

For a fresh live SDK experiment, use two Linux CPython 3.12 environments with the included dependency pins installed. The following one-time setup uses free public PyPI downloads only; the benchmark itself uses no network, credentials, service sessions or models. The runner disables SDK network connects via Python audit hook and uses a minimal environment and per-trial temporary storage. It runs only existing published source, not arbitrary model-generated input.

```sh
python3.12 -m venv /tmp/cp-adk-212
python3.12 -m venv /tmp/cp-adk-214
/tmp/cp-adk-212/bin/python -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -r requirements-2.12.0.txt
/tmp/cp-adk-214/bin/python -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -r requirements-2.14.0.txt
python3.12 -IB run_pair.py fresh-results --existing /tmp/cp-adk-212/bin/python /tmp/cp-adk-214/bin/python
```

The reports under `evidence/` include raw counts/rows from synthetic trials, release-level peak RSS and wall-clock timings. Timings include startup/SQLite/workflow overhead, use five retry trials per cell, and are not production or throughput benchmarks. Peak RSS is the SDK parent process only, not a measurement of the full process tree or separate worker memory. Requirements are pinned by version, not per-platform artifact hash, and transitive versions differ between the releases.

## Attribution and scope

Upstream [Google ADK issue #7524](https://github.com/google/adk-python/issues/7524) documents this retry behavior; [PR #7526](https://github.com/google/adk-python/pull/7526) and [upstream commit 3b74a99](https://github.com/google/adk-python/commit/3b74a99bd0e4e405fadd712e7253af2b0dcbe25d) credit ShaoLOWu for Google's fix. The tested [2.14.0 release](https://github.com/google/adk-python/releases/tag/v2.14.0) contains that upstream fix. Crash Paradox supplied the downstream receipt guard and comparison harness only. This does not establish exactly-once writes to remote systems, behavior under all schedulers, the first fixed SDK version, or performance at scale.

Worker source: [frozen candidate d4d2b6c](https://github.com/adarshnegii/night-shift-crash-paradox/tree/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1) and [exact Terra candidate 93eec89](https://github.com/adarshnegii/night-shift-crash-paradox/tree/93eec8959b138e0bf636b2d41e2de6e770d1052a). Both use the same exact database helper. The published two-lane exhibit remains unchanged.

A second fresh run of the packaged entry point matched all logical totals and control outcomes. `evidence/repeat-summary.json` records its separate timing summary; it is not included in the headline counts. The source package carries the Crash Paradox MIT license; both Google ADK distributions carry Apache License 2.0 and are fetched separately, not bundled.
