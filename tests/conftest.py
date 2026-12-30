"""Keep every test away from the real data/ directory. Must run before djteacher is imported."""
import atexit
import os
import shutil
import tempfile
from pathlib import Path

# Tests must not depend on whichever lessons are in the package: an empty folder by default.
# (test_theory.py validates the real files by their explicit path.)
_no_lessons = tempfile.mkdtemp(prefix="djteacher-theory-")
os.environ["DJTEACHER_THEORY_DIR"] = _no_lessons
atexit.register(shutil.rmtree, _no_lessons, ignore_errors=True)

_PROJECT_DATA = Path(__file__).resolve().parents[1] / "data"
if Path(os.environ.get("DJTEACHER_DATA") or _PROJECT_DATA).resolve() == _PROJECT_DATA:
    os.environ["DJTEACHER_DATA"] = tempfile.mkdtemp(prefix="djteacher-tests-")
    atexit.register(shutil.rmtree, os.environ["DJTEACHER_DATA"], ignore_errors=True)
