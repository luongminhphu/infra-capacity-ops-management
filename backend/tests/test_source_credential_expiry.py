"""Source API key / password expiry: validation, inbox reminder 14 days ahead, agenda."""
import datetime as dt

import pytest

from app import inbox, sources
from app.database import SessionLocal
from app.models import DataSource
from app.spend.fiscal import today_vn
from test_spend_opex import _login, app_  # noqa: F401  (fixture)

TODAY = dt.date(2026, 12, 1)
ADMIN = {"username": "admin", "password": "Admin12345!"}


def _clean(s):
    s.query(DataSource).filter(DataSource.key.like("vc-exp-%")).delete(synchronize_session=False)
    s.commit()


@pytest.fixture()
def db():
    from app.database import ensure_schema
    ensure_schema()
    s = SessionLocal()
    _clean(s)
    yield s
    _clean(s)
    s.close()
    sources.invalidate_cache()


def _row(expires, enabled=True, key="vc-exp-01"):
    return DataSource(kind="vcenter", key=key, name="VC hết hạn", host="vc.example", port=443, enabled=enabled,
                      credential_expires=expires)


def test_apply_input_parses_clears_and_rejects():
    row = DataSource()
    base = {"kind": "vcenter", "key": "vc-exp-02", "name": "VC", "demo": True}
    sources.apply_input(row, {**base, "credentialExpires": "2026-12-10"}, creating=True)
    assert row.credential_expires == dt.date(2026, 12, 10)
    assert sources.public(row)["credentialExpires"] == "2026-12-10"
    assert sources.credential_days_left(row, TODAY) == 9
    assert sources.credential_level(15) is None and sources.credential_level(14) == "warn" and sources.credential_level(-1) == "crit"
    sources.apply_input(row, {**base, "credentialExpires": ""}, creating=False)
    assert row.credential_expires is None and sources.public(row)["credentialDaysLeft"] is None
    with pytest.raises(sources.SourceError):
        sources.apply_input(row, {**base, "credentialExpires": "10/12/2026"}, creating=False)
    for bad in ("2026-1-5", "1999-12-31", "2101-01-01", "20261210"):
        with pytest.raises(sources.SourceError):
            sources.apply_input(row, {**base, "credentialExpires": bad}, creating=False)


@pytest.mark.parametrize("expires,level,days", [
    (dt.date(2026, 12, 15), "warn", 14), (dt.date(2026, 11, 30), "crit", -1), (dt.date(2026, 12, 16), None, 15),
    (dt.date(2026, 12, 1), "warn", 0)])
def test_inbox_reminder_window(db, expires, level, days):
    db.add(_row(expires))
    db.commit()
    got = inbox.credential_items(db, TODAY)
    assert [i["level"] for i in got] == ([level] if level else [])
    if level:
        assert got[0]["due"] == expires and got[0]["source"] == "lifecycle" and got[0]["role"] == "admin"
        assert (f"hết hạn sau {days} ngày" in got[0]["title"]) or days <= 0
        assert ("hết hạn hôm nay" in got[0]["title"]) == (days == 0)


def test_inbox_skips_disabled_and_alert_key_is_stable(db):
    db.add(_row(dt.date(2026, 12, 5), enabled=False))
    db.commit()
    assert inbox.credential_items(db, TODAY) == []
    db.query(DataSource).filter(DataSource.key == "vc-exp-01").update({"enabled": True})
    db.commit()
    warn = inbox.credential_items(db, TODAY)[0]
    crit = inbox.credential_items(db, dt.date(2026, 12, 6))[0]
    assert warn["level"] == "warn" and crit["level"] == "crit"
    assert warn["alertKey"] != crit["alertKey"] and warn["key"] != crit["key"] and warn["push"] and crit["push"]


def test_provider_failure_is_reported_as_lifecycle(db, monkeypatch):
    def boom(*_):
        raise RuntimeError("x")
    monkeypatch.setattr(inbox, "PROVIDERS", [("lifecycle", boom, True)])
    _, _, errors = inbox._build(db, TODAY)
    assert errors == ["lifecycle"]


def test_admin_only_item_is_no_incident(db):
    from app.events import service as ev
    it = inbox.item("lifecycle", "warn", "k", "t", role="admin")
    assert ev.current_from_items(db, [it])["lifecycle"] == {}
    assert it["alertKey"] in ev.current_from_items(db, [{**it, "role": None}])["lifecycle"]


def test_api_roundtrip_agenda_and_visibility(db, app_):
    soon = today_vn() + dt.timedelta(days=10)
    c = _login(app_, ADMIN["username"], ADMIN["password"])
    body = {"kind": "vcenter", "key": "vc-exp-03", "name": "VC API", "host": "vc.example", "port": 443, "username": "u",
            "password": "pw-123456", "credentialExpires": soon.isoformat()}
    r = c.post("/api/admin/sources", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["credentialExpires"] == soon.isoformat() and r.json()["credentialDaysLeft"] == 10
    assert r.json()["credentialLevel"] == "warn"
    sid = r.json()["id"]
    assert c.put(f"/api/admin/sources/{sid}", json={**body, "password": "", "credentialExpires": "bad"}).status_code == 400
    # No key in the payload = keep the saved date.
    keep = {k: v for k, v in body.items() if k != "credentialExpires"}
    assert c.put(f"/api/admin/sources/{sid}", json={**keep, "password": ""}).json()["credentialExpires"] == soon.isoformat()
    got = [i for i in c.get("/api/agenda?days=30").json()["items"] if i["kind"] == "credential"]
    assert got and got[0]["date"] == soon.isoformat() and got[0]["tone"] == "warn"
    assert any(i["source"] == "lifecycle" and "VC API" in i["title"] for i in c.get("/api/inbox").json()["items"])
    other = _login(app_, "nobody1")
    assert not [i for i in other.get("/api/agenda?days=30").json()["items"] if i["kind"] == "credential"]
    assert not [i for i in other.get("/api/inbox").json()["items"] if "VC API" in i["title"]]
    r = c.put(f"/api/admin/sources/{sid}", json={**body, "password": "", "credentialExpires": ""})
    assert r.json()["credentialExpires"] is None
