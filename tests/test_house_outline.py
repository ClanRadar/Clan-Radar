"""Which house, by its building outline (addresses.py, 0.9.8.11).

The street below is made up. It is laid out like the one where this went wrong: address points sit at the curb, and the
point for the house next door (159) is closer to the phones than their own (151), so Clan Radar said 159. Coordinates
are millionths of a degree from the phones' spot.
"""

from __future__ import annotations

import gzip
import json

from custom_components.clan_radar import addresses as ad

from .test_addresses import XY, Web, at, book, house, pmtiles, tile

P = (41.500000, -101.000000)
STREETS = {"T": "MAPLE Lane", "W": "North BIRCH Drive", "G": "CEDAR Drive"}
POINTS = [
    [-545, -120, "145", "T"], [-312, -120, "147", "T"], [-90, -120, "151", "T"], [70, -120, "159", "T"],
    [316, -120, "165", "T"], [494, -120, "173", "T"], [704, -120, "181", "T"], [1000, -100, "183", "T"],
    [-620, -450, "132", "T"], [160, -450, "158", "T"], [300, -450, "164", "T"], [465, -450, "172", "T"],
    [680, -450, "180", "T"], [-560, 790, "649", "W"], [-450, 1040, "650", "W"], [-350, 790, "651", "W"],
    [-245, 1040, "652", "W"], [-140, 790, "653", "W"], [-20, 1040, "654", "W"], [20, 790, "655", "W"],
    [175, 1040, "656", "W"], [300, 790, "657", "W"], [410, 1040, "658", "W"], [520, 790, "659", "W"],
    [650, 1040, "660", "W"], [780, 790, "661", "W"], [-350, -1070, "770", "G"], [-160, -1100, "771", "G"],
    [-160, -1350, "739", "G"], [-350, -750, "800", "G"], [-160, -740, "801", "G"],
]
OUTLINES = [
    [-558, -10, -488, -10, -488, -40, -398, -40, -398, 95, -558, 95], [-355, -30, -191, -30, -191, 90, -355, 90],
    [10, -40, 10, 60, -146, 60, -146, -40], [55, -30, 219, -30, 219, 90, 55, 90],
    [262, -10, 332, -10, 332, -40, 422, -40, 422, 95, 262, 95], [465, -30, 629, -30, 629, 90, 465, 90],
    [672, -10, 742, -10, 742, -40, 832, -40, 832, 95, 672, 95],
    [-745, -630, -675, -630, -675, -650, -575, -650, -575, -520, -745, -520], [50, -650, 220, -650, 220, -530, 50, -530],
    [255, -630, 325, -630, 325, -650, 425, -650, 425, -520, 255, -520], [460, -650, 630, -650, 630, -530, 460, -530],
    [665, -630, 735, -630, 735, -650, 835, -650, 835, -520, 665, -520],
    [-675, 580, -605, 580, -605, 540, -525, 540, -525, 700, -675, 700], [-475, 560, -325, 560, -325, 690, -475, 690],
    [-265, 580, -195, 580, -195, 540, -115, 540, -115, 700, -265, 700], [-65, 560, 85, 560, 85, 690, -65, 690],
    [145, 580, 215, 580, 215, 540, 295, 540, 295, 700, 145, 700], [345, 560, 495, 560, 495, 690, 345, 690],
    [565, 580, 635, 580, 635, 540, 715, 540, 715, 700, 565, 700], [-320, 1160, -160, 1160, -160, 1300, -320, 1300],
    [-50, 1160, 110, 1160, 110, 1300, -50, 1300], [220, 1160, 380, 1160, 380, 1300, 220, 1300],
    [-590, -720, -430, -720, -430, -590, -590, -590], [-640, -1240, -520, -1240, -520, -1010, -640, -1010],
    [-40, -1250, 110, -1250, 110, -1040, -40, -1040], [-90, -790, 20, -790, 20, -560, -90, -560],
]
HOUSE_151 = OUTLINES.index([10, -40, 10, 60, -146, 60, -146, -40])


