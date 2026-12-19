# Follow one effect across three boundaries

```mermaid
flowchart TD
  A["Commit A; exit before ACK"] --> B["Retry A; submit distinct job B"]
  B --> C["Read SQLite: two A receipts before repair, one after"]
  T["Tirion's guided edits"] --> F["Frozen worker d4d2b6c"]
  F --> R["Separate Omega restart drill"]
  R --> H["Resume at verify; missing gate returned HOLD"]
  F --> O["Unattended Omega workload"]
  O --> U["4,265 cases with receipts and saved checkpoints"]
  F --> G["Separate trusted draft-PR check"]
  G --> V["Independent postflight: human review"]
  U --> V
```

- **Worker → verifier.** A successful retry ACK alone is ambiguous. The verifier queries committed rows and checks exit codes, harmless replay and conflict refusal.
- **Coordinator → checkpoint.** A saved frontier and unchanged prior effect identify the next safe step. The [public replay](../../README.md#2-reproduce-the-failure-repair-and-restart) kills and resumes its own child, not a live service.
- **Quality check → decision.** An observed check must refer to the frozen SHA and the trusted Sonar application. A public gate and a persisted-effect test answer different questions. Inspect the [decision reader](../../sonar-gate.mjs) and [workflow](../../review-workflow.mjs).
- **Ledger → witness.** Timestamps, case counters, checkpoint counts, ordered receipt digest and resource samples are projected into a bounded public schema. [Verify the shift](../../runs/2026-12-18/README.md). Re-reading the same Sonar result before and after the shift is not two new analyses.

The separate [historical experiments](sponsor-chain.json) retain both success and HOLD. No box merges a change, and no line implies that a human-guided edit was autonomous.
