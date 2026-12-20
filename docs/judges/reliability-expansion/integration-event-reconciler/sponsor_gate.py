#!/usr/bin/env python3
"""Expose the reviewed strict-local-gate evaluator at the reconciler entry point."""
import hashlib
import json
from pathlib import Path

_GATE_SHA256 = "dc46ae44a4e3fe059630d3c00035d1eddeed8d28a84ea21812f1cb447ce13e10"


def _verified_evaluator():
    path = Path(__file__).resolve().parent.parent / "strict-local-gate" / "sponsor_gate.py"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _GATE_SHA256:
        raise ValueError("pinned sponsor evaluator changed")
    return compile(raw, str(path), "exec")


try:
    _evaluator = _verified_evaluator()
except (OSError, RuntimeError, ValueError):
    if __name__ != "__main__":
        raise
    print(json.dumps({"decision": "HOLD", "merge_authority": False, "status_write": False,
                      "reason": "cannot verify pinned sponsor evaluator"}, sort_keys=True, indent=2))
    raise SystemExit(2) from None

# Preserve the evaluator's public API and its own __main__ guard without reopening the file.
exec(_evaluator, globals())
