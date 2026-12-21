"""Runs the companion window's JavaScript tests, when node is installed (only needed for development)."""
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_companion_javascript():
    r = subprocess.run(["node", "--test", str(HERE / "web" / "model.test.mjs")], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
