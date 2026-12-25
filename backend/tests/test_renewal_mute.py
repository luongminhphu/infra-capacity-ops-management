"""NH: Lịch hạn shows every source of spend/renewals.py and "Bỏ qua nhắc" (PUT /api/agenda/mute)."""
import datetime as dt
from unittest.mock import patch

import pytest

from app import inbox, sources
from app.database import SessionLocal
from app.hardware.models import HwDeviceState, HwWarranty
from app.models import AuditLog, DataSource, LicenseEntitlement, User
from app.spend import renewals
from app.spend.fiscal import today_vn
from app.spend.models import OpexItem, RenewalMute
from app.vclicense.models import VcLicenseState

from test_config_backup_restore import PASS, _empty, _post
from test_spend_opex import _login, _opex, _user, admin, app_  # noqa: F401,F811  (fixtures)

TAG = "NHTAG01"


def _wipe():
    s = SessionLocal()
    for m in (RenewalMute, LicenseEntitlement, HwWarranty, HwDeviceState, VcLicenseState):
        s.query(m).delete()
    s.query(DataSource).filter(DataSource.key.in_(("ome-nh", "vc-nh"))).delete(synchronize_session=False)
    s.query(User).filter(User.username.like("nh-%")).delete(synchronize_session=False)
    s.commit()
    s.close()
    sources.invalidate_cache()
    inbox.invalidate()


@pytest.fixture()
def data(app_, admin):  # noqa: F811
    """One object per source, each ending in 10 days; returns {source: ref}."""
    _wipe()
    today = today_vn()
    end = today + dt.timedelta(days=10)
    for kind, key in (("ome", "ome-nh"), ("vcenter", "vc-nh")):
        r = admin.post("/api/admin/sources", json={"kind": kind, "key": key, "name": key, "host": "", "demo": True})
        assert r.status_code == 200, r.text
    sources.invalidate_cache()
    r = admin.post("/api/spend/opex", json=_opex(endDate=end.isoformat(), startDate=(end - dt.timedelta(days=365)).isoformat()))
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    s = SessionLocal()
    opex = s.query(OpexItem).filter_by(code=code).one()
    opex.status = "active"
    ent = LicenseEntitlement(product="vsphere_std", metric="core", quantity=64, kind="owned", valid_to=dt.datetime.combine(end, dt.time()))
    s.add(ent)
    s.add(HwDeviceState(source_key="ome-nh", device_id=1, service_tag=TAG, name="srv-nh", model="PowerEdge R750", status="ok", power_state="on"))
    s.add(HwWarranty(source_key="ome-nh", service_tag=TAG, service_level="ProSupport", end_date=end))
    s.add(VcLicenseState(vcenter_key="vc-nh", key_id="nh-key", key_tail="ABCDE", name="vSphere 8", used=4, total=8,
                         expires_at=dt.datetime.combine(end, dt.time(3))))
    s.commit()
    refs = {"opex": str(opex.id), "entitlement": str(ent.id), "dell": TAG, "vsphere": "nh-key"}
    s.close()
    inbox.invalidate()
    yield {"refs": refs, "code": code, "end": end}
    _wipe()


def _agenda(client):
    r = client.get("/api/agenda")
    assert r.status_code == 200, r.text
    return {(i["source"], i["ref"]): i for i in r.json()["items"] if i.get("source")}


def _mute(client, source, ref, muted=True, **kw):
    return client.put("/api/agenda/mute", json={"source": source, "ref": ref, "muted": muted, **kw})


def test_agenda_lists_every_source(app_, admin, data):  # noqa: F811
    rows = _agenda(admin)
    assert set(rows) == set(data["refs"].items())
    kinds = {s: rows[(s, ref)]["kind"] for s, ref in data["refs"].items()}
    assert kinds == {"opex": "opex", "entitlement": "license", "dell": "warranty", "vsphere": "vsphere"}
    assert all(i["canMute"] and i["muted"] is None and i["date"] == data["end"].isoformat() and i["tone"] == "bad" for i in rows.values())


def test_mute_and_unmute(app_, admin, data):  # noqa: F811
    for source, ref in data["refs"].items():
        assert _mute(admin, source, ref, reason=" không gia hạn ").status_code == 200
        assert _mute(admin, source, ref).status_code == 200           # twice is fine
    rows = _agenda(admin)
    for row in rows.values():
        assert row["muted"]["by"] == "admin" and row["muted"]["reason"] == "không gia hạn"
        assert row["muted"]["endDate"] == data["end"].isoformat() and row["canMute"]
    assert admin.get(f"/api/spend/opex/{data['code']}").json()["muted"]["by"] == "admin"
    s = SessionLocal()
    assert s.query(AuditLog).filter_by(action="renewals.mute").count() >= 4
    # kept when the end date moves
    s.query(OpexItem).filter_by(code=data["code"]).one().end_date = data["end"] + dt.timedelta(days=30)
    s.commit()
    s.close()
    assert _agenda(admin)[("opex", data["refs"]["opex"])]["muted"]
    for source, ref in data["refs"].items():
        assert _mute(admin, source, ref, False).status_code == 200
        assert _mute(admin, source, ref, False).status_code == 200
    assert all(i["muted"] is None for i in _agenda(admin).values())
    assert admin.get(f"/api/spend/opex/{data['code']}").json()["muted"] is None
    s = SessionLocal()
    assert s.query(AuditLog).filter_by(action="renewals.unmute").count() >= 4 and s.query(RenewalMute).count() == 0
    s.close()


