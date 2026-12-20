"""Report source identity, mapped coverage and unmeasured files; do not synthesize coverage."""
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from xml.etree import ElementTree

out = Path(sys.argv[1])
revision = sys.argv[2]
def git(*args):
    return subprocess.check_output(["git", *args], text=True, timeout=10).strip()

assert re.fullmatch(r"[a-f0-9]{40}", revision) and git("rev-parse", "HEAD") == revision
paths = set(git("ls-files", "-z").rstrip("\0").split("\0"))
def source(name, ext):
    return any(name.endswith(x) for x in ext) and not (
        PurePosixPath(name).name.startswith("test_") or name.endswith((".test.mjs", ".test.js")))
py = {name for name in paths if source(name, (".py",))}
js = {name for name in paths if source(name, (".mjs", ".js", ".cjs"))}
def checked(name, expected, seen):
    if name not in expected or name in seen:
        raise ValueError(f"invalid or duplicate report path: {name}")
    seen.add(name)

xml = ElementTree.parse(out / "coverage.xml").getroot()
xp = set()
for el in xml.findall(".//class"):
    checked(el.attrib["filename"], py, xp)
lcov = (out / "lcov.info").read_text()
jp = set()
for name in re.findall(r"^SF:(.+)$", lcov, re.M):
    checked(name, js, jp)
def sumrows(key):
    return sum(int(val) for val in re.findall("^" + key + r":([0-9]+)$", lcov, re.M))
if not xp or not jp or sumrows("LF") <= 0 or int(xml.attrib["lines-valid"]) <= 0:
    raise ValueError("missing or empty language measurement")
print(json.dumps({
    "revision": revision, "tree": git("rev-parse", "HEAD^{tree}"),
    "scope": "local producer reports, not SonarCloud coverage",
    "python": {"lines_hit": int(xml.attrib["lines-covered"]), "lines_found": int(xml.attrib["lines-valid"]),
               "branches_hit": int(xml.attrib["branches-covered"]), "branches_found": int(xml.attrib["branches-valid"]),
               "mapped": sorted(xp), "unmapped": sorted(py-xp)},
    "javascript": {"lines_hit": sumrows("LH"), "lines_found": sumrows("LF"),
                   "branches_hit": sumrows("BRH"), "branches_found": sumrows("BRF"),
                   "mapped": sorted(jp), "unmapped": sorted(js-jp)}
}, indent=2))
