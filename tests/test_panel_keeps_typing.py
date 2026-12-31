"""What is typed or picked in the side panel stays when it's redrawn, and so does the tap that leaves a box."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_panel_keeps_typing():
    out = subprocess.run(["node", str(Path(__file__).parent / "panel-keeps-typing.cjs")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
