# SIGKILL after SQLite INSERT and before COMMIT

**Private review exhibit.** Separate from the historical six-hour qualifying run, the ADK crossover, and the Terra/Omega sponsor workflow. It uses two existing exact worker revisions, a new trusted test adapter, and the host OS's real SIGKILL. No models, services or accounts are used.

## What we actually observed

Five fresh database trials each for [frozen d4d2b6c](https://github.com/adarshnegii/night-shift-crash-paradox/blob/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1/candidate.py) and [Terra 93eec89](https://github.com/adarshnegii/night-shift-crash-paradox/blob/93eec8959b138e0bf636b2d41e2de6e770d1052a/candidate.py) passed on Linux. Packaged sources and shared database helper are byte-identical to those Git commits; hashes are checked before and after live testing.

1. Insert and commit one control receipt through the uninstrumented worker.
2. Use the trusted adapter to load the same, unmodified worker source. The adapter substitutes a SQLite Connection subclass. It calls the **real** SQLite `execute`, waits for the real INSERT to return, verifies the changed-row count is one and reads A back on that same connection with `in_transaction=true`. It fsyncs a witness file and directory, then blocks without returning the cursor to the worker.
3. The supervisor reopens the database with an independent read-only SQLite connection. It sees the prior control receipt but **not A** while the writer is paused. It then sends SIGKILL to its own child process, observes the actual signal exit (`-9`), and confirms the worker never printed ACK. The adapter's separate barrier marker is test output, not worker ACK.
4. The supervisor independently reopens the database, sees the original control receipt but no A, and records `PRAGMA integrity_check = ok`. The group of six identical, uninstrumented retry processes is released from a thread barrier and produces six ACKs with one persisted A. A subsequent mixed group is released the same way: three matching payloads ACK, three conflicting payloads exit 65 without ACK, and A is unchanged. One distinct job B ACKs and adds the second application receipt. Final rows are A, B and the original control, with integrity still OK.

**Per archived run:** 10 actual kills, 60 identical retry invocations, 60 mixed invocations (30 conflicts), 10 distinct jobs and 2 disarmed adapter controls. All passed. A separately repeated fresh run passed the same matrix; it is not added to the headline counts.

## How to verify

On Linux with Python 3.12+ (standard library only), run:

```sh
sha256sum -c SHA256SUMS
python3 -IB verify.py
python3 -IB run_kill.py > new-run.json
python3 -IB verify.py new-run.json
```

Run the offline check before writing files into the extracted exhibit, or put `new-run.json` outside it. The static verifier confirms hashes, UTC order, writer and independent-reader assertions, real signal exit as recorded by the supervisor, exact candidate identity, ACK/exit behavior and persisted data for every trial. The fresh replay independently generates those observations and is stronger than trusting the static projection. Neither a manifest nor our local trace is a third-party signed proof.

## Read the boundary correctly

- This closes the earlier **coverage gap** for Terra on the tested normal write path: its actual INSERT was interrupted before COMMIT. It does **not** change Terra's own `--before` branch, which still exits before attempting INSERT. The frozen worker's earlier flag test exercised an explicit rollback; this exhibit observes actual process death, without running cleanup code.
- The adapter changes runtime instrumentation, not source bytes. The pause happens at the chosen executed-SQL boundary, not at an arbitrary CPU instruction. It does not test power loss, OS crash, fsync durability, remote side effects, arbitrary code paths, or production retry policies.
- Concurrency groups are barrier-released processes; this does not prove each process held a SQL write lock simultaneously or test choosing between conflicting first writers on a brand-new job. After six matching fresh retries, the mixed cohort tests the established A payload. There is no scheduler-dependent winner in the assertion.
- This is stronger reproducible reliability evidence for real-world usefulness and scope of verification, not proof of live Tirion repair, automated branch veto, or more sponsor-tier coverage. It does not by itself warrant changing qualification claims.
