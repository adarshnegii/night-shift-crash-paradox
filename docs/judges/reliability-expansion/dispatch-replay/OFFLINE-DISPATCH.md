# Does a coordinator retry an unanswered dispatch after restart?

This local drill starts the actual Omega workflow from the archived sprint
baseline at b322182. Its live Tirion launcher is not used. A new explicit
**offline** option routes only the first delegation to a local receiver. The
receiver is a fixed Python program, not an AI model; it accepts a token and does
not generate a repair. Its temporary SQLite ledger uses the existing reservation
code, **not** the user's actual ledger. No credentials or paid resources needed.

From the **supplementary exhibit root** in a clean trusted checkout, use Linux,
Node >=22.18, npm and Python 3.11+ with SQLite. Install the pinned dependency
(registry access needed once), then run the replay without any model service:

    cd dispatch-replay
    npm ci --ignore-scripts --no-audit --no-fund
    python3 -IB rehearse_dispatch.py "$(mktemp -d)/new-run"

The supervisor observes the receiver's independent durable acceptance. Before
the receiver is released or the coordinator records a verified answer, the
supervisor sends SIGKILL to the disposable coordinator. Two racing restarts
must hold, not run finished stages or dispatch again. The receiver is then
released and finishes. A third resume must still hold: an unverified test
response isn't a durably recorded Tirion proposal. The final report is JSON.
The witness records prior hashes, the shared operation ID, return code, and all
three decisions. The driver keeps the run directory for private inspection.

This improves on an in-process test marker: the independent receiver is alive
across coordinator termination and provides durable acceptance evidence.
It does not show provider acceptance, active model inference, provider
cancellation, exactly-once provider billing/processing, successful resumption
of inference, or machine/power loss. A launched Tirion process or local
reservation alone cannot prove provider-side inference. To test the live case
honestly, use a genuinely eligible, independently reproduced new defect and
an authenticated provider/Tirion event with documented semantics (e.g. observed
model response underway); do not expose response reasoning, tokens or secrets.
If no reliable boundary is visible, describe it as an outstanding request.
Never redispatch solely because the response receipt is missing.

This evidence subset intentionally omits the live launcher and account
preflight. Start directly from this directory, install the locked dependency,
and run `python3 -IB rehearse_dispatch.py "$(mktemp -d)/new-run"`.
This is a fresh replay; private historical checkpoint hashes are not used.
