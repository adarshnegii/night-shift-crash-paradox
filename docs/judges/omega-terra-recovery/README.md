# Omega picked up where it stopped

**A separate post-capture recovery drill.** This is neither the six-hour qualifying run nor a crash during an active Tirion request.

An Omega 1.5.0 coordinator durably saved the already verified Terra proposal and an Omega checkpoint at the boundary before its quality step. At **18:55:16.208864 UTC, 19 Dec 2026** the supervisor sent SIGKILL and confirmed signal exit. A separate process resumed the checkpoint, reused the existing capture and its 36-check result without rerunning them, and queried GitHub plus SonarCloud. At **18:55:19.491 UTC** the workflow recorded **REVIEW** only. It never merged or published anything. No new worker or model calls occurred.

- [Exact draft PR #4](https://github.com/adarshnegii/night-shift-crash-paradox/pull/4) and [GitHub check #155897612633](https://github.com/adarshnegii/night-shift-crash-paradox/runs/155897612633), trusted app **12526**, successful for commit **`93eec8959b138e0bf636b2d41e2de6e770d1052a`**.
- [SonarCloud result](https://sonarcloud.io/dashboard?id=adarshnegii_night-shift-crash-paradox&pullRequest=4): **OK**, five conditions passed for that revision. The resumed run read existing provider results, not a new Sonar analysis.
- [Separate judge kit for the genuine Tirion correction and behavioral verification](https://github.com/adarshnegii/night-shift-crash-paradox/tree/evidence/terra-correction/docs/judges/terra-correction).
- [Original qualifying run on the frozen candidate](https://github.com/adarshnegii/night-shift-crash-paradox/tree/7efbe8692ec8aac4361d69670d903eed357f40a0/runs/2026-12-18). It did not use the Terra correction.

## Verify without an account

1. Run `python3 -B verify-evidence.py` offline to verify the packaged hashes, assertions, event ordering, exact-revision match and labelled fixtures. Inspect `evidence/native-timeline.json` and `evidence/native-gate-observation.json`. Original signal exit and file-preservation observations are reported by the supervisor; the package does not contain raw checkpoints, OS identifiers or signed provider receipts. File checksums verify integrity, not historical authenticity. The linked public check and the behavioral replay provide independently inspectable corroboration.
2. To reproduce **the process recovery** on Linux with Node 22.18+ and Python 3, run `npm ci --ignore-scripts --no-audit --no-fund` once for the pinned Omega SDK, then `python3 -B replay/verify-restart.py`. The replay starts an actual Omega process, sends SIGKILL, resumes it and checks that completed work was not repeated. It reads the archived gate observation **offline** and labels that outcome as replay, not a live fetch. It neither runs the proposal as code nor contacts a model/provider.
3. Verify the public check and dashboard separately for current status. The historical native run queried actual public records after restart, using the official read-only GitHub CLI and anonymous SonarCloud reads; an earlier cloud rehearsal properly held when those endpoints timed out.

Missing, wrong-SHA (stale), neutral and failed verdicts plus a newer failed check superseding an older success are **five explicitly synthetic policy fixtures**, not claims about the candidate’s actual Sonar history. REVIEW indicates eligibility for human review only and is not a merge or branch-protection enforcement claim.
