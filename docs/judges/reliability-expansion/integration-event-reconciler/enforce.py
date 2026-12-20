#!/usr/bin/env python3
"""Expose the strict-local-gate receiver policy at the reconciler entry point."""
import hashlib
import sys
from pathlib import Path

_POLICY_SHA256 = "fe59fc9d0595dce2486d292f4c7b41a1d5a76be079ab20ccdc90c140e1514332"


def _verified_policy():
    path = Path(__file__).resolve().parent.parent / "strict-local-gate" / "enforce.py"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _POLICY_SHA256:
        raise ValueError("pinned receiver policy changed")
    return str(path), compile(raw, str(path), "exec")


try:
    # The policy locates and verifies its own sibling sponsor_gate.py via __file__.
    __file__, _policy = _verified_policy()
except (OSError, RuntimeError, ValueError):
    if __name__ != "__main__":
        raise
    print("HOLD: cannot verify pinned receiver policy", file=sys.stderr)
    raise SystemExit(1) from None

# Keep the policy's API and CLI in this module, using only the bytes verified above.
exec(_policy, globals())