def test_inbox_drops_muted_but_keeps_warranty_cases(app_, admin, data):  # noqa: F811
    def read():
        s = SessionLocal()
        today = today_vn()
        got = (inbox.spend_items(s, today), inbox.license_items(s, today), inbox.asset_items(s, today))
        s.close()
        return got
    spend, lic, asset = read()
    assert any(data["code"] in i["title"] for i in spend) and len(lic) == 1
    for source, ref in data["refs"].items():
        assert _mute(admin, source, ref).status_code == 200
    spend2, lic2, asset2 = read()
    assert not any(data["code"] in i["title"] for i in spend2) and lic2 == []
    assert asset and [i["key"] for i in asset2] == [i["key"] for i in asset]      # warranty reconciliation stays


def test_permissions_and_bad_requests(app_, admin, data):  # noqa: F811
    refs = data["refs"]
    for name, role, spend in (("nh-fin", "finance", "editor"), ("nh-view", "auditor", "viewer"), ("nh-own", "operator", "editor")):
        _user(name, spend)
        s = SessionLocal()
        u = s.query(User).filter_by(username=name).one()
        u.app_role, u.access_scope = role, "owner" if name == "nh-own" else "full"
        s.commit()
        s.close()
    fin, view, own = (_login(app_, n) for n in ("nh-fin", "nh-view", "nh-own"))
    for source in ("entitlement", "vsphere", "dell"):                 # Chi phí editor, only "Xem" on License / Data Center
        assert _mute(fin, source, refs[source]).status_code == 403
    for source, ref in refs.items():
        assert _mute(view, source, ref).status_code == 403
        assert _mute(view, source, ref, False).status_code == 403
        assert _mute(own, source, ref).status_code == 403
    rows = _agenda(view)
    assert rows and not any(i["canMute"] for i in rows.values())
    assert _mute(fin, "opex", refs["opex"]).status_code == 200
    _user("nh-ops", "viewer")                                        # may change License / Data Center, not Chi phí
    s = SessionLocal()
    s.query(User).filter_by(username="nh-ops").one().app_role = "operator"
    s.commit()
    s.close()
    ops = _login(app_, "nh-ops")
    assert _mute(ops, "opex", refs["opex"], False).status_code == 403
    assert _mute(ops, "entitlement", refs["entitlement"]).status_code == 200
    assert _mute(admin, "nope", "1").status_code == 400
    assert _mute(admin, "opex", refs["opex"], "yes").status_code == 400
    assert _mute(admin, "opex", refs["opex"], reason="x" * 301).status_code == 400
    for source in refs:
        assert _mute(admin, source, "999999").status_code == 404
    assert _mute(admin, "dell", "GONE", False).status_code == 200      # "Nhắc lại" works for an object that is gone


def test_device_decision_mutes_without_a_person(app_, admin, data):  # noqa: F811
    due = renewals.Due("dell", TAG, "t", "", data["end"], "dc-assets",
                       muted={"reason": renewals.NO_COVER, "by": None, "at": None, "endDate": None})
    with patch.object(renewals, "due", return_value=[due]):
        row = _agenda(admin)[("dell", TAG)]
    assert row["muted"] == {"reason": renewals.NO_COVER, "by": None, "at": None, "endDate": None} and not row["canMute"]


def test_backup_restore_keeps_the_mute(app_, admin, data):  # noqa: F811
    assert _mute(admin, "dell", TAG, reason="thanh lý").status_code == 200
    from app.config_backup import export
    s = SessionLocal()
    blob = export.build(s, PASS)
    s.close()
    _empty()
    r = _post(admin, "restore", blob)
    assert r.status_code == 200, r.text
    s = SessionLocal()
    assert [(m.source, m.ref, m.reason, m.muted_by) for m in s.query(RenewalMute)] == [("dell", TAG, "thanh lý", "admin")]
    s.close()
    _empty()


def test_deleted_license_leaves_no_mute(app_, admin, data):  # noqa: F811
    """SQLite gives the id of a deleted license to the next one, which must be reminded."""
    ref = data["refs"]["entitlement"]
    assert admin.put("/api/agenda/mute", json={"source": "entitlement", "ref": ref, "muted": True}).status_code == 200
    assert admin.delete(f"/api/licensing/entitlements/{ref}").status_code == 200
    s = SessionLocal()
    assert s.query(RenewalMute).filter_by(source="entitlement").count() == 0
    s.close()
