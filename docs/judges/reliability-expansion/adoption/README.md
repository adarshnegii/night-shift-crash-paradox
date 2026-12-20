# Bring a reviewed SQLite worker: one real adapter boundary

Can a worker with a different table layout use the same independent verifier? This synthetic inbox stores each accepted delivery in **inbox_events(delivery_key, body_text)**. A read-only SQLite view exposes **receipts(job_id, payload)** to the observer. Its job is to persist an inbox event, not to send email. Duplicate delivery IDs must preserve the original body.

**Result:** the third implementation passed all 36 worker invocations under a native Linux Bubblewrap namespace. The independent runner and acceptance criteria were unchanged, not embedded inside the candidate. The admission result, including the inspected source digest, is in `observed/native.json`. The ADK-labeled entries are the historical call-count **trace inputs**, not new executions of Google's SDK. The existing public ADK crossover is the separate upstream application validation.

**Provenance:** this example was written as an original supplementary adapter by GPT-6.2 Astra Ultra for the compatibility exercise. It is not a Tirion repair, external team adoption, a production mail integration, or a new sponsor verdict. Do not give it to a future repair model as a reference solution. It is not part of the six-hour qualifying run. Preserved frozen and Terra candidates did not change.

## Reproduce

Linux x86-64 with Python 3.11+ and SQLite, Bubblewrap, prlimit, working unprivileged user/network namespaces. No network service, account, package installer, or model is required. From this exhibit:

```sh
sha256sum -c SHA256SUMS
python3 -IB screen/admit_worker.py bundle --reviewed-sha256 2a1466a001fbc403c8d589a3f08cbd5902e7f66b6f9b4633e7dc62ac8910f54d
```

Look for `decision: COMPATIBLE_UNDER_TEST`, `workerExecuted: true`, `result.ok: true`, 36 entries in `completed`, and `sonar: not run`. If namespaces are blocked, HOLD is the right result; never use the unsandboxed worker command as a workaround. Negative control: replace the **command-line** reviewed digest with 64 zeros. Expect UNSUPPORTED before the worker executes. Local return code alone is not an approval; read the decision field.

## How to supply another adapter

1. Use an isolated copy, not a production queue or production database. Review its Python source and the fixed helper. Support just the existing positional `DB JOB PAYLOAD [--before|--after]` contract. If your system has different effects (remote API, PostgreSQL, external mail), stop: this verifier does not cover it.
2. Expose observable durable TEXT job IDs/payloads as a read interface; a table alias/view may be sufficient. You must independently establish that the projection represents the application's real effect. A name match or a self-reported ACK is insufficient. No general schema migration is promised.
3. Supply candidate.py, the reviewed database.py and a data-only manifest. Hash the bytes, review the manifest separately, and pass its approved digest explicitly. Do not simply trust a hash supplied by an unreviewed worker.
4. Run unchanged independent admission. An unsupported result is not a diagnosed defect or a new repair budget. A compatibility pass is not permission to merge. Do not start inference from this example.

**Native safety conditions:** preflight required >2 GiB available RAM and AC; the measured check began with ~3.22 GiB available and ~3.04 GiB free in the temporary filesystem. A bounded user scope capped at 512 MiB / 96 tasks; a 1 GiB available-memory stop was monitored. The new worker only executed inside Bubblewrap (distinct network namespace).
