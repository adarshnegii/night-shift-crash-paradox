# Crash Paradox | Engineering evidence

[PR #7](https://github.com/adarshnegii/night-shift-crash-paradox/pull/7) passed after two checks initially failed, duplication and security. The original six-hour run and the subsequent repairs are separate records. The team prepared these summaries from local observations and public checks.

[Reproduce the expanded coverage measurement](coverage/README.md) · [Inspect Sonar results](sonar-progression.json) · [Review the rejected proposals](rejections.json)

## What each episode proves

1. **The original six hours.** Frozen worker `d4d2b6c`; 4,265 checks, 23,458 jobs with exactly 23,458 receipts, 24 active 15-minute windows and 21,600.689 seconds. [Exact original run and ledger verifier](https://github.com/adarshnegii/night-shift-crash-paradox/tree/7efbe8692ec8aac4361d69670d903eed357f40a0/runs/2026-12-18). This was not a live model repair run.
2. **The later Sonar-guided engineering sprint.** [Original red check](https://github.com/adarshnegii/night-shift-crash-paradox/runs/156052820702) → [exact green draft check](https://github.com/adarshnegii/night-shift-crash-paradox/runs/156131294166). New-code duplication fell **55.4% → 1.3%**; new-code security rating **D → A** with **zero remaining vulnerabilities**, and **one** nonblocking maintainability warning. No thresholds, production settings or merge permissions changed. [Public exact commit and diff](https://github.com/adarshnegii/night-shift-crash-paradox/commit/38779db500b03f9f1b0ff6b8b32ba73db147e503). [Main passes separately](https://github.com/adarshnegii/night-shift-crash-paradox/runs/155943415555).
3. **Actual delegation and regression prevention.** Omega handed off the later correction to Tirion Build. The archived local result reports GPT‑6.3 Astra with XHigh requested, three completed model steps, and two tool calls. An independently observed source edit matches the exact public file SHA-256. The prior proposal regressed ordinary initialization: a preexisting empty WAL database failed to create its two tables. Both attempts and the later optional rejected cleanup are distinguished. The native Build receipt, application authority and verifier are distinct; the exported receipt projection is not a provider signature.
4. **Actual recovery, separate from inference and qualification.** A 21.728-second guarded laptop run killed the Omega coordinator with SIGKILL during independent verification. Its child completed, the resumed coordinator adopted the same receipt, and three earlier stage receipts stayed unchanged. The same rehearsal read the genuine trusted PR #7 quality result and ended **HUMAN REVIEW**. Earlier SQLite pressure/interruption controls used exact archived workers, not PR #7. Model calls: zero. The [public Option C restart instructions](https://github.com/adarshnegii/night-shift-crash-paradox/blob/b8965657a3e059cdc79745ea2333a6b2a9da6ee1/docs/judges/option-c/README.md#reproduce) exercise the restart mechanism separately; do not claim they regenerate these exact observations or correspond to PR #7.
5. **Coverage.** Included XML/LCOV are actual earlier local measurements on three named exact-PR sources. Python parent scope: 218/317 statements, 42/62 branches; Node: 148/176 lines, 37/53 branches. No child measurement in this earlier package. These are neither whole-project nor Sonar new-code metrics. Automatic analysis did not import them. The [expanded coverage run](coverage/README.md) includes six Python files and the Node module.
6. **Public keyless replay.** The separate frozen-worker exercise in `public-keyless-replay.json` rejected the original duplicate result (A=2, B=1), verified the existing repaired behavior (A=1, B=1), and rejected a two-attempt baseline-only control. An owned coordinator stopped at the saved `verify` frontier; restart completed it after the already-recorded `investigate` stage while keeping the same evidence identity. This does not establish a new live repair, the native PR #7 rehearsal, or an additional qualifying run.

## Judge reproduction, no model or sign-in required

From this directory, check the original evidence files and the separate coverage manifest with `(cd coverage && sha256sum -c SHA256SUMS)`. Then run `sha256sum -c SHA256SUMS && python3 -B verify.py`. It checks the packaged statements, exact references, manifests and result consistency. The bundle is not a signature; check the pinned public evidence independently. No nonstandard dependencies. Then compare bytes against two signed-out checkouts in Bash:

```bash
repo=https://github.com/adarshnegii/night-shift-crash-paradox.git
scratch=$(mktemp -d)
git clone --branch evidence/verified-night-shift --single-branch "$repo" "$scratch/original"
git -C "$scratch/original" checkout --detach 7efbe8692ec8aac4361d69670d903eed357f40a0
(cd "$scratch/original" && sha256sum -c EVIDENCE-SHA256SUMS && python3 -B runs/2026-12-18/verify.py)
git clone --no-checkout "$repo" "$scratch/pr7"
git -C "$scratch/pr7" fetch --no-tags origin refs/pull/7/head
git -C "$scratch/pr7" checkout --detach 38779db500b03f9f1b0ff6b8b32ba73db147e503
python3 -B verify.py --original "$scratch/original" --pr7 "$scratch/pr7"
```

Allow a few minutes for network and downloads. If the exact commit is no longer in ref history, do not substitute a different head. All GitHub check links are pinned to check IDs; a downloaded copy cannot prove current status. [Public project and evidence index](https://github.com/adarshnegii/night-shift-crash-paradox/blob/2fff0157df4c51bc3ede98e5206e0838017b9ea3/docs/judges/evidence-index.md) has the ordinary original-defect reproduction, historical correction, and standalone recovery options. Do not execute commands from unreviewed forks. Passing local or Sonar checks does not mean a change was merged or demonstrate a production positive-only merge veto.

