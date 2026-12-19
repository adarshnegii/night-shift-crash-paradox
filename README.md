# Crash Paradox

A worker saves an order, then crashes before saying it succeeded. When the caller retries, both the broken and repaired workers say `ACK`. Only the database shows the difference: two receipts for order A on the broken worker, one on the repair. A different order B with the same payload still gets its own receipt.

**Start here:** [Morning Report: public summary](#morning-report) · [One-minute judge guide][guide] · [Six-hour case and resource log][run] · [Reproduce the crash and restart][replay] · [Complete evidence kit][kit]

## Morning Report

**Decision: review [the one-file repair][diff]. Do not auto-merge.** In the December 18–19 run, the frozen worker persisted **23,458 receipts for 23,458 synthetic jobs**. The [timestamped case and resource log][run] covers 21,600.689 awake seconds: work finished in all 24 quarter-hour windows, across 4,265 cases and 4,300 resource samples. That time includes pacing. The worker faced 37,328 concurrent retries and refused 8,530 conflicting requests. No model-provider calls were made during this run.

This is the public text summary; the separate interactive Morning Report is not published. The [ordered sponsor records][chain] separate the earlier rejected proposal, three guided Tirion edits, a coordinator restart exercise and the later exact-candidate Sonar check. The restart exercise ended on `HOLD`; the later passing check does not change that result. This evidence does not establish a single fully autonomous rejected-proposal-to-successful-correction run.

| Revision | What you can verify |
|---|---|
| Baseline on `main`: `8650b69d` | The [main Sonar check][main-gate] passed on this exact revision. It did not test the later worker. |
| Frozen worker: `d4d2b6c` | The [draft repair][diff], the [candidate's own Sonar check][candidate-gate] and the overnight log refer to this worker. It is not merged into `main`. |
| Evidence edition: `7efbe86` | The [checksummed kit][kit] adds public verification instructions and timestamped exhibits. It is not the commit that received the candidate check. |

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
