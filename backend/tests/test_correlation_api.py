"""Đợt E3: /api/correlation — findings visibility (Opex rules only with a Chi phí role), who may ignore / resolve,
rule settings (admin), IP lookup validation, aliases (admin)."""
import datetime as dt

import pytest

from app.correlation.models import SerialAlias, XcheckFinding
from app.database import SessionLocal
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 11, 27, 8, 0)


@pytest.fixture()
def seeded(app_):
    with SessionLocal() as db:
        db.query(XcheckFinding).delete()
        db.add_all([XcheckFinding(code="I01-AAAAA", rule="I01", subject_kind="ip", subject="10.1.2.3", level="bad",
                                  title="IP 10.1.2.3 trùng", detail="[]", state="open", first_seen=NOW, last_seen=NOW),
                    XcheckFinding(code="S06-BBBBB", rule="S06", subject_kind="serial", subject="GHOST01", level="bad",
                                  title="Opex OPX-2026-0001 trả bảo hành", detail="[]", role_hint="spend", state="open",
                                  first_seen=NOW, last_seen=NOW)])
        db.commit()
    yield app_
    with SessionLocal() as db:
        db.query(XcheckFinding).delete()
        db.query(SerialAlias).delete()
        db.commit()


def test_opex_findings_need_a_spend_role(seeded):
    assert [f["code"] for f in _login(seeded, "nobody1").get("/api/correlation/findings").json()["items"]] == ["I01-AAAAA"]
    codes = {f["code"] for f in _login(seeded, "viewer1").get("/api/correlation/findings").json()["items"]}
    assert codes == {"I01-AAAAA", "S06-BBBBB"}


def test_who_may_ignore(seeded, admin):
    body = {"action": "ignore", "reason": "Clone test, sẽ xoá"}
    assert _login(seeded, "viewer1").post("/api/correlation/findings/I01-AAAAA", json=body).status_code == 403
    assert _login(seeded, "editor1").post("/api/correlation/findings/I01-AAAAA", json=body).status_code == 403
    assert _login(seeded, "editor1").post("/api/correlation/findings/S06-BBBBB", json=body).status_code == 200   # Opex rule
    assert admin.post("/api/correlation/findings/I01-AAAAA", json={"action": "ignore", "reason": "x"}).status_code == 422
    r = admin.post("/api/correlation/findings/I01-AAAAA", json=body)
    assert r.status_code == 200 and r.json()["state"] == "ignored" and r.json()["ignoredUntil"]
    assert admin.get("/api/correlation/findings?state=ignored").json()["total"] == 2


def test_rules_settings_admin_only(seeded, admin):
    assert _login(seeded, "viewer1").put("/api/correlation/rules", json={"rules": {"S02": {"on": False}}}).status_code == 403
    out = admin.put("/api/correlation/rules", json={"rules": {"S02": {"on": False, "days": 45}}}).json()["items"]
    s02 = next(r for r in out if r["rule"] == "S02")
    assert s02["on"] is False and s02["params"] == {"days": 45}
    admin.put("/api/correlation/rules", json={"rules": {"S02": {"on": True, "days": 30}}})


def test_ip_lookup_and_aliases(seeded, admin):
    assert admin.get("/api/correlation/ip/not-an-ip").status_code == 422
    assert admin.get("/api/correlation/ip?cidr=10.0.0.0/16").status_code == 422          # > 1024 addresses
    assert admin.get("/api/correlation/ip?cidr=10.0.0.0/24").json()["rows"] == []
    assert admin.get("/api/correlation/ip/10.0.0.1").json()["holders"] == []
    assert _login(seeded, "viewer1").post("/api/correlation/aliases", json={"alias": "a1b2c3", "canonical": "7FHKZ53",
                                                                            "reason": "lỗi gõ"}).status_code == 403
    r = admin.post("/api/correlation/aliases", json={"alias": "a1-b2c3", "canonical": "7fhkz53", "reason": "lỗi gõ Excel"})
    assert r.json() == {"alias": "A1B2C3", "canonical": "7FHKZ53"}
    assert admin.post("/api/correlation/aliases", json={"alias": "7FHKZ53", "canonical": "ZZ99", "reason": "vòng"}).status_code == 422
    assert admin.delete("/api/correlation/aliases/A1B2C3").json() == {"ok": True}
