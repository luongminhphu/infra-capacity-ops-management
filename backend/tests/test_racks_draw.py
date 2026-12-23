"""Rack drawings: sprite file ↔ generator, plates of every type, labels taken from calc.elevation, drawing type of a device."""
import datetime as dt
import importlib.util
import re
from pathlib import Path

import pytest

from app import dc_assets
from app.racks import calc, draw
from app.racks.text import DEFAULT_FACE, DRAW_AS, KIND_TEXT
from app.report_rack_elevation import rack_page

NOW = dt.datetime(2026, 12, 23, 9)
LONG = "hcm-prod-very-long-hostname-for-core-banking-cluster-node-01.internal.example.vn"


def _gen():
    spec = importlib.util.spec_from_file_location("gen_device_sprite", Path(__file__).resolve().parents[1] / "scripts" / "gen_device_sprite.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _dev(i, name, start, height, kind="server", face="full", **kw):
    return {"id": i, "uid": f"a{i}", "name": name, "rackId": 1, "face": face, "uStart": start, "uHeight": height, "qty": 1, "removed": False,
            "category": "server", "brand": None, "model": None, "declaredW": 100, "weightKg": None, "draw": kind, **kw}


def _rack(devices, u=42, held=(), name="RK"):
    return calc.analyze_rack({"id": 1, "name": name, "location": None, "place": "DC", "uCount": u, "powerKw": 5, "warnPct": 80}, devices, NOW, held, NOW.date())


def test_sprite_is_the_generator_output_and_only_symbols():
    text = (draw.IMG / "devices.svg").read_text(encoding="utf-8")
    assert text == _gen().sprite(), "run python scripts/gen_device_sprite.py"
    assert re.sub(r"<symbol .*?</symbol>", "", text, flags=re.S).split() == ['<svg', 'xmlns="http://www.w3.org/2000/svg">', '</svg>']
    assert "class=" not in text and "href" not in text
    for t in draw.TYPES:
        assert (draw.IMG / f"ic-{t}.png").read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("kind", [*draw.TYPES, *KIND_TEXT, "unknown"])
def test_plates_cover_every_height_and_exist(kind):
    for span in range(1, 13):
        for rear in (False, True):
            t = draw.tiles(kind, span, rear)
            assert sum(k for _, k in t) == span and all(p in draw.symbols() for p, _ in t)
    assert "<svg" in draw.icon(kind)


def test_tall_devices_use_one_plate_of_their_height():
    assert draw.tiles("server", 4) == [("f-server-4", 4)] and draw.tiles("storage", 5) == [("f-storage-5", 5)] and draw.tiles("network", 6) == [("f-network-6", 6)]
    assert [k for _, k in draw.tiles("server", 7)] == [4, 2, 1] and [k for _, k in draw.tiles("server", 10)] == [4, 4, 2]      # no such plate: stacked
    assert draw.tiles("router", 4) == [("f-router-2", 2)] * 2                # no 4 U plate: stacked 2 U
    assert draw.tiles("server", 4, True) == [("f-rear-4", 4)] and draw.tiles("firewall", 4, True) == [("f-rear_net-4", 4)]
    assert draw.tiles("server", 6, True) == [("f-rear-6", 6)] and [k for _, k in draw.tiles("router", 5)] == [2, 2, 1]
    assert draw.tiles("network", 2, True) == [("f-rear_net-1", 1)] * 2


def test_disk_shelf_is_drawn_like_a_storage_device_with_its_power():
    r = _rack([{**_dev(1, "SHELF", 1, 4), "uid": "i1", "itemId": 1, "passive": True, "kind": "disk_shelf", "draw": "storage", "declaredW": 450}])
    els = [calc.elevation(r, f) for f in ("front", "rear")]
    top = els[0]["rows"][-4]["block"]
    assert (top["kind"], top["span"]) == ("device", 4)                         # Excel colours and merges by this
    html, _ = draw.rack_faces(r, els, 210)
    assert draw.symbols()["f-storage-4"] in html and draw.symbols()["f-rear-4"] in html and "450 W" in html


def test_a_passive_item_with_watts_keeps_its_own_look():
    from openpyxl import Workbook
    from app import excel_dc_catalog
    r = _rack([{**_dev(k, f"item-{kind}", k, 1), "uid": f"i{k}", "itemId": k, "passive": True, "kind": kind, "draw": DRAW_AS.get(kind, kind), "declaredW": 60,
                 "face": "front" if kind == "blank" else "full"}
               for k, kind in enumerate(KIND_TEXT, 1)])
    els = [calc.elevation(r, f) for f in ("front", "rear")]
    kinds = {b["name"]: b["kind"] for row in els[0]["rows"] if (b := row["block"])}
    assert kinds["item-patch_panel"] == "passive" and kinds["item-blank"] == "blank" and kinds["item-disk_shelf"] == "device"
    html, _ = draw.rack_faces(r, els, 210)
    assert html.count(draw.symbols()["f-patch_panel-1"]) == 2 and html.count("60 W") == len(KIND_TEXT) - 1      # blank panels have no label
    excel_dc_catalog._elevations(Workbook().active, [r])                          # every kind has a colour


def test_draw_kind_defaults_custom_and_empty():
    by = {k["code"]: k for k in dc_assets.DEFAULT_KINDS}
    by["IPS"] = {"code": "IPS", "grp": "SEC", "category": "network"}
    by["TAPE"] = {"code": "TAPE", "grp": "SYS", "category": "storage"}
    want = {"LB": "lb", "RT": "router", "SW": "network", "FW": "firewall", "SR": "server", "ST": "storage", "AP": "network", "WC": "network",
            "AC": "other", "IPS": "firewall", "TAPE": "storage"}
    assert {c: dc_assets.draw_kind(c, "other", by) for c in want} == want
    assert [dc_assets.draw_kind(None, c, by) for c in ("server", "network", "office", "my_group", None)] == ["server", "network", "other", "other", "other"]
    assert dc_assets.draw_kind("GONE", "storage", by) == "storage"          # kind deleted from the catalogue


def test_labels_follow_the_elevation_and_never_cut_silently():
    r = _rack([_dev(1, "clash-a", 10, 2), _dev(2, "clash-b", 11, 1, "router"), _dev(3, "outside", 50, 2), _dev(4, LONG, 42, 1, "network", "front"),
               _dev(5, "rear-" + LONG, 42, 1, "lb", "rear"), _dev(6, "tall", 20, 5, "firewall", declaredW=None), _dev(7, "zero-u", 1, 0)])
    els = [calc.elevation(r, f) for f in ("front", "rear")]
    html, cut = draw.rack_faces(r, els, 210)
    assert html.count("<b>clash-a</b>") == 1 and "clash-b" not in html and "outside" not in html
    assert len(cut) == 2 and cut[0].endswith(LONG)
    assert "— W" in html and html.count("100 W") == 3                       # a drawn device always shows its power or "—"
    page = rack_page(r)
    assert page.count(LONG) == 2 and "clash-b: chồng U11" in page and "outside: ngoài rack" in page and "zero-u" in page


def test_page_escapes_and_draws_holds():
    held = [{"id": 1, "rackId": 1, "uStart": 5, "uHeight": 2, "face": "full", "powerW": 1, "weightKg": None, "project": "<i>P</i>", "holder": "",
             "until": dt.date(2027, 1, 31)}]
    page = rack_page(_rack([_dev(1, "<b>x</b>", 1, 1, model='"><img src=x>')], held=held, name="<script>"))
    assert "<script>" not in page and "<b>x</b>" not in page and "<img" not in page and "<i>P</i>" not in page
    assert "đến 31/01/2027" in page and page.count("stroke-dasharray=\"10 7\"") == 2


def test_web_plate_names_exist_in_the_sprite():
    js = Path(draw.__file__).resolve().parents[3] / "frontend" / "js"
    src = (js / "views" / "racks.js").read_text(encoding="utf-8") + (js / "ui.js").read_text(encoding="utf-8")
    names = {k: re.findall(r"'(\w+)'", re.search(rf"const {k} = \[(.*?)\]", src).group(1)) for k in ("RK_PLATE2", "RK_PLATE1", "RK_PLATE_TALL", "RK_NET", "UI_DEVICE_ICONS")}
    ids, tall = draw.symbols(), re.search(r"RK_TALL_U = \[(.*?)\]", src).group(1).split(", ")
    assert all(f"f-{x}-{u}" in ids for x in names["RK_PLATE2"] + ["rear"] for u in (1, 2)) and all(f"f-{x}-1" in ids for x in names["RK_PLATE1"] + ["rear_net"])
    # both sides pick by the same list of tall / 2 U plates, so web and PDF draw the same rack
    assert {f"f-{x}-{u}" for x in names["RK_PLATE_TALL"] for u in tall} == {i for i in ids if re.search(r"-([3-9]|\d\d)$", i)}
    assert {f"f-{x}-2" for x in names["RK_PLATE2"] + ["rear"]} == {i for i in ids if i.endswith("-2")}
    for const, want in (("RK_KIND", KIND_TEXT), ("RK_DEFAULT_FACE", DEFAULT_FACE)):
        assert dict(re.findall(r"(\w+): '([^']+)'", re.search(rf"const {const} = \{{(.*?)\}}", src).group(1))) == want
    assert all(f"ic-{x}" in ids for x in names["UI_DEVICE_ICONS"] + ["passive"]) and set(names["RK_NET"]) == set(draw._NET)


def test_passive_item_keeps_its_plate_from_behind_and_plain_blocks():
    r = _rack([{**_dev(1, "Khay", 1, 1), "uid": "i1", "itemId": 1, "passive": True, "kind": "shelf", "draw": "shelf"}])
    rear = calc.elevation(r, "rear")
    assert rear["rows"][-1]["block"]["kind"] == "body" and draw.symbols()["f-shelf-1"] in draw.rack_svg(r, rear, 5)[0]
    r = _rack([_dev(1, "x", 1, 2)])
    full, plain = (draw.rack_svg(r, calc.elevation(r, "front"), 5, detail=v)[0] for v in (True, False))
    plate, stripe = draw.symbols()["f-server-2"], f'height="84" fill="{draw.TYPES["server"][1]}"'
    assert plate in full and plate not in plain and stripe in plain
