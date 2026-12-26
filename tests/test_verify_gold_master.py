"""The 12-gate harness must itself be green under the test suite
(blueprint law 5: completion is proven by execution, not prose)."""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_verify_gold_master_12_of_12():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "verify_gold_master.py"],
                       cwd=root, capture_output=True, text=True, timeout=600)
    out = r.stdout + r.stderr
    assert "COMPILE_FIRST_PARTY" in out, out[-2000:]
    assert "12/12 PASS" in out, out[-3000:]
    assert r.returncode == 0, out[-3000:]
