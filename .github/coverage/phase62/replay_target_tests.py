"""Run the already-reviewed PR #10 tests against the clean measured main."""
import hashlib
from pathlib import Path
import runpy
import sys
import unittest

reviewed = Path(sys.argv[1]).resolve()
assert hashlib.sha256(reviewed.read_bytes()).hexdigest() == "63ce6eb7e48c2e315d63053c6c61359eece8b263160d9cdcacee7403892c0937"
scanner = Path.cwd() / ".github" / "sonar"
sys.path.insert(0, str(scanner))
tests = runpy.run_path(str(reviewed))
# Keep the reviewed methods unchanged; resolve their CLI entry point in measured main.
tests["TargetCLI"].invoke.__globals__["__file__"] = str(scanner / "test_target.py")
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(tests[name]) for name in ("Selection", "TargetCLI"))
raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
