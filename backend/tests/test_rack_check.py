"""KT: stock-take of one rack (racks/check.py, POST /api/racks/{id}/check)."""
import datetime as dt
import json

import pytest

from app.correlation.models import SerialAlias, SerialIndex
from app.database import SessionLocal
from app.models import AuditLog, DcAsset
from app.racks import check
from app.racks.models import DcRack
from app.racks.service import RackError

from test_racks_api import clean  # noqa: F401  (fixture)
from test_spend_opex import admin, app_, editor  # noqa: F401  (fixtures)


@pytest.fixture()
def db(app_, clean):  # noqa: F811
    s = SessionLocal()

    def wipe():
        s.rollback()
        for m in (SerialAlias, SerialIndex):
            s.query(m).delete()
        s.query(AuditLog).filter(AuditLog.action == "racks.check").delete()
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def rack(db, name="R1"):
    r = DcRack(name=name, u_count=42)
    db.add(r)
    db.flush()
    return r


def dev(db, name, serial=None, r=None, u=1, **kw):
    a = DcAsset(asset_key=f"t:{name}", category="server", device_id=name, serial=serial, serial_key=serial and serial.upper(), qty=1,
                **{"removed": False, "rack_id": r and r.id, "u_start": r and u, "u_height": r and 1, **kw})
    db.add(a)
    db.flush()
    return a


def names(rows, state=None):
    return [e["name"] for e in rows if state is None or e["state"] == state]


def test_each_way_a_label_names_a_device(db):
    r = rack(db)
    for i, (n, s) in enumerate((("dell", "7XK2P13"), ("hpe", "CZJ2340ABC"), ("alias", "NEWSN01"), ("s-real", "S1234567"), ("gone", "GONE001"))):
        dev(db, n, s, r, i + 1)
    dev(db, "tag", None, r, 9, asset_tag="NEW-1", asset_tag_prev="HSC-DC 001")         # the label on the machine is still the old one
    db.add(SerialAlias(alias_key="OLDSN01", canonical_key="NEWSN01", reason="x"))
    db.flush()
    out = check.compare(db, r, ["https://qrl.dell.com/x?svctag=7xk2p13&y=2024", "SCZJ2340ABC", "oldsn01", "S1234567", "hsc-dc001", "7XK2P13", " "], [])
    assert names(out["expected"], "found") == ["dell", "hpe", "alias", "s-real", "tag"] and names(out["expected"], "missing") == ["gone"]
    assert (out["total"], out["found"], out["extraCount"], out["unknown"]) == (6, 5, 0, [])


def test_part_of_a_code_is_read_only_when_the_whole_is_nobodys_and_never_as_a_tag(db):
    r = rack(db)
    dev(db, "a", "1234567", r, 1)
    dev(db, "b", "S1234567", r, 2)
    dev(db, "short-tag", None, r, 3, asset_tag="2024")
    dev(db, "model-as-sn", "R740", r, 4)
    out = check.compare(db, r, ["S1234567", "https://x.vn/?y=2024&m=R740"], [])
    assert names(out["expected"], "found") == ["b"] and [u["code"] for u in out["unknown"]] == ["https://x.vn/?y=2024&m=R740"]
    assert names(check.compare(db, r, ["r740"], [])["expected"], "found") == ["model-as-sn"]          # the whole code may be short


def test_component_shows_its_chassis_and_devices_from_elsewhere(db):
    r, r2 = rack(db), rack(db, "R2")
    chassis = dev(db, "array", "CHAS001", r, 5)
    for i in (1, 2):
        dev(db, f"ct{i}", f"CTRL00{i}", parent_id=chassis.id, slot=f"CT{i}")
    dev(db, "other", "OTHER01", r2, 10)
    dev(db, "loose", "LOOSE01")
    dev(db, "scrap", "SCRAP01", removed=True)
    out = check.compare(db, r, ["CTRL001", "CTRL002", "OTHER01", "LOOSE01", "SCRAP01"], [])
    assert out["found"] == out["total"] == 1
    assert [(e["name"], e["where"], e["canPlace"]) for e in out["extra"]] == [
        ("other", "R2 U10", True), ("loose", "Chưa đặt vào tủ nào", True), ("scrap", "Đã thanh lý", False)]
    assert out["extraCount"] == 3


