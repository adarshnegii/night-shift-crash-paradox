# Crash Paradox
**A worker crashes after saving an order. Will a retry save it twice?**

| What the caller sees | What SQLite records: broken worker | Frozen repair |
|---|---:|---:|
| A commits and exits without an ACK. The retry returns ACK. | 2 receipts for A | **1** receipt for A |
| A different request B returns ACK. | 1 receipt for B | **1** receipt for B |

**Developer decision: review the [one-file repair](https://github.com/adarshnegii/night-shift-crash-paradox/pull/1/files).** The overnight verifier observed 23,458 receipts for 23,458 synthetic jobs. A trusted Sonar check passed for the same worker revision. Neither fact is authorization to merge.

**Start here:** [one-minute judge brief](docs/judges/JUDGE-BRIEF.md) · [timestamped run log](runs/2026-12-18/README.md) · [sponsor event history](docs/judges/sponsor-chain.json) · [architecture](docs/judges/ARCHITECTURE.md) · [SonarCloud PR](https://sonarcloud.io/dashboard?id=adarshnegii_night-shift-crash-paradox&pullRequest=1)

### 1. Verify the overnight evidence

Clone the evidence branch, not the default branch. The commands below assume a POSIX shell on Linux; Git, Python 3.11+ with SQLite and `sha256sum` are enough for this first part. Once downloaded, no network, account or paid service is needed.

```sh
git clone --branch evidence/verified-night-shift https://github.com/adarshnegii/night-shift-crash-paradox.git crash-paradox-evidence
cd crash-paradox-evidence
sha256sum --check EVIDENCE-SHA256SUMS
python3 -B runs/2026-12-18/verify.py
```

Expected: 4,265 verified cases, 4,300 guard observations, nonempty work in all 24 quarter-hour windows. The checksums detect changes to the distributed exhibits; they do **not** certify the author or authenticate an undisclosed raw log.

### 2. Reproduce the failure, repair and restart

From that same evidence checkout, create a **second working directory** at the immutable worker revision. Its parent has the broken fixture; the candidate preserves it alongside the repair. Keep the evidence branch separate: its documentation commit is **not** the SHA of the passing candidate check.

```sh
git worktree add --detach ../crash-paradox-worker d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1
cd ../crash-paradox-worker
npm ci --ignore-scripts --no-fund --no-audit
npm test
node ../crash-paradox-evidence/docs/judges/companion/probe.mjs
```

Use Node.js 22.18+ and npm; the initial lockfile install uses the public registry. No API key, Docker or production database. Leave normal Python assertions enabled. Five Python tests inspect real worker behavior; twelve Node tests check the decision logic using simulated GitHub responses. The independent observer reads SQLite rows, rejects the deliberately unchanged baseline after a second attempt, kills **only its own disposable coordinator** after a checkpoint, and resumes. Its selection between the two existing workers is scripted, not a new Tirion session.

### 3. Inspect the exact Sonar check

From the frozen worker checkout above, run the stock, read-only workflow:

```sh
SONAR_REPO_OWNER=adarshnegii SONAR_REPO_NAME=night-shift-crash-paradox SONAR_CHECK_APP_ID=12526 SONAR_CHECK_NAME='SonarCloud Code Analysis' node review-workflow.mjs
```

Read `output.decision`, not just workflow status. A recorded [REVIEW](docs/judges/observations/live-clean-review.json) bound successful replay to [check 154985070809](https://github.com/adarshnegii/night-shift-crash-paradox/runs/154985070809). An unavailable endpoint, failed replay, or missing matching successful check warrants HOLD. The historical snapshot cannot replace the live result. See the [offline cross-check](docs/judges/JUDGE-BRIEF.md#cross-check-the-sponsor-snapshot).

### What these results establish

Tirion produced guided edits to the worker. Omega coordinated verification and saved the recovery frontier. SonarQube supplied the draft-PR quality check; it does not establish runtime behavior. The six-hour run used the existing frozen worker and **made zero model-provider calls**. Earlier guided repair, integrated restart ending on HOLD, subsequent check and completed shift are distinct observations. No end-to-end autonomous corrective edit is established by this packet. This is evidence for one SQLite fixture, not a guarantee about other services, external payments or sudden machine power loss.

Tirion was the primary coding tool; ChatGPT Dot and GPT‑6.2 Astra assisted with research, independent tests, documentation and supplementary SDK/API work. [MIT license](LICENSE).
