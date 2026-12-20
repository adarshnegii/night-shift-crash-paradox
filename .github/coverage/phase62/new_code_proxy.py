"""Git-blame proxy for Sonar's unchanged new-code period; not a Sonar result."""
import datetime
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

CUTOFF = "2026-12-17T19:53:53+00:00"
cutoff = int(datetime.datetime.fromisoformat(CUTOFF).timestamp())
reports = Path(sys.argv[1])
revision = sys.argv[2]
assert re.fullmatch(r"[0-9a-f]{40}", revision)
assert subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == revision

rows = {}
def cell(path, number):
    p = Path(path)
    assert not p.is_absolute() and ".." not in p.parts
    return rows.setdefault(path, {}).setdefault(int(number), [None, 0, 0])

for cls in ET.parse(reports / "coverage.xml").findall(".//class"):
    for line in cls.findall("./lines/line"):
        attrs = line.attrib
        row = cell(cls.attrib["filename"], attrs["number"])
        row[0] = int(attrs["hits"]) > 0
        if match := re.search(r"\((\d+)/(\d+)\)", attrs.get("condition-coverage", "")):
            row[1:] = list(map(int, match.groups()))

source = None
for record in (reports / "lcov.info").read_text().splitlines():
    if record.startswith("SF:"):
        source = record[3:]
    elif record == "end_of_record":
        source = None
    elif record.startswith("DA:"):
        number, hits, *_ = record[3:].split(",")
        cell(source, number)[0] = int(hits) > 0
    elif record.startswith("BRDA:"):
        number, _, _, hits = record[5:].split(",")
        row = cell(source, number)
        row[1] += hits not in ("-", "0")
        row[2] += 1

sums = [0, 0, 0, 0]
files = {}
for source, records in sorted(rows.items()):
    blame = subprocess.check_output(["git", "blame", "--line-porcelain", revision, "--", source], text=True)
    dates = {}
    index = None
    for entry in blame.splitlines():
        if match := re.match(r"^[0-9a-f]{40} +\d+ +(\d+)", entry):
            index = int(match[1])
        elif entry.startswith("committer-time "):
            dates[index] = int(entry.split()[1])
    selected = {i: r for i, r in records.items() if dates[i] >= cutoff}
    hits, lines, branches, outcomes = counts = [
        sum(r[0] is True for r in selected.values()),
        sum(r[0] is not None for r in selected.values()),
        sum(r[1] for r in selected.values()),
        sum(r[2] for r in selected.values()),
    ]
    sums = [a + b for a, b in zip(sums, counts)]
    if selected:
        files[source] = dict(coveredLines=hits, executableLines=lines, coveredOutcomes=branches, conditionOutcomes=outcomes,
            uncoveredLines=[i for i, r in sorted(selected.items()) if r[0] is False],
            incompleteConditions={i: r[1:] for i, r in sorted(selected.items()) if r[1] < r[2]})

hits, lines, branches, outcomes = sums
denom = lines + outcomes
numer = hits + branches
print(json.dumps(dict(method="Git blame + exact Cobertura/LCOV; not Sonar analysis", source=revision,
    newCodeCutoff=CUTOFF, coveredLines=hits, executableLines=lines, coveredOutcomes=branches,
    conditionOutcomes=outcomes, combined=numer, denominator=denom, percent=100*numer/denom,
    extraToMeet={p:max(0,math.ceil(int(p)*denom/100)-numer) for p in ("80","85","90")}, files=files), indent=2))
