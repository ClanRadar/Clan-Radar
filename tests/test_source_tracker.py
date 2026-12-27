"""Source names the tracker when someone has more than one, like two Tiles (#215)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FRONTEND = Path(__file__).parents[1] / "custom_components/clan_radar/frontend"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_source_names_the_tracker_in_use():
    out = subprocess.run(["node", str(Path(__file__).parent / "source-tracker.cjs")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_what_to_do_is_in_the_card_in_every_language():
    js = (FRONTEND / "clan-radar.js").read_text(encoding="utf-8")
    fixed = re.search(r"\['0\.9\.8\.20', \[(.*?)\]\],", js, re.S).group(1)
    texts = [json.loads(f'"{t}"') for t in re.findall(r"'([^']+)'", fixed)]
    assert len(texts) == 3 and "Settings \u2192 People" in texts[1]
    for f in (FRONTEND / "i18n").glob("*.json"):
        words = json.loads(f.read_text(encoding="utf-8"))
        for t in texts:
            assert words.get(t, t) != t, f"{f.stem}: {t}"
            assert "House keys" not in t or "House keys" in words[t], f.stem


def test_the_name_once_fix_is_in_the_card_in_every_language():
    js = (FRONTEND / "clan-radar.js").read_text(encoding="utf-8")
    text = json.loads('"' + re.search(r"\['0\.9\.8\.21', \['([^']+)'\]\],", js).group(1) + '"')
    for f in (FRONTEND / "i18n").glob("*.json"):
        assert json.loads(f.read_text(encoding="utf-8")).get(text, text) != text, f.stem
