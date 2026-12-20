"""Credential-free projection of a separately verified exact target into report provenance."""
import json
import re
import sys

target=json.load(sys.stdin)
commit,run,attempt=sys.argv[1:]
if not (re.fullmatch("[0-9a-f]{40}",commit) and run.isdecimal() and attempt.isdecimal()):
    raise SystemExit("HOLD: invalid producer identity")
result=dict(source=target["head"],controller=commit,run=run,attempt=attempt)
if target["pr"]:
    result.update(pr=target["pr"],base=target["base"],branch=target["branch"])
print(json.dumps(result,sort_keys=True))