def spot(n: float, e: float) -> tuple[float, float]:
    return round(P[0] + n * 1e-6, 7), round(P[1] + e * 1e-6, 7)


AREA = {
    "v": ad.AREA_VER,
    "a": [[*spot(n, e), num, STREETS[s], "Demo Town", "US"] for n, e, num, s in POINTS],
    "h": [[list(spot(r[i], r[i + 1])) for i in range(0, len(r), 2)] for r in OUTLINES],
    "n": [], "s": [], "b": [], "t": [],
}


def where(lat: float, lon: float) -> str:
    return ad.look([AREA], lat, lon)["short"]


def centre(ring: list[list[float]]) -> tuple[float, float]:
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def test_people_in_151_show_151_not_159():
    assert where(*P) == "151 Maple Lane"                          # one phone's steady spot
    assert where(*spot(-19, -19)) == "151 Maple Lane"            # the other phone's, 3 m away
    assert ad.look([{**AREA, "h": []}], *P)["short"] == "159 Maple Lane"   # without outlines: what it said


def test_anywhere_in_151_or_just_outside_it():
    ring = AREA["h"][HOUSE_151]
    lats, lons = [p[0] for p in ring], [p[1] for p in ring]
    for la in (min(lats) + 0.000008, (min(lats) + max(lats)) / 2, max(lats) - 0.000008):
        for lo in (min(lons) + 0.000008, (min(lons) + max(lons)) / 2, max(lons) - 0.000008):
            assert where(la, lo) == "151 Maple Lane", (la, lo)
    assert where(*spot(-60, -75)) == "151 Maple Lane"              # 3 m out the front toward the street
    assert where(*spot(18, 0)) == "151 Maple Lane"                 # 1 m past the north wall, in the gap


def test_every_house_keeps_its_own_number():
    """Standing in the middle of each house on Maple Lane gives the number in front of it."""
    want = {"151": spot(-68, 10), "159": spot(137, 30), "147": spot(-273, 30), "165": spot(342, 40), "173": spot(547, 30),
            "181": spot(752, 40), "158": spot(135, -575), "164": spot(340, -590), "172": spot(545, -575),
            "180": spot(750, -590), "145": spot(-478, 40)}
    for num, s in want.items():
        assert where(*s) == f"{num} Maple Lane", num


def test_out_in_the_yard_goes_by_the_closest_address_as_before():
    assert ad._building_house(AREA["h"], AREA["a"], *spot(-60, 300)) is None   # back yard, far from any outline


def test_a_shed_is_not_a_house():
    shed = [list(at(0, 0)), list(at(0, 4)), list(at(4, 4)), list(at(4, 0))]
    assert ad._ring_m2(shed) < ad.HOUSE_M2
    assert ad.condense(None, None, *XY, tile(*XY, {"building": [({"id": "s"}, [*map(tuple, shed), tuple(shed[0])])]}))["h"] == []


def test_a_garage_by_the_street_doesnt_take_the_house_number():
    # One address at the curb; a garage stands between it and the house, so the point is nearest the garage.
    pts = [[*at(0, 0), "12", "Oak Street", "Demo Town", "US"], [*at(40, 0), "16", "Oak Street", "Demo Town", "US"]]
    garage = [list(at(-4, 3)), list(at(-4, 10)), list(at(4, 10)), list(at(4, 3))]
    home = [list(at(-6, 14)), list(at(-6, 26)), list(at(6, 26)), list(at(6, 14))]
    assert ad._building_house([garage, home], pts, *at(0, 20))[1][2] == "12"


def test_flats_in_one_building_get_the_nearest_flat():
    pts = [[*at(-5, 10), "1A", "Oak Street", "", "US"], [*at(5, 10), "1B", "Oak Street", "", "US"]]
    block = [list(at(-10, 5)), list(at(-10, 20)), list(at(10, 20)), list(at(10, 5))]
    assert ad._building_house([block], pts, *at(4, 12))[1][2] == "1B"


