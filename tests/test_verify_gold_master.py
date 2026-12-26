"""The gate harness must itself be fully green under the test suite
(blueprint law 5: completion is proven by execution, not prose).
12 blueprint gates + GATE_13 real headless boot = 13/13 PASS."""

import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_verify_gold_master_all_gates():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "verify_gold_master.py"],
                       cwd=root, capture_output=True, text=True, timeout=900)
    out = r.stdout + r.stderr
    assert "COMPILE_FIRST_PARTY" in out, out[-2000:]
    assert "GATE_13_HEADLESS_BOOT" in out, out[-3000:]
    m = re.search(r"(\d+)/(\d+) PASS", out)
    assert m and m.group(1) == m.group(2) and int(m.group(1)) >= 13, out[-3000:]
    assert r.returncode == 0, out[-3000:]
