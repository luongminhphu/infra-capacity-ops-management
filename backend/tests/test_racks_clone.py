"""ND-1: clone a rack — POST /api/racks with cloneFrom / cloneItems."""
import json

from app.database import SessionLocal
from app.models import AuditLog
from app.racks.models import DcRack, DcRackFeed, DcRackItem, DcReservation

from test_racks_api import _asset, clean as _clean  # noqa: F401
from test_racks_power_res import F32, _day, _rack, clean  # noqa: F401
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)


def _counts():
    db = SessionLocal()
    try:
        return db.query(DcRack).count(), db.query(DcRackItem).count()
    finally:
        db.close()


def _source(admin):
    rid = _rack(admin, location="P2", warnPct=70, maxKg=900, notes="gốc", feeds=[{**F32, "notes": "CB T1"}])
    for body in ({"kind": "patch_panel", "uStart": 40, "label": "PP", "face": "rear", "notes": "n", "weightKg": 3},
                 {"kind": "disk_shelf", "uStart": 10, "uHeight": 4, "powerW": 450, "feed": "AB"},
                 {"kind": "partner", "uStart": 20, "partner": "Đối tác"}):
        r = admin.post(f"/api/racks/{rid}/items", json=body)
        assert r.status_code == 200, r.text
    a = _asset("a1", "SN1")
    assert admin.put(f"/api/racks/placement/{a}", json={"rackId": rid, "uStart": 1, "uHeight": 1}).status_code == 200
    r = admin.post(f"/api/racks/{rid}/reservations", json={"project": "P", "uStart": 30, "uHeight": 1, "until": _day(30)})
    assert r.status_code == 200, r.text
    cage = admin.post("/api/racks/cages", json={"siteId": admin.post("/api/racks/sites", json={"code": "ND", "name": "ND"}).json()["id"],
                                                "name": "C", "rows": 1, "cols": 2}).json()["id"]
    assert admin.put(f"/api/racks/{rid}", json={"cageId": cage, "gridRow": 1, "gridCol": 1}).status_code == 200
    return rid


def _view(admin):
    return {r["name"]: r for r in admin.get("/api/racks").json()["racks"]}


def _clone_body(src, **kw):
    """What the form sends: the source's values, no cage / slot keys."""
    keep = ("siteId", "location", "uCount", "warnPct", "maxKg", "notes", "feedMode", "feeds")
    return {**{k: src[k] for k in keep}, "name": f"{src['name']} (bản sao)", "cloneFrom": src["id"], **kw}


def test_clone_copies_feeds_and_passive_items_only(app_, admin, clean):  # noqa: F811
    rid = _source(admin)
    src = _view(admin)["R1"]
    res = admin.post("/api/racks", json=_clone_body(src))
    assert res.status_code == 200, res.text
    assert res.json()["copiedItems"] == 2 and res.json()["warnings"] == []
    after = _view(admin)
    assert after["R1"] == src                                              # the source is untouched
    new = after["R1 (bản sao)"]
    assert new["siteId"] == src["siteId"] and new["cageId"] is None and new["gridRow"] is None and new["reservations"] == []
    assert new["feeds"] == src["feeds"] and new["feeds"][0]["notes"] == "CB T1"
    cols = ("kind", "label", "uStart", "uHeight", "face", "declaredW", "feed", "weightKg", "notes")
    rows = lambda r, skip=(): sorted([tuple(d[c] for c in cols) for d in r["devices"] if d.get("passive") and d["kind"] not in skip])  # noqa: E731
    assert rows(new) == rows(src, ("partner",))
    assert [d for d in new["devices"] if not d.get("passive") or d["kind"] == "partner"] == []
    db = SessionLocal()
    log = db.query(AuditLog).filter(AuditLog.action == "racks.create").order_by(AuditLog.id.desc()).first()
    detail = json.loads(log.detail)
    assert (detail["clonedFrom"], detail["copiedItems"]) == (rid, 2)
    assert db.query(DcRackFeed).count() == 2 and db.query(DcReservation).count() == 1
    db.close()


def test_clone_without_items_overflow_and_rejections(app_, admin, clean):  # noqa: F811
    rid = _source(admin)
    src = _view(admin)["R1"]
    res = admin.post("/api/racks", json=_clone_body(src, cloneItems=False))
    assert res.status_code == 200 and res.json()["copiedItems"] == 0
    assert _view(admin)["R1 (bản sao)"]["devices"] == []
    before = _counts()
    post = lambda **kw: admin.post("/api/racks", json=_clone_body(src, **{"name": "R9", **kw})).status_code  # noqa: E731
    assert post(name="R1 (bản sao)") == 422                                # same name, same site
    assert post(cloneFrom=rid + 999) == 404
    assert post(cloneFrom=str(rid)) == 422 and post(cloneFrom=True) == 422 and post(cloneItems="yes") == 422
    viewer = _login(app_, "viewer1")
    assert viewer.post("/api/racks", json=_clone_body(src, name="R9")).status_code == 403
    assert _counts() == before
    res = admin.post("/api/racks", json=_clone_body(src, name="R3", uCount=30))    # patch panel at U40 > 30 U
    assert res.status_code == 200 and res.json()["copiedItems"] == 2
    assert len(res.json()["warnings"]) == 1 and "U cuối là 40" in res.json()["warnings"][0]
