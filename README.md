# Crash Paradox

**[Open Crash Paradox](https://adarshnegii.github.io/crash-paradox/)** · [Interactive Morning Report](https://adarshnegii.github.io/crash-paradox/morning-report.html) · [Crash Time Machine](https://adarshnegii.github.io/crash-paradox/crash-time-machine.html)

A worker saves an order, then crashes before saying it succeeded. When the caller retries, both the broken and repaired workers say `ACK`. Only the database shows the difference: two receipts for order A on the broken worker, one on the repair. A different order B with the same payload still gets its own receipt.

**After the six-hour run** · [How PR #7 went from red to green](docs/judges/repair-record/README.md) · [Exact Sonar check](https://github.com/adarshnegii/night-shift-crash-paradox/runs/156131294166) · [Reproduce local coverage](docs/judges/repair-record/coverage/README.md)

New-code duplication fell from 55.4% to 1.3% and security improved from D to A. One maintenance warning remained. This later draft is separate from the qualifying run.

**Start here:** [Judge Evidence Index](docs/judges/evidence-index.md) · [Morning Report: public summary](#morning-report) · [Try a custom job](#try-a-custom-job) · [Google ADK comparison][adk] · [One-minute judge guide][guide] · [Six-hour case and resource log][run] · [Reproduce the crash and restart][replay] · [Complete evidence kit][kit]

## Morning Report

**Decision: review [the one-file repair][diff]. Do not auto-merge.** In the December 18–19 run, the frozen worker persisted **23,458 receipts for 23,458 synthetic jobs**. The [timestamped case and resource log][run] covers 21,600.689 awake seconds: work finished in all 24 quarter-hour windows, across 4,265 cases and 4,300 resource samples. That time includes pacing. The worker faced 37,328 concurrent retries and refused 8,530 conflicting requests. No model-provider calls were made during this run.

The website illustrates the retry with A/B. Use [your own inputs](#try-a-custom-job) to run the Python workers and inspect the SQLite results. The [ordered sponsor records][chain] separate the earlier rejected proposal, three guided Tirion edits, a coordinator restart exercise and the later exact-candidate Sonar check. The restart exercise ended on `HOLD`; the later passing check does not change that result. These historical records do not establish a single fully autonomous rejected-proposal-to-successful-correction run; the separate experiment below records a later one.

| Revision | What you can verify |
|---|---|
| Original baseline: `8650b69d` | The [main Sonar check][main-gate] passed on this exact revision. It did not test the later worker. |
| Frozen worker: `d4d2b6c` | The [draft repair][diff], the [candidate's own Sonar check][candidate-gate] and the overnight log refer to this worker. It is not merged into `main`. |
| Evidence edition: `7efbe86` | The [checksummed kit][kit] adds public verification instructions and timestamped exhibits. It is not the commit that received the candidate check. |

## Terra correction (separate live experiment)

After the qualifying run, Omega sent the exact verifier error, `no such table: receipts`, back to Tirion. Terra Medium's second proposal passed **36 independent behavioral checks**; the third was skipped. [Draft PR #4][terra-pr] preserves the exact worker bytes, and its [later SonarCloud check][terra-check] passed with zero new findings. The worker exits before INSERT in its pre-commit fault; this is not a stronger rollback witness than the original worker. The [no-model judge kit][terra-kit] contains the two proposals, verifier observations and replay instructions. This experiment is not part of the six-hour ledger and is not a merge recommendation.

The [Judge Evidence Index](docs/judges/evidence-index.md) keeps the original six-hour proof separate from the later correction, recovery, strict gate prototype, ADK crossover, real after-INSERT process-kill test and [integrated Omega rehearsal](docs/judges/evidence-index.md#10-integrated-omega-reliability-rehearsal). Each entry links the exact exhibit, reproduction steps and limitations.

## Verify the result

From a POSIX shell in a new directory, use Git, Python 3.11+ with SQLite, and GNU `sha256sum`. The clone uses the public repository; the checksum and run checks need no account, key or network.

```sh
git clone --branch evidence/verified-night-shift https://github.com/adarshnegii/night-shift-crash-paradox.git crash-paradox-evidence
cd crash-paradox-evidence
git switch --detach 7efbe8692ec8aac4361d69670d903eed357f40a0
sha256sum --check EVIDENCE-SHA256SUMS
python3 -B runs/2026-12-18/verify.py
```

Expect 18 hashes to match and all 4,265 case rows and 4,300 guard rows to reconcile. The checksums detect changes to the published evidence; they do not authenticate a private ledger or certify the result on behalf of the organizers.

For the behavioral replay, follow [the worker and restart instructions][replay] from that evidence checkout. Use the separate frozen-revision worktree specified there, not `main` or the evidence commit. Node.js 22.18+, npm and a first-time install from the public registry are needed. The observer reads SQLite directly and kills only its own disposable Omega coordinator. You should see `A=2, B=1` on the broken worker, `A=1, B=1` on the repair, and the same evidence ID after restart without repeating investigation.

For a fresh gate decision, use [the exact-revision workflow][gate-workflow]. An unavailable or nonmatching check means `HOLD`, even if the behavior passes. `REVIEW` permits human review, never a merge. A process crash on a synthetic SQLite fixture is not a machine power loss or proof of exactly-once effects in other services.

## Try a custom job

The A/B illustration uses fixed examples. To test the real workers, start in the evidence checkout from **Verify the result** above. This test needs only Git and Python with SQLite. Skip the first command if you already created the worker directory.

```sh
git worktree add --detach ../crash-paradox-worker d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1
cd ../crash-paradox-worker
```

Choose two different job IDs (`a` and `b`) and two different payloads (`payload` and `conflict`). The broken worker reserves `--crash` as a flag. Run this in a POSIX shell with Python assertions enabled.

```sh
python3 -B - <<'PY'
import os, sqlite3, subprocess, sys, tempfile
from pathlib import Path

a, b = "order-407 / café", "order-408 / café"
payload, conflict = '{"item":"किताब","qty":3}', '{"item":"किताब","qty":4}'
with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, TMPDIR=tmp)
    def call(worker, db, *args, status=0):
        p = subprocess.run([sys.executable, "-B", worker, db, *args],
                           env=env, capture_output=True, text=True)
        assert p.returncode == status and not p.stderr, p
        assert p.stdout.strip() == ("ACK" if status == 0 else ""), p
    call("fixture.py", "broken.db", a, "--crash", status=75)
    call("fixture.py", "broken.db", a)
    call("fixture.py", "broken.db", b)
    call("candidate.py", "fixed.db", a, payload, "--after", status=75)
    call("candidate.py", "fixed.db", a, payload)
    call("candidate.py", "fixed.db", b, payload)
    call("candidate.py", "fixed.db", a, conflict, status=65)
    for db, expected in (("broken.db", [(a, 2), (b, 1)]),
                         ("fixed.db", [(a, 1), (b, 1)])):
        with sqlite3.connect(Path(tmp) / db) as c:
            counts = c.execute("SELECT job_id, count(*) FROM receipts GROUP BY job_id").fetchall()
            assert dict(counts) == dict(expected), counts
            if db == "fixed.db":
                assert c.execute("SELECT DISTINCT payload FROM receipts").fetchall() == [(payload,)]
            print(db, counts)
PY
```

Each worker crashes after saving the first receipt and before acknowledging it. Both acknowledge the retry. Look for two rows for the first ID in `broken.db` and one in `fixed.db`. The second ID keeps its own receipt even with identical content. Reusing the first ID with changed content exits with code 65 and leaves the rows unchanged. The test removes the temporary databases when it ends.

## Google ADK comparison

In a [separate experiment with Google ADK 2.12.0][adk], five jobs triggered ten calls. The append-only handler saved ten receipts and Crash Paradox saved five. Google's fix in 2.14.0 prevented the duplicate calls in this example. Crash Paradox protects the SQLite write while allowing the caller to retry.

## Development disclosure

Tirion was the primary coding tool. ChatGPT Dot and GPT‑6.2 Astra also supported research, independent testing, documentation and supplementary SDK/API changes. The [sponsor history][chain] identifies the guided worker edits; do not infer that every historical code change was made by Tirion. [MIT license](LICENSE).

[guide]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/docs/judges/JUDGE-BRIEF.md
[run]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/runs/2026-12-18/README.md
[kit]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/README.md
[replay]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/README.md#2-reproduce-the-failure-repair-and-restart
[gate-workflow]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/README.md#3-inspect-the-exact-sonar-check
[chain]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/docs/judges/sponsor-chain.json
[diff]: https://github.com/adarshnegii/night-shift-crash-paradox/pull/1/files
[main-gate]: https://github.com/adarshnegii/night-shift-crash-paradox/runs/154627831219
[candidate-gate]: https://github.com/adarshnegii/night-shift-crash-paradox/runs/154985070809
[adk]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/4d880fbeb9f8adbd2c3453835b4e3b664b4d3d8f/docs/validation/google-adk/README.md

[terra-pr]: https://github.com/adarshnegii/night-shift-crash-paradox/pull/4
[terra-check]: https://github.com/adarshnegii/night-shift-crash-paradox/runs/155897612633
[terra-kit]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/59e5f2cb810e9092ebb37f5d9dcee99bfdb05382/docs/judges/terra-correction
