"""Release identity, old dashboard names and update-banner compatibility."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree

import pytest
from PIL import Image

from custom_components.clan_radar.page import LOGO, render_findmy_page, render_page

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/clan_radar"
CARD = (COMPONENT / "frontend/clan-radar.js").read_text(encoding="utf-8")
CANONICAL = "https://github.com/ClanRadar/Clan-Radar"


def _method(head: str) -> str:
    return head + CARD.split(f"\n    {head}", 1)[1].split("\n    }\n", 1)[0] + "\n    }\n"


def test_release_metadata_is_consistent():
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    init = (COMPONENT / "__init__.py").read_text()
    version = manifest["version"]
    card_version = re.search(r'CARD_VERSION = "([^"]+)"', init)[1]
    assert manifest["domain"] == "clan_radar"
    assert manifest["codeowners"] == ["@hurrell87"]
    assert manifest["documentation"] == CANONICAL
    assert manifest["issue_tracker"] == CANONICAL + "/issues"
    assert f"const CARD_VER = '{card_version}'" in CARD
    assert f"card v{card_version}" in CARD.splitlines()[0]
    assert f"const NEW_VERSION = '{version}'" in CARD
    assert (ROOT / "CHANGELOG.md").read_text().startswith(f"# Changelog\n\n## {version}\n")
    assert CANONICAL + "/releases" in CARD
    assert CANONICAL + "/issues" in CARD
    assert CANONICAL + "/blob/main/docs/remote-access.md" in (COMPONENT / "config_flow.py").read_text()


def test_no_link_goes_to_the_old_address():
    """The repository moved to the ClanRadar organization on Dec 31, 2026. Older CHANGELOG sections keep the old address."""
    old = "hurrell87" + "/clan-radar"                                         # in two pieces, or this file finds itself
    kinds = {".md", ".py", ".js", ".cjs", ".json", ".yml", ".yaml", ".html", ".txt"}
    files = [p for p in ROOT.iterdir() if p.name not in ("CHANGELOG.md", "AGENTS.md")]
    for folder in (".github", "custom_components", "docs", "tests"):
        files += (ROOT / folder).rglob("*")
    files = [p for p in files if p.is_file() and p.suffix in kinds]
    assert {"README.md", "pull_request_template.md", "manifest.json", "clan-radar.js", "troubleshooting.md",
            "test_release_ui.py"} <= {p.name for p in files}
    assert [str(p.relative_to(ROOT)) for p in files if old in p.read_text(encoding="utf-8").lower()] == []
    newest = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n## ")[1]
    assert CANONICAL in newest and old not in newest.lower()


def test_the_new_address_line_is_in_every_language():
    line = ("Clan Radar's page on GitHub has a new address. The links in here now go there, like Report a problem and Release "
            "notes on GitHub. You don't need to do anything.")
    assert line in CARD
    langs = sorted((COMPONENT / "frontend/i18n").glob("*.json"))
    assert len(langs) == 13
    for path in langs:
        words = json.loads(path.read_text(encoding="utf-8"))
        assert words.get(line) and words[line] != line, path.stem
        for button in ("Report a problem", "Release notes on GitHub"):
            assert words[button] in words[line], (path.stem, button)


@pytest.mark.parametrize("name,size", [("icon.png", 256), ("icon@2x.png", 512)])
def test_the_icon_is_the_radar_logo(name, size):
    """Home Assistant and HACS want these sizes. The old green pin stayed here after the logo changed."""
    with Image.open(COMPONENT / "brand" / name) as img:
        assert img.format == "PNG" and img.size == (size, size)
        icon = img.convert("RGBA")
    assert icon.getpixel((0, 0))[3] == 0                                      # rounded corners, see-through
    assert icon.getpixel((size // 2, size // 32)) == (11, 20, 37, 255)        # the logo's dark square
    assert icon.getpixel((size // 2, size // 2)) == (255, 255, 255, 255)      # the white dot in the middle


def test_the_setup_pages_show_the_radar_and_load_nothing():
    """These pages open without a sign-in, so the logo is drawn in the page and nothing comes from anywhere else."""
    ElementTree.fromstring(LOGO)                                              # every tag closed
    member = {"name": "Nana"}
    for page in (render_page(member, "owntracks:///config?inline=x", "iPhone"), render_page(None, None, "iPhone"),
                 render_findmy_page(member, "backup"), render_findmy_page(None, None)):
        assert page.count(LOGO) == 1 and "\N{ROUND PUSHPIN}" not in page
        assert not re.search(r"<(img|link|iframe|image|use)\b|\ssrc=|url\(|@import", page)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_old_title_and_renamed_update_entities():
    js = "const tr = s => s; class Card {\n_isAdmin() { return true; }\n" + _method("_title() {") + _method("_update_info() {") + """}
const c = new Card();
const titles = [undefined, 'Family Locator', 'Clan Radar', 'ClanRadar', 'Our family'].map(title => {
  c._config = {title}; return c._title();
});
const entity = (entity_id, title, friendly_name, state='on') => ({
  entity_id, state, attributes: {title, friendly_name, installed_version:'0.8.17', latest_version:'0.8.18'}
});
const samples = [
  entity('update.clan_radar_update', '', ''),
  entity('update.clan_radar_update', '', ''),
  entity('update.other', 'Clan Radar', ''),
  entity('update.other', '', 'ClanRadar update'),
  entity('sensor.clan_radar', '', ''),
  entity('update.unrelated_update', '', ''),
];
const updates = samples.map(s => {
  c._hass = {states: {'update.unrelated': entity('update.unrelated', 'Other', ''), [s.entity_id]:s}};
  return c._update_info().entity || null;
});
console.log(JSON.stringify({titles,updates}));"""
    result = json.loads(subprocess.check_output(["node", "-e", js], text=True, timeout=30))
    assert result["titles"] == ["Clan Radar", "Clan Radar", "Clan Radar", "ClanRadar", "Our family"]
    assert result["updates"] == [
        "update.clan_radar_update", "update.clan_radar_update", "update.other",
        "update.other", None, None,
    ]


@pytest.mark.parametrize("before,after", [("Family Locator", "Clan Radar"), ("Our family", "Our family")])
async def test_existing_entry_title_migrates_without_changing_data(hass, before, after):
    from homeassistant.setup import async_setup_component
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain="clan_radar", title=before, data={"public_url": "https://example.com"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.title == after
    assert entry.data == {"public_url": "https://example.com"}
