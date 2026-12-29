"""circle_wire.py must read clan messages the same way the app's src/cloud/homes.ts does.

The examples in circle_messages.json are shared with the app's tests (tests/homes.test.ts).
Keep both copies of the file the same.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from custom_components.clan_radar import circle_wire

BOOK = json.loads((pathlib.Path(__file__).with_name("circle_messages.json")).read_text())
NOW = BOOK["now"]


@pytest.mark.parametrize("case", BOOK["home"], ids=lambda case: case["what"])
def test_home_message_matches_the_app(case: dict) -> None:
    assert circle_wire.read_home(case["message"], case["kind"], NOW) == case["read"]


@pytest.mark.parametrize("case", BOOK["loc"], ids=lambda case: case["what"])
def test_loc_message_matches_the_app(case: dict) -> None:
    assert circle_wire.read_loc(case["message"], case["kind"], NOW) == case["read"]


def test_home_people_limit_is_checked_before_reading() -> None:
    people = [{"id": f"clan_{i:012x}", "name": f"Person {i}"} for i in range(31)]
    got = circle_wire.read_home({"t": "home", "v": 1, "name": "Home", "people": people}, "ha", NOW)
    assert got is not None
    assert [p["rid"] for p in got["people"]] == [p["id"] for p in people[:30]]


def test_only_the_right_kind_can_speak() -> None:
    message = {"t": "home", "v": 1, "name": "Home", "people": []}
    assert circle_wire.read_home(message, "phone", NOW) is None
    assert circle_wire.read_loc({"t": "home", "pts": []}, "ha", NOW) is None
