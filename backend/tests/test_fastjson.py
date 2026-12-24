"""FastJSON: same bytes-level JSON as FastAPI's encoder for plain report dicts, datetimes still serialise, NaN is refused."""
import datetime as dt
import json

import pytest

from app.shared.fastjson import FastJSON
from test_racks_api import _asset, clean  # noqa: F401  (fixture)
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)


def test_plain_dict_roundtrip_and_datetimes():
    body = {"a": 1, "b": [1.5, None, True], "vi": "Điểm", "d": dt.datetime(2026, 11, 21, 3, 0), "day": dt.date(2026, 11, 21)}
    out = json.loads(FastJSON(body).body)
    assert out == {"a": 1, "b": [1.5, None, True], "vi": "Điểm", "d": "2026-11-21T03:00:00+00:00", "day": "2026-11-21"}
    with pytest.raises(ValueError):
        FastJSON({"x": object()})
    with pytest.raises(ValueError):
        FastJSON({"x": float("nan")})


def test_report_routes_same_bytes_as_fastapi_encoder():
    """The three report dicts FastJSON now serves give the same JSON as jsonable_encoder did (demo data)."""
    from fastapi.encoders import jsonable_encoder
    from app.database import SessionLocal, ensure_schema
    from app.dr import service as dr
    from app.endpoint import service as ep
    from app.healthscore import service as hs
    ensure_schema()
    db = SessionLocal()
    try:
        for rep in (dr.report(db), hs.report(db), ep.report(db)):
            assert json.loads(FastJSON(rep).body) == json.loads(json.dumps(jsonable_encoder(rep)))
    finally:
        db.close()


def test_wrapped_routes_send_what_the_default_encoder_sent(app_, admin, clean, monkeypatch):
    """Lists served by FastJSON hold plain values only: a raw datetime / Decimal added later would change the text on the wire."""
    from fastapi.encoders import jsonable_encoder
    from app.contention.models import ContentionState
    from app.correlation.models import XcheckFinding
    from app.database import SessionLocal
    from app.events.models import ChangeLog
    now, seen = dt.datetime.utcnow(), []
    rid = admin.post("/api/racks", json={"name": "R-FJ", "uCount": 42, "powerKw": 1}).json()["id"]
    assert admin.put(f"/api/racks/placement/{_asset('svr-fj', 'SNFJ')}", json={"rackId": rid, "uStart": 5, "uHeight": 2, "powerW": 500}).status_code == 200
    rows = [ContentionState(vcenter_key="vc-fj", kind="vm", name="vm-fj", cluster="c", host="h", vcpu=4, ready_pct=12),
            ChangeLog(at=now, vcenter_key="vc-fj", vc_event_id=1, kind="vm_created", object_type="vm", object_name="vm-fj"),
            XcheckFinding(code="I01-FJFJF", rule="I01", subject_kind="ip", subject="10.1.2.9", level="bad", title="t", first_seen=now, last_seen=now)]

    class Checked(FastJSON):
        def render(self, content):
            out = super().render(content)
            assert out == json.dumps(jsonable_encoder(content), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            seen.append(1)
            return out
    from app.routers import incidents, contention, correlation, dashboard, dc_assets, licensing, owners, racks, showback
    with SessionLocal() as db:
        db.add_all(rows)
        db.commit()
        try:
            for mod in (incidents, contention, correlation, dashboard, dc_assets, licensing, owners, racks, showback):
                monkeypatch.setattr(mod, "FastJSON", Checked)
            urls = ("/api/assets/dc", "/api/assets/dc/linkage", "/api/assets/dc/suggestions", "/api/dashboard/executive", "/api/licensing/inventory",
                    "/api/showback", "/api/contention", "/api/systems/mail-drafts", "/api/racks", "/api/correlation/findings", "/api/changes")
            for u in urls:
                r = admin.get(u)
                assert r.status_code == 200, (u, r.text[:200])
            assert len(seen) == len(urls)
        finally:
            for x in rows:
                db.delete(x)
            db.commit()
