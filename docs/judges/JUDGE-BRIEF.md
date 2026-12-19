# Judge brief: one receipt, not two

**The key comparison:** the broken and repaired workers both ACK the retry. The broken worker records A twice; the repaired worker records A once and preserves the independent job B. You can verify this without trusting a transcript.

| Question | What to inspect | What it establishes |
|---|---|---|
| Was there a real baseline failure? | [Quick start and independent observer](../../README.md#2-reproduce-the-failure-repair-and-restart), [sample output](observations/clean-replay.json) | Direct SQLite row counts for A and B; two failed tries remain rejected in the unchanged-worker control. |
| Did Tirion propose and correct code? | [Ordered sponsor records](sponsor-chain.json), [public candidate diff](https://github.com/adarshnegii/night-shift-crash-paradox/pull/1/files) | An earlier proposal was rejected. Three separately guided edits required a payload, parsed the optional fault only in its own slot, and removed a false conflict ACK. Outstanding CLI failures after each edit: 3 → 1 → 0. Unknown timestamps are null; this is not a raw model session or a single autonomous correction. |
| What happened after a real coordinator kill? | `integrated_recovery` in [the event history](sponsor-chain.json); [repeatable observer](companion/probe.py) | The integrated drill saved the verification frontier, received SIGKILL, and resumed without repeating the repair. It ended on HOLD when the live gate read failed. The public observer separately demonstrates one investigation and one verification after SIGKILL. |
| What did Sonar actually decide? | [Exact PR check](https://github.com/adarshnegii/night-shift-crash-paradox/runs/154985070809), [captured facts](sonar/sonar.capsule.json), [observed rerun](observations/live-clean-review.json) | Trusted app 12526, check 154985070809, exact revision. The captured draft PR had zero open findings: we do not claim Sonar remediation on this candidate. An earlier baseline-main check or this draft check does not attest a future merged SHA. |
| Was there six hours of work? | [Case and resource records](../../runs/2026-12-18/README.md) | Continuous sampled evidence across 24 windows; 4,265 synthetic Omega cases with checkpoint counts, 23,458 jobs/receipts, 37,328 concurrent retries, 8,530 refused payload conflicts. The stopped earlier attempt and separate kill drill count for zero here. |

### Cross-check the sponsor snapshot

From the evidence checkout root (not the worker directory):

```sh
python3 -B docs/judges/sonar/sponsor_capsule.py --verify docs/judges/sonar/sonar.capsule.json --checkout .
```

This checks the recorded capsule’s structure, pins, parent, changed file and exact source bytes using local Git objects; it does not contact the sponsor. Compare the [public Sonar analysis](https://sonarcloud.io/dashboard?id=adarshnegii_night-shift-crash-paradox&pullRequest=1), [GitHub check](https://github.com/adarshnegii/night-shift-crash-paradox/runs/154985070809) and [candidate file](https://github.com/adarshnegii/night-shift-crash-paradox/blob/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1/candidate.py). The captured APIs were not read atomically; no signature or GitHub server-side strict verifier is implied. A later live HOLD must stay a HOLD.
