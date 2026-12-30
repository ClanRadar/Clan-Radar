"""Short walks (#238): leaving home and coming back can count as a trip. Off by default, and then nothing changes."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_short_walks():
    out = subprocess.run(["node", str(Path(__file__).parent / "short-walks.cjs")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
