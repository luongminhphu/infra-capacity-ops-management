"""DX-13: put in / moved / taken out of a rack (audit_log) on the CI timeline of the DC device and of the server it records."""

import json

from app.cmdb.models import Ci, CiLink
from app.database import SessionLocal
from app.models import AuditLog, DcAsset

from test_racks_api import _asset, clean  # noqa: F401  (fixture)
from test_racks_import import _book, _line, _post
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


def _cis(aid):
    db = SessionLocal()
    key = db.get(DcAsset, aid).asset_key
    dc = Ci(type="dc_asset", name="svr1", source_kind="dc_asset", source_key=key)
    srv = Ci(type="physical_server", name="SN1", source_kind="hardware", source_key=f"tl:{aid}")
    db.add_all([dc, srv])
    db.flush()
    db.add(CiLink(from_ci=dc.id, to_ci=srv.id, relation="records", source="dc_asset", confidence="strong"))
    db.commit()
    out = dc.id, srv.id
    db.close()
    return out


def _wipe_cis():
    db = SessionLocal()
    db.query(CiLink).delete()
    db.query(Ci).delete()
    db.query(AuditLog).filter(AuditLog.action.like("racks.%")).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_place_move_unplace_import_and_rack_delete_on_timeline(app_, admin, clean):
    _wipe_cis()
    viewer = _login(app_, "viewer1")
    r1 = admin.post("/api/racks", json={"name": "A-01", "uCount": 42}).json()["id"]
    r2 = admin.post("/api/racks", json={"name": "A-02", "uCount": 42}).json()["id"]
    aid, other = _asset("svr1", "SN1"), _asset("svr2", "SN2")
    dc, srv = _cis(aid)
    put = lambda i, **b: admin.put(f"/api/racks/placement/{i}", json=b)  # noqa: E731
    assert put(aid, rackId=r1, uStart=5, uHeight=2).status_code == 200
    assert put(aid, rackId=r1, uStart=5, uHeight=2, powerW=450).status_code == 200   # power only: not a move (Gate 1 F1)
    assert put(aid, rackId=r2, uStart=18, uHeight=1).status_code == 200
    assert put(other, rackId=r1, uStart=30, uHeight=1).status_code == 200      # another device: not on this timeline
    assert put(aid, rackId=None).status_code == 200
    assert put(aid, rackId=None).status_code == 200                            # already out: no second point
    db = SessionLocal()                                                        # a device whose id contains ours as text (12 vs 121)
    db.add(AuditLog(username="admin", action="racks.place", detail=json.dumps({"id": int(f"{aid}1"), "rackId": r2, "uStart": 1, "uHeight": 1})))
    db.commit()
    db.close()
    res = _post(admin, "commit", _book([_line(a=aid, rack="a-01", u=10, h=1)])).json()   # rack name typed in lower case
    assert res["counts"]["place"] == 1
    assert put(aid, rackId=r1, uStart=10, uHeight=1, powerW=300).status_code == 200      # same slot as the import: no point
    assert admin.delete(f"/api/racks/{r1}").status_code == 200              # rack deleted → taken out

    items = [e for e in viewer.get(f"/api/ci/{dc}/timeline").json()["items"] if e["source"] == "dcim"]
    assert [(e["transition"], e["title"]) for e in items] == [
        ("unplace", "A-01 U10 (tủ bị xoá)"),           # the rack is deleted: its name comes from the delete audit
        ("place", "A-01 U10 · nhập Excel"),
        ("unplace", "A-02 U18"),
        ("move", "A-01 U5–6 → A-02 U18"),
        ("place", "A-01 U5–6"),
    ]
    assert items[0]["detail"].startswith("bởi ") and all(e["level"] == "info" for e in items)
    srv_items = [e for e in viewer.get(f"/api/ci/{srv}/timeline").json()["items"] if e["source"] == "dcim"]
    assert [e["title"] for e in srv_items] == [e["title"] for e in items]      # the server it records sees the same history
    _wipe_cis()
