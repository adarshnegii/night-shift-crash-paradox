# One commit, one observation: local GitHub event reconciler

Should a late green check erase a newer failure? No. This runnable adapter serializes evidence for one repository and protected branch using SQLite. It is a local, no-write **status planner**, not a hosted check, webhook service, installed App or merge broker. It never gives merge permission. No network is used in the tests; the optional CLI quality refresh only reads public endpoints using the pinned sponsor evaluator. No SDK packages or API keys are needed. Requires Python 3.11+, Git only for the separate local receiver.

## Reproduce

    python3 -B -m unittest -v

The eight tests exercise both the real CLI and the decision boundary with explicitly synthetic sponsor observations, including duplicate event after SQLite reopening, change of base during a read, conflicting delivery ID, owner/PR revision/freshness mismatches, expired observations, merge-group HOLD, and an earlier positive answer arriving after a later HOLD. The last case runs nested refreshes against the same generation to force that ordering deterministically. It does not claim to measure network latency or GitHub enforcement.

## Boundaries

1. A trusted operator or future authenticated webhook ingress must supply GitHub event name, canonical delivery UUID and event body. Events are hints, never evidence of quality. The CLI **does not authenticate** an incoming webhook, does not consult credentials, and must not be exposed as an HTTP endpoint. A rejected malformed event rejects that input; it does not revoke every previously recorded observation. A successful plan expires after 30 seconds and is not transferable to another SHA.
2. For an open, non-draft PR targeting main in the configured repository, an event binds PR number, base SHA, and head SHA. Every accepted material hint first invalidates older decisions. A main push and queue event disarm the lane entirely; a new eligible PR event is required. The prototype holds a **single** active lane, not a concurrent multi-PR installation.
3. Delivery UUIDs and payload digests are durable; identical deliveries are idempotent. Each quality refresh records its own monotonically increasing ticket and resets the decision to HOLD **before** contacting the sponsor. An interrupted read leaves HOLD. A stale completion cannot restore a prior positive across a new event or a newer refresh on the same event.
4. The pinned published evaluator independently rereads current PR, current protected base, compare data, newest trusted Sonar app-12526 check, and actual Sonar conditions twice. The planner additionally requires clean mergeability and matching base, PR and head, plus freshtime bounds. A valid result is only PR_HEAD_QUALITY_REVIEW_ONLY. The three fixed output properties remoteWrites, deployableStatus and mergeAllowed are always false. Exit zero from quality/show means head-quality observation only; do **not** wrap the CLI as a required CI check. Generic event or read errors produce HOLD.
5. Test data is synthetic. Pinning an observed service does not attest generation by Tirion. To enforce the full sponsor tier, an independent controller must separately bind Tirion proposal attribution and independent verifier receipts to the same exact SHA as the gate. Do not count this adapter itself as Tirion-generated target repair code.

## Which branch updates are covered?

| Path | Object actually tested / authority |
|---|---|
| Disposable local exact fast-forward | The **separate local pre-receive** receiver compares the precise old/new ref and can refuse that update. This is the only demonstrated ref enforcement. |
| Hosted PR head | Fresh read can support a quality observation for that head only. Not authorization for any final landed commit. |
| Hosted merge-commit, squash, rebase | A different SHA may be generated. The planner never promotes this PR-head proof to the synthesized final commit, even if a tree is identical. |
| GitHub test merge / merge queue | Independent Sonar on the exact generated merge object is not implemented. merge_group always HOLD. |
| Direct protected push, merge by UI/API/bot, admin/bypass, auto-merge | No source of production authority here. These depend on verified settings + real GitHub enforcement, not this planner. |

## Before a production experiment (not authorized or performed)

Validate design in a separately authorized sandbox first. Run the receiver outside candidate ownership; use official authenticated webhook ingress, a repository/installation allowlist, durable bounded per-PR queues, and only a dedicated identity pinned by required check name **and** integration ID. Do not use the candidate's workflow or token to author its own verdict. Establish supported merge path and ensure that exact integration target gets actual Sonar analysis. Handle queue events, redelivery, service outages, events missed between observation and merge, verifier/proposal linkage and crash-safe status publication. Recheck protected base, head, and exact target before any real status write. Current output deliberately lacks a production write capability. Re-read actual rules, required check identity and allowed merge methods before installation; demonstrate native GitHub block/pass and rollback before enabling for main. Production installation, settings changes and any publication all require separate approval. Do not silently roll back the existing sponsor requirement.

[GitHub required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) • [GitHub merge-group events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#merge_group) • [Official Night Shift rubric](https://www.wemakedevs.org/hackathons/nightshift#judging).

The reconciler uses the adjacent strict-local-gate copy of the byte-pinned evaluator from the published P3 exhibit, commit a19a7364580dd8265a1b8ea416ffb53d87a6da9e. The local sponsor_gate.py and enforce.py entry points are compatibility wrappers that verify the canonical source before loading it. Run the examples with both exhibit directories present. This planner does not call the receiver allow path or publish its outputs.