def test_duplicate_serial(db):
    r, r2 = rack(db), rack(db, "R2")
    dev(db, "old", "DUPL001", removed=True)
    dev(db, "live", "DUPL001", r)
    assert check.compare(db, r, ["DUPL001"], [])["found"] == 1               # the decommissioned namesake does not count
    dev(db, "twin", "DUPL001", r2)
    out = check.compare(db, r, ["DUPL001"], [])
    assert out["found"] == 0 and out["unknown"] == [{"code": "DUPL001", "seen": "Trùng trong sổ: live, twin", "duplicate": True}]


def test_unknown_codes_count_only_when_a_source_knows_them(db):
    r = rack(db)
    now = dt.datetime.utcnow()
    for fam, sn in (("virtualization", "NEWHOST1"), ("finance", "OPEXONLY1")):
        db.add(SerialIndex(serial_key=sn, scope="device", family=fam, source_key="s", ref_type="host", ref_id=sn, label="esx-9", first_seen=now, last_seen=now))
    db.flush()
    out = check.compare(db, r, ["https://x.vn/newhost1", "P/N 0XX123", "00:11:22:33:44:55", "OPEXONLY1"], [])
    assert out["unknown"][0]== {"code": "https://x.vn/newhost1", "seen": "Ảo hoá: esx-9", "serial": "NEWHOST1"} and [u["seen"] for u in out["unknown"][1:]] == [None] * 3 and out["extraCount"] == 1


def test_tick_by_hand_only_for_devices_of_the_rack(db):
    r = rack(db)
    a, b, other = dev(db, "a", None, r, 1), dev(db, "b", "SNB0001", r, 2), dev(db, "x", "SNX0001")
    out = check.compare(db, r, ["SNB0001"], [a.id, b.id, other.id])
    assert out["found"] == 2 and [e["ticked"] for e in out["expected"]] == [True, False]


@pytest.mark.parametrize("codes,ticked", [("x", []), ([1], []), (["x" * 257], []), (["x"] * 501, []), ([], ["1"]), ([], None)])
def test_bad_input(db, codes, ticked):
    with pytest.raises(RackError):
        check.compare(db, rack(db), codes, ticked)


def test_api_saves_only_when_asked(admin, db):  # noqa: F811
    r = rack(db)
    dev(db, "a", "SNA0001", r, 1)
    dev(db, "b", "SNB0001", r, 2)
    db.commit()
    url, body = f"/api/racks/{r.id}/check", {"codes": ["SNA0001"], "ticked": []}
    assert admin.post(url, json=body).json()["found"] == 1
    get = lambda: next(x for x in admin.get("/api/racks").json()["racks"] if x["id"] == r.id)["check"]  # noqa: E731
    assert get() is None and db.query(AuditLog).filter(AuditLog.action == "racks.check").count() == 0
    assert admin.post(url, json={**body, "save": True}).status_code == 200
    c = get()
    assert (c["total"], c["found"], c["extra"], c["by"]) == (2, 1, 0, "admin") and c["at"].endswith("+00:00")
    d = json.loads(db.query(AuditLog.detail).filter(AuditLog.action == "racks.check").scalar())
    assert d["rackId"] == r.id and [m["name"] for m in d["missing"]] == ["b"]
    db.expire_all()
    assert db.query(DcAsset).filter(DcAsset.rack_id == r.id).count() == 2 and db.get(DcRack, r.id).updated_by is None
    assert admin.post(url, json={"codes": "x"}).status_code == 422 and admin.post("/api/racks/999999/check", json=body).status_code == 404


def test_api_refuses_non_admin(editor, db):  # noqa: F811
    r = rack(db)
    db.commit()
    assert editor.post(f"/api/racks/{r.id}/check", json={"codes": []}).status_code == 403
