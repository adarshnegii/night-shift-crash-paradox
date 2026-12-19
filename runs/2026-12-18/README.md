# December 18–19, 2026 · Six-hour verification log

**Outcome:** 23,458 persisted receipts for 23,458 synthetic jobs on candidate [d4d2b6c](https://github.com/adarshnegii/night-shift-crash-paradox/tree/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1). Treat this as evidence for human review of one worker, not as an automatic release.

| Observation | Result |
|---|---|
| Shift start → finish (UTC) | Dec 18 18:23:38.396 → Dec 19 00:23:39.759 |
| Shift start → finish (IST) | Dec 18 23:53:38.396 → Dec 19 05:53:39.759 |
| Final awake-clock reading | 21,600.689 s; sampled before the closing gate read |
| Case completions / resource samples | 4,265 / 4,300 |
| Work in 15-minute windows | 177–178 cases in each of 24 windows |
| Injected failures | 9,193 before commit; 9,223 after commit |
| Concurrent retries / refused conflicts | 37,328 / 8,530 |
| Worst gaps | 5.236 s between guard samples; 4.707 s from previous completion to next case start |
| Recorded all-observation resource minima | 3.54 GiB available RAM, 65.57 GiB free disk |
| Model-provider calls during this shift | 0 |

### Read and replay the evidence

- [cases.csv](cases.csv): one line per completed case, with its original UTC completion timestamp, monotonic start and finish offsets from shift start (nanoseconds), synthetic seed, trial counters, receipt duration, successful Omega fixture/audit steps and checkpoint-event count.
- [guards.csv](guards.csv): original UTC timestamp and elapsed monotonic/boot clocks, available RAM in KiB, free disk in bytes, for every periodic guard.
- [entry.json](entry.json): source identifiers and digests, original bounds, counters, resource minima, original runner's active-case accounting and 24 per-window counts. Raw boot, account, trace and session identifiers, prompts and machine paths are not needed to run the verifier.
- [verify.py](verify.py) independently reconciles the ordered case-receipt hash chain, row counts, checkpoint presence, time order/gaps, case/guard bounds, per-bucket totals and thresholds. The manifest’s original-ledger digest is an integrity reference; the public export is **not** a raw ledger, signature or third-party attestation. Unique original Omega/checkpoint IDs were checked during projection and omitted; the offline reader independently verifies case seed uniqueness, not those removed IDs.

From the repository root, run `python3 -B runs/2026-12-18/verify.py`. No account, dependency install or network. For negative controls run `python3 -B runs/2026-12-18/test_verify.py`: the tests alter **temporary copies only** and require HOLD for dropped rows, clock divergence, changed receipt data or missing checkpoints. These are tests of the verifier, not historical failures.

The original runner reported about 1 h 16 min in its active-case accounting; the six hours include deliberate pacing, not six hours of continuous CPU or inference. The lowest all-observation resource readings can occur at case boundaries, so need not equal the minimum in the periodic-guard CSV. The earlier stopped run, guided edits and restart exercise are [separate events](../../docs/judges/sponsor-chain.json) and never contribute to these totals.
