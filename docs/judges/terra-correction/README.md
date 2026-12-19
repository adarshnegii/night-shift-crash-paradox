Tirion repaired it. Omega rejected it.
Tirion tried again.
======================================

**Separate live experiment. Not the six-hour qualifying run.**

| Step | What was recorded |
|---|---|
| Reproduce | The public original committed A and exited **75** without ACK. Its retry ACKed. The independent SQLite query reopened the store and counted **2 receipts for 1 job**. |
| Reject | Tirion called GPT‑6.1 Terra at Medium using ChatGPT OAuth. Its first genuine proposal took 15.167 s. The pre-commit invocation exited 75 without ACK; the independent query returned exactly `no such table: receipts`. No candidate was promoted. |
| Feed back | Omega delivered the exact rejection, three completed check labels, and the rejected proposal bytes. The prompt was reconstructed from the workflow and matched the recorded SHA-256. No frozen repair or operator-provided fix was included. |
| Verify | The second genuine Terra response took 10.050 s. All **36 worker invocations** passed, including reopening SQLite to compare row effects. Omega skipped the third proposal. |
| Gate | The same passing bytes are in [draft PR #4](https://github.com/adarshnegii/night-shift-crash-paradox/pull/4), commit `93eec8959b138e0bf636b2d41e2de6e770d1052a`. Its later [Sonar check #155897612633](https://github.com/adarshnegii/night-shift-crash-paradox/runs/155897612633), app **12526**, concluded `success`. [SonarCloud](https://sonarcloud.io/dashboard?id=adarshnegii_night-shift-crash-paradox&pullRequest=4) returned `OK`: five evaluated conditions passed, zero new issues/hotspots. |

**Passing source SHA-256:** `75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd`.

**Accounted use:** 3 reservations out of 6; 3 remain. There were two genuine model responses and one pre-inference CLI error. Internal transport sends were not independently counted. The native workflow ended **HOLD before Sonar**; the later green check is separate, not retroactive. No merge.

## Verify without inference

Within this directory, using Python 3.11 or newer:

```sh
python3 -B verify-evidence.py
```

This checks the entire manifest, sources, exact prompt reconstruction, rejection and correction event order, all 36 recorded results, reservation arithmetic and pinned public Sonar reference. No account, installation, network or model is used. The [machine-readable record](evidence.json) lists every check and distinguishes direct SQLite observations from passed assertions. It does not claim to contain raw SQLite database images or exact original synthetic IDs.

To reproduce the actual worker behavior, use **Linux with Bubblewrap, prlimit, Python 3.11+ and SQLite**:

```sh
python3 -B verify-evidence.py --replay
```

This makes disposable databases for each worker. The original fixture must reproduce two receipts. The rejected proposal must reproduce the missing table. The accepted proposal must pass the exact independent SQLite suite, including exit codes and row checks for crash/retry, distinct IDs, conflict refusal and concurrency. Generated workers execute only after the isolation probe passes. A blocked namespace is a failure to replay, never permission to run a proposal directly. No model request, package install, external service or login is needed for either verifier mode. The optional browser links above are an independent network check of the public PR and gate, not a condition of offline replay.

## Boundaries

- This is a sanitized projection from the native run, not a provider-signed transcript. Checksums detect changes, not authorship. It excludes raw provider responses, private checkpoints, credentials, local paths and account identifiers. Only public GitHub/Sonar locators and safe relative paths are included.
- The accepted candidate leaves a queryable, empty table for its pre-commit fault, but returns **before INSERT**. It does not demonstrate rollback of an already-executed uncommitted insert. Preserve the [original six-hour record](https://github.com/adarshnegii/night-shift-crash-paradox/tree/7efbe8692ec8aac4361d69670d903eed357f40a0/runs/2026-12-18) and frozen worker for its stronger historical rollback examples. No native live-request crash recovery was performed here.
- The ADK portions of this 36-invocation suite replay recorded retry patterns. [The separate ADK exhibit](https://github.com/adarshnegii/night-shift-crash-paradox/tree/4d880fbeb9f8adbd2c3453835b4e3b664b4d3d8f/docs/validation/google-adk) uses actual releases and credits Google's fix. Neither proves remote exactly-once delivery.