def _outlines_tile(rings):
    """A buildings tile. The test tile writer draws closed lines, which read the same as outlines."""
    return tile(*XY, {"building": [({"id": f"b{i}"}, [*r, r[0]]) for i, r in enumerate(rings)]})


class BuildingWeb(Web):
    def __init__(self, houses, outlines):
        super().__init__(houses)
        self.bfile = pmtiles({XY: _outlines_tile(outlines)})

    async def __call__(self, url, start, length):
        if url.endswith("/buildings.pmtiles"):
            self.asked.append((url, start, length))
            if self.down:
                raise OSError("no internet")
            return self.bfile[start:start + length]
        return await super().__call__(url, start, length)


# 16's address point is at the curb beside 12's house; both houses are set back from the street.
HOMES = [house("12", "OAK Street", at(-12, 0), postal_city="DEMO TOWN"), house("16", "OAK Street", at(8, 0), postal_city="DEMO TOWN")]
OUT = [[at(-8, 8), at(-8, 22), at(4, 22), at(4, 8)], [at(10, 8), at(10, 22), at(22, 22), at(22, 8)]]
IN_12 = at(3, 10)   # inside 12, but 11 m from 16's point and 18 m from its own


async def test_downloads_outlines_and_keeps_them(tmp_path):
    web = BuildingWeb(HOMES, OUT)
    b = book(tmp_path, web)
    assert (await b.find(*IN_12))["short"] == "12 Oak Street"
    assert any(u.endswith("/buildings.pmtiles") for u, *_ in web.asked)
    asked = " ".join(str(u) for u, *_ in web.asked)
    assert "40.0" not in asked and "80.0" not in asked             # still only the neighbourhood goes out
    b.close()
    web.down = True                                                # restart, no internet: kept
    assert (await book(tmp_path, web).find(*IN_12))["short"] == "12 Oak Street"


def _keep_old(b):
    """A neighbourhood as 0.9.8.10 kept it: no outlines, kept just now."""
    old = ad.condense(tile(*XY, {"address": HOMES}), None, *XY)
    old.pop("v"), old.pop("h")
    with b._lock:
        b._db().execute("INSERT INTO areas VALUES (?,?,?,?,?)", (*XY, 2_000_000_000, 2_000_000_000, gzip.compress(json.dumps(old).encode())))
        b._db().commit()


async def test_a_neighbourhood_kept_before_outlines_is_downloaded_again(tmp_path):
    web = BuildingWeb(HOMES, OUT)
    b = book(tmp_path, web)
    _keep_old(b)
    assert (await b.find(*IN_12))["short"] == "12 Oak Street"
    b.close()
    web.down = True
    assert (await book(tmp_path, web).find(*IN_12))["short"] == "12 Oak Street"   # the new one was kept


async def test_old_neighbourhood_still_answers_when_the_download_fails(tmp_path):
    web = BuildingWeb(HOMES, OUT)
    b = book(tmp_path, web)
    _keep_old(b)
    web.down = True
    assert (await b.find(*IN_12))["short"] == "16 Oak Street"      # what it said before: nothing lost


async def test_private_mode_uses_the_old_one_and_downloads_nothing(tmp_path):
    web = BuildingWeb(HOMES, OUT)
    b = book(tmp_path, web)
    _keep_old(b)
    assert (await b.find(*IN_12, download=False))["short"] == "16 Oak Street"
    assert web.asked == []


async def test_no_outlines_there_at_all(tmp_path):
    assert (await book(tmp_path, BuildingWeb(HOMES, [])).find(*IN_12))["short"] == "16 Oak Street"   # the closest point, as before


def test_the_card_forgets_addresses_saved_by_the_old_rule():
    from pathlib import Path
    js = (Path(__file__).parents[1] / "custom_components/clan_radar/frontend/clan-radar.js").read_text(encoding="utf-8")
    assert "k.startsWith('cr.geo2.')" in js                     # 159 was saved on the device under the old rule
    assert "const geoKey = (lat, lon) => GEO + (+lat).toFixed(5) + ',' + (+lon).toFixed(5);" in js   # 1 m, not 11 m
