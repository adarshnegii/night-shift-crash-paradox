# Crash Paradox integrated reliability prototype (private review)

An actual **Omega Core 1.5.0** graph performs eight SQLite assertions on known compatible workers, selects the optional post-INSERT and ADK checks, binds stage receipts to its plan, checkpoints each frontier, reads the exact registered GitHub/SonarCloud gate, and writes an actionable Morning Report. It uses no model, sends no status, and does not approve merges. Each run uses disposable worker databases, not the original ledger.

## Reproduce

Use Linux, Node 22.18+ and Python 3.12+ with SQLite. At this repository's root (or the extracted review's `source/`), run `npm ci --ignore-scripts --no-audit --no-fund` for the pinned, integrity-locked SDK. Then from `experiments/optionc/`:

    node --test handoff.test.mjs
    node workflow.mjs start terra "$PWD/rehearsal-terra"
    python3 -B rehearse_restart.py "$PWD/rehearsal-resume"
    node workflow.mjs start original "$PWD/rehearsal-locked"
    node workflow.mjs start original "$PWD/rehearsal-archive" --historical-replay

For fresh expanded verification, build the two CPython 3.12 virtual environments as described under `evidence/adk/README.md`, placing them at `OPTIONC_ADK_ROOT/2.12.0` and `OPTIONC_ADK_ROOT/2.14.0`. Then add `--expanded` to a new run and set the absolute `OPTIONC_ADK_ROOT`. This executes the actual existing after-INSERT SIGKILL harness on the two exact workers and the actual two-release ADK comparison. Without the pinned environments an expanded run verifies the archive only and cannot earn fresh review. Use new run directories. Set `OPTIONC_PYTHON` to an absolute compatible Python binary if needed. The workflow's public HTTPS Sonar probe may HOLD when a service is unavailable or evidence is ambiguous. Any historical gate is labelled and cannot promote a HOLD. Optional `--github-readonly-gh` uses the existing CLI session for the fixed GETs only.

## Working scope and limits

Profiles identify bundled, pinned local SQLite sources. The original worker uses a job-ID-only schema and `--crash`, while both guarded workers use explicit payloads and `--before/--after`. This is not a sandbox or an arbitrary repository runner. The interruption adapter intentionally intercepts the returned INSERT in owned disposable test processes; it is not power-loss durability. ADK guards the receipt effect; the upstream SDK may still call twice. A real coordinator SIGKILL drill is separate from transaction interruption. An in-progress intent without a verified receipt fails closed; no ambiguous external work repeats.

The bounded legacy Tirion launcher is represented by a typed, digest-checked input handoff. **Live dispatch is structurally absent**, not a command users can enable in this review. It is a separate adapter tied to the historical source and existing reservation rules. Only the explicit replay flag can admit the previous genuine public response, and only after independently reproducing the original duplicate and matching the earlier rejection. Archive validation confirms the historical 36 labels; the fresh vertical slice executes its own eight assertions plus, when selected, the P5 and ADK suites. It does not claim a fresh replica of the archived 36-label sandbox run.

The exact Sonar profile currently belongs only to Terra PR #4. The gate can authorize human review even if branch eligibility remains blocked; no automatic merge, new analysis, production settings, overnight qualification or public deployment is included. Resource checks are boundary observations (≥1 GiB available host RAM and ≥1 GiB free output disk) plus subprocess time limits, not an independently enforced whole-process-tree memory budget or six-hour stability proof.

### Completion build: isolated expanded rehearsal
Use Node 22.18+ and CPython 3.12 on Linux. Install Omega from the locked root package
with `npm ci --ignore-scripts --no-audit --no-fund`. Use two fresh dependency environments:
```sh
for v in 2.12.0 2.14.0; do
  uv venv --python 3.12 "$PWD/adk-envs/$v"
  uv pip sync --python "$PWD/adk-envs/$v/bin/python" "evidence/adk/requirements-$v.txt"
done
OPTIONC_ADK_ROOT="$PWD/adk-envs" python3 -B rehearse_restart.py /absolute/new/run --expanded
```
Run the setup and harness from `experiments/optionc`. Add `--github-readonly-gh`
only on a computer already signed in to GitHub CLI; it makes fixed read-only GETs,
not status writes. Anonymous shared API quotas may produce HOLD. Sonar's policy
remains byte-pinned and requires both consistent snapshots. A diagnosed outage is
not proof of failed analysis; historical success can never clear a fresh HOLD.
The restart witness binds all four expanded evidence artifacts and verifies that
seven completed stages, including ADK and worker interruption, began exactly once.

Resource numbers are sampled Linux process-group RSS (shared pages may be counted
more than once); they are not whole-host peak consumption. The supervisor limits
ordinary subprocess groups to 512 MiB/96 processes, 1 GiB available RAM and 1 GiB
free disk. Sampling can miss short spikes, and descendants that start an independent
session can escape the sampled group. Only run exact reviewed fixtures; this is not
an untrusted-code sandbox. The live bridge refuses to launch unless the operator's
user systemd manager is available to enforce a separate 768 MiB/128-task cgroup,
and the native launcher independently requires its sandbox and checks the host floor.

### Native repair path (not authorized or executed in this review)
The default workflow cannot call a model. The optional operator route delegates to
the existing audited, separately installed native Correction package (its manifest
and every listed file are pinned), not a new reservation implementation. It uses
the genuine first-run private directory, the official Tirion binary, the original
Terra Medium OAuth profile, the existing persistent ledger, and the native 36-check
sandboxed verifier. The native subworkflow stages actual rejection feedback and
stops at success, ambiguity or the existing bound. Missing prerequisites are HOLD.
An operator must pass an explicit flag and supply a short-lived, scoped, private
approval file; once consumed it cannot start a second session. A stage intent is
saved before dispatch; an interrupted dispatch is not eligible for auto-replay.
The known defect already has historical correction evidence; this is not approval
to refill or replay its budget. The transport remains untested in this build.
A novel accepted source cannot reuse PR #4: it stays behavior-verified/HOLD until
its independently tested bytes have a separately approved, fresh exact-revision
quality observation. No automatic commit, publish or merge is implemented.

Supported profiles are the exact pinned original, Terra and frozen public workers.
Only Terra has a registered strict Sonar identity (PR #4, this SHA and this check).
Do not test arbitrary repositories or execute unreviewed code using this runner.
