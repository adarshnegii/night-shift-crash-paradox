# Crash Paradox: judge evidence index

Start with **the six-hour record** and **the frozen worker** to understand what qualified. Every exhibit after those two is a separate experiment, observation or replay, not part of those six hours. Nothing here authorizes a merge.

**After the six-hour run** · [How PR #7 went from red to green](repair-record/README.md) · [Exact Sonar check](https://github.com/adarshnegii/night-shift-crash-paradox/runs/156131294166) · [Reproduce local coverage](repair-record/coverage/README.md)

New-code duplication fell from 55.4% to 1.3% and security improved from D to A. One maintenance warning remained. This later draft is separate from the qualifying run.

**Fast path (about 2–5 minutes after checkout):** verify [#1](#1-original-six-hour-execution), glance at the [exact sponsor check](#5-exact-terra-sonarcloud-check), then pick a runtime claim to reproduce. Times below are estimates; network downloads and first-time dependency installation vary. Python assertions must remain enabled.

### Setup once

```sh
git clone --filter=blob:none --no-checkout https://github.com/adarshnegii/night-shift-crash-paradox.git crash-paradox-judge
cd crash-paradox-judge
git switch --detach 0af99b8bc47f15cf38e38cbc8bb8f84255e49b7d
```

Run the worktree commands below from this checkout. Each snippet runs its verifier in a subshell, leaving you in the starting checkout. These commands target exact commits, not moving branch heads. Use distinct worktree directory names if repeating. A clone plus first checkout needs network access, but the designated offline checks do not. No paid services, accounts or credentials are required for the basic route.

## 1. Original six-hour execution

[Original immutable case and guard ledger][overnight]. The historical run reconciles **23,458 receipts for 23,458 synthetic jobs** across **4,265 cases** and **24/24 quarter-hour windows**, from 4,300 resource samples. It used the frozen worker and made no model calls. The public verifier checks continuity and counts; checksums do not cryptographically certify authenticity of undisclosed raw logs. This was neither an autonomous repair session nor a production load test.

```sh
git worktree add --detach ../cp-run 7efbe8692ec8aac4361d69670d903eed357f40a0
(cd ../cp-run && sha256sum -c EVIDENCE-SHA256SUMS && python3 -B runs/2026-12-18/verify.py)
```

**Time and dependencies:** Under 5 seconds measured once checked out; Git, GNU sha256sum, Python 3.11+ with SQLite. This verifies archived data, not another six-hour run.

## 2. Frozen worker

[Frozen source][frozen] · [Exact frozen candidate Sonar check][frozen-check]. The immutable worker used by #1 is `d4d2b6c…`; independent verification observes persisted rows, not just ACK text. For the broken worker A persists twice after a lost ACK; in the frozen worker it persists once. Distinct job B still persists separately. This is a SQLite worker fixture, not a guarantee about remote side effects.

```sh
git worktree add --detach ../cp-frozen d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1
(cd ../cp-frozen && python3 -B -m unittest -v test_fixture)
```

**Time and dependencies:** ~10–45 seconds; Git, Python 3.11+ and SQLite. For full crash/retry plus restart, see [#9](#9-independent-reproduction).

## 3. Genuine Tirion correction

[Public repair chain and exact verifier][terra]. Omega rejected the first genuine Tirion proposal after SQLite reopened with `no such table: receipts`, passed the failure evidence back, then verified the second proposal across **36 behavioral invocations**. Replay does not call a model; this archive is not a provider-signed transcript. The correction run ended **HOLD before Sonar**; the later passing check is separate. Terra's built-in `--before` flag exits before INSERT. #8 separately tests interruption after actual INSERT.

```sh
git worktree add --detach ../cp-terra 59e5f2cb810e9092ebb37f5d9dcee99bfdb05382
(cd ../cp-terra/docs/judges/terra-correction && python3 -B verify-evidence.py)
# Optional isolated worker replay, only when the isolation probe passes:
(cd ../cp-terra/docs/judges/terra-correction && python3 -B verify-evidence.py --replay)
```

**Time and dependencies:** archive ~5–20 seconds; actual replay ~20–90 seconds. Python 3.11+ and SQLite; actual replay also needs Linux, Bubblewrap, prlimit and permitted namespaces. Do not bypass isolation if unavailable.

## 4. Omega SIGKILL and resume

[Post-capture recovery exhibit][omega]. The original independent supervisor killed an actual Omega process **after** the verified proposal/checkpoint was saved and **before** quality lookup. A new process resumed without repeating capture or requesting a model. It read real existing Sonar/GitHub evidence and recorded **REVIEW**, not merge approval. The packaged fresh replay kills and restarts real Omega processes but uses the archived observation offline. It is **not** recovery during an active model call or during the qualifying run.

```sh
git worktree add --detach ../cp-omega 293b6b3e8175e7f41f8282444a8fbedabbdc5e0e
(cd ../cp-omega/docs/judges/omega-terra-recovery && python3 -B verify-evidence.py)
(cd ../cp-omega/docs/judges/omega-terra-recovery && npm ci --ignore-scripts --no-audit --no-fund && python3 -B replay/verify-restart.py)
```

**Time and dependencies:** archive ~5–20 seconds; fresh process replay ~1–5 minutes including the first public npm install. Linux, Python 3, Node.js 22.18+, npm for the fresh replay. No model or Sonar calls in the fresh replay.

## 5. Exact Terra SonarCloud check

[Exact Terra source commit][terra-commit] · [Fixed check-run ID 155897612633][terra-check] · [SonarCloud dashboard][sonar]. GitHub recorded `completed/success` under App **12526** for `93eec8959b138e0bf636b2d41e2de6e770d1052a`. The Sonar gate had five passing conditions and zero new findings. The dashboard can change if reanalysis occurs; inspect the returned SHA and the pinned check. This result does not prove runtime correctness, mergeability, or qualification of Terra for the historical run.

```sh
curl -fsSL https://api.github.com/repos/adarshnegii/night-shift-crash-paradox/check-runs/155897612633 |
  jq -e '.id == 155897612633 and .app.id == 12526 and .head_sha == "93eec8959b138e0bf636b2d41e2de6e770d1052a" and .status == "completed" and .conclusion == "success"'
```

**Time and dependencies:** ~10–45 seconds; browser or curl and jq with public network. Anonymous API rate limits can apply; use the fixed browser check link if necessary.

## 6. Strict Sonar prototype

[Read-only prototype, archived observation and tests][strict]. Exact Sonar quality was **REVIEW**, but the proposed enforcement status was **pending → failure**: PR #4 was draft and its head was one ahead and two behind the then-current protected base. **28 synthetic tests** check missing, stale, ambiguous, pending, neutral, skipped and failed evidence among other cases. No status was posted; no new app or branch policy was deployed. An app-pinned positive-only companion and test-merge behavior still need an approved isolated deployment test. [GitHub documents why neutral/skipped is relevant][gh-checks].

```sh
git worktree add --detach ../cp-strict a19a7364580dd8265a1b8ea416ffb53d87a6da9e
(cd ../cp-strict/docs/judges/strict-sonar-prototype && sha256sum -c SHA256SUMS && python3 -B -m unittest -v)
# Optional live read-only query; today's result may differ:
(cd ../cp-strict/docs/judges/strict-sonar-prototype && python3 -B gate.py --pr 4 --sha 93eec8959b138e0bf636b2d41e2de6e770d1052a)
```

**Time and dependencies:** ~5–30 seconds offline; optional probe up to ~30 seconds in normal conditions, or HOLD. Python 3.11+; live reads need public network. This is not a merge veto.

## 7. Google ADK crossover

[Actual two-release, three-handler experiment][adk]. ADK **2.12.0** produced 10 callbacks for five jobs per lane: append-only kept 10 receipts; each guarded worker kept five. With Google's upstream fix in **2.14.0**, all three lanes observed five callbacks and kept five receipts. Neither guard prevents an SDK callback, and neither fixed ADK itself. This is downstream SQLite protection, not remote exactly-once behavior or a comparison of production throughput.

```sh
git worktree add --detach ../cp-adk 8bbf081f2c1f6c04b12a0a26ff06d46d4a87b7dd
(cd ../cp-adk/docs/judges/adk-terra-crossover && sha256sum -c SHA256SUMS && python3.12 -IB verify.py)
```

For live SDK rerun, follow the [pinned install and pair-replay commands][adk-repro]. **Time and dependencies:** archive ~5–30 seconds; live ~3–15 minutes including first public PyPI download. Linux and CPython 3.12; live replay uses two pinned virtual environments and needs no keys or calls to production services.

## 8. True after-INSERT / before-COMMIT SIGKILL

[Independent SQLite process-death test][sigkill]. A trusted adapter waited for the real INSERT to return while still uncommitted, then the supervisor confirmed an independent reader could not see the new row and sent actual SIGKILL. Both exact workers passed five trials each. Read-only SQLite reconnection observed no A until retry; identical retries committed one A, conflicting retries did not change A, and distinct B added a separate row. This closes the prior **test coverage gap**, not Terra's unchanged `--before` behavior. It is not a power-failure, arbitrary instruction or external-side-effect test.

```sh
git worktree add --detach ../cp-kill 53609e5d444efb9af8842d6a77244191992d203d
(cd ../cp-kill/docs/judges/after-insert-sigkill && sha256sum -c SHA256SUMS && python3 -IB verify.py)
(cd ../cp-kill/docs/judges/after-insert-sigkill && python3 -IB run_kill.py >/tmp/cp-sigkill-results.json && python3 -IB verify.py /tmp/cp-sigkill-results.json)
```

**Time and dependencies:** archive ~5–20 seconds; actual 10-kill fresh replay ~20 seconds–2 minutes. Linux, Python 3.12+ stdlib and SQLite. It kills only its own disposable workers.

## 9. Independent reproduction

[Immutable judge replay instructions][judge-replay] · [independent probe source][companion]. Run #1 and #2 first to create the two worktrees. Then from the frozen checkout, the independent probe recreates the original SQLite duplicate, tests the frozen repair, kills its own disposable Omega coordinator and verifies resume without repeating completed investigation. It selects existing workers; it is neither a new Tirion attempt nor the post-capture drill in #4. Treat the live [sponsor gate][terra-check] as a separate observation.

```sh
(cd ../cp-frozen && npm ci --ignore-scripts --no-fund --no-audit && npm test && node ../cp-run/docs/judges/companion/probe.mjs)
```

**Time and dependencies:** ~1–5 minutes including first install. POSIX Linux, Python 3.11+ with SQLite, Node.js 22.18+, npm and public registry for one-time setup. The targeted worker and archived evidence checks remain available offline afterward.

## 10. Integrated Omega reliability rehearsal

[Commit-pinned Option C exhibit](https://github.com/adarshnegii/night-shift-crash-paradox/tree/b8965657a3e059cdc79745ea2333a6b2a9da6ee1/docs/judges/option-c) · [Generated Morning Report](https://github.com/adarshnegii/night-shift-crash-paradox/blob/b8965657a3e059cdc79745ea2333a6b2a9da6ee1/docs/judges/option-c/rehearsal/Morning-Report.md). A fresh, short, no-model native Omega run completed independent SQLite verification, ten after-INSERT worker SIGKILLs, 120 retry invocations and both fresh ADK environments. It then survived a real coordinator SIGKILL without repeating seven completed stages; four preserved verification outputs are hash-bound to the witness. Resume read the **existing exact PR #4 Sonar analysis live** and produced **HUMAN REVIEW**. It is not a new analysis, a live repair, a merge approval, or part of the historical six-hour run. The integrated live Tirion path is untested and authorization-locked.

```sh
git worktree add --detach ../cp-option-c b8965657a3e059cdc79745ea2333a6b2a9da6ee1
(cd ../cp-option-c/docs/judges/option-c && sha256sum -c SHA256SUMS && python3 -IB verify-exhibit.py)
```

**Time and dependencies:** Offline proof in seconds with Linux and Python 3.12+; fresh execution measured about 35 seconds after setup, with Node.js 22.18+, npm, uv, pinned ADK environments and read-only HTTPS. Follow the [fresh commands](https://github.com/adarshnegii/night-shift-crash-paradox/blob/b8965657a3e059cdc79745ea2333a6b2a9da6ee1/docs/judges/option-c/README.md#reproduce). A transport outage correctly holds the run; it cannot promote historical results.

[overnight]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/7efbe8692ec8aac4361d69670d903eed357f40a0/runs/2026-12-18
[frozen]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1
[frozen-check]: https://github.com/adarshnegii/night-shift-crash-paradox/runs/154985070809
[terra]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/59e5f2cb810e9092ebb37f5d9dcee99bfdb05382/docs/judges/terra-correction
[omega]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/293b6b3e8175e7f41f8282444a8fbedabbdc5e0e/docs/judges/omega-terra-recovery
[terra-commit]: https://github.com/adarshnegii/night-shift-crash-paradox/commit/93eec8959b138e0bf636b2d41e2de6e770d1052a
[terra-check]: https://github.com/adarshnegii/night-shift-crash-paradox/runs/155897612633
[sonar]: https://sonarcloud.io/dashboard?id=adarshnegii_night-shift-crash-paradox&pullRequest=4
[strict]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/a19a7364580dd8265a1b8ea416ffb53d87a6da9e/docs/judges/strict-sonar-prototype
[adk]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/8bbf081f2c1f6c04b12a0a26ff06d46d4a87b7dd/docs/judges/adk-terra-crossover
[adk-repro]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/8bbf081f2c1f6c04b12a0a26ff06d46d4a87b7dd/docs/judges/adk-terra-crossover/README.md#reproduce
[sigkill]: https://github.com/adarshnegii/night-shift-crash-paradox/tree/53609e5d444efb9af8842d6a77244191992d203d/docs/judges/after-insert-sigkill
[judge-replay]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/README.md#2-reproduce-the-failure-repair-and-restart
[companion]: https://github.com/adarshnegii/night-shift-crash-paradox/blob/7efbe8692ec8aac4361d69670d903eed357f40a0/docs/judges/companion/probe.mjs
[gh-checks]: https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks
