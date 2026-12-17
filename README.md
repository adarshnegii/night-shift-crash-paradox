# Crash Paradox

A worker commits a receipt, then exits before acknowledging the request. The retry should acknowledge the original receipt, not write a second one. Our synthetic SQLite ledger makes that difference inspectable.

**What is verified locally:** The Tirion-built baseline wrote two receipts after replay. The repaired worker preserved one receipt for the same ID, kept a distinct ID with the same payload, rejected conflicting reuse, and recovered unfinished work after an exit before commit. Five Python tests and twelve local Sonar decision tests pass. A separate keyless Omega SDK drill was interrupted with SIGKILL after its checkpoint. A new process resumed without repeating investigation. The local Omega review also ran the behavior suite and held the exact clean commit because no live Sonar check was configured.

**Not submission-ready:** No live SonarQube verdict, autonomous repair workflow, or six-hour unattended run has been verified. The gate tests use simulated GitHub responses. This fixture models process exit, not sudden power loss or production traffic.

## Run the local checks

Requires Node.js 22.18+ and Python 3. No Docker, provider key, or database server is needed for these checks.

```sh
npm ci --ignore-scripts
npm test
```

To run the deterministic checkpoint drill from two terminals, create a fresh private temporary directory and use its path in both commands:

```sh
node omega-drill.mjs start /path/to/private-run-directory
# After CHECKPOINT_READY, stop only that disposable process.
node omega-drill.mjs resume /path/to/private-run-directory
```

The receipts must contain one investigation and one verification for the same evidence ID. An unfinished step may rerun; this is not a guarantee that external side effects happen exactly once. The separate operation of killing the coordinator is not part of the unattended-run evidence.

## Quality decision

Run `node review-workflow.mjs` from a clean committed checkout. It allocates a private evidence directory under the operating system's temp location. Set `SONAR_REPO_OWNER`, `SONAR_REPO_NAME`, `SONAR_CHECK_APP_ID`, and `SONAR_CHECK_NAME` only after verifying the app and check name on your Sonar-linked repo. Missing configuration yields HOLD after replay.

The reader uses the public GitHub check-runs API for the exact candidate SHA, the configured trusted Sonar app ID, and the exact check name. Missing, stale, incomplete or failed evidence holds a candidate independently of behavior replay. Passing both checks means **review**, not merge.

## Development disclosure

Tirion was the primary coding tool. OpenRouter’s free NVIDIA Nemotron route generated the fixture, candidate, regression tests, Omega draft and Sonar-reader draft. ChatGPT Dot and GPT‑6.2 Astra supported research, review, documentation and supplementary SDK/API corrections and independent tests. Local results above were independently tested; failed attempts are not reported as successes.

## Submission checklist

- [ ] Publish only this licensed entry repository with no credentials.
- [ ] Bring the unchanged SonarQube gate to a passing state on main and link the project.
- [ ] Save six consecutive unattended hours of meaningful work, with a genuine timestamped log.
- [ ] Record a separate restart, a demo of at most three minutes and the actual morning report.
- [ ] Complete sponsor feedback and obtain Adarsh’s approval before submitting.
