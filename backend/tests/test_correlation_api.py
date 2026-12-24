"""Đợt E3: /api/correlation — findings visibility (Opex rules only with a Chi phí role), who may ignore / resolve,
rule settings (admin), IP lookup validation, aliases (admin)."""
import datetime as dt

import pytest

from app.correlation.models import SerialAlias, SerialIndex, XcheckFinding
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


def test_every_rule_says_when_it_fires(seeded, admin):
    from app.correlation.rules import RULES, WHEN
    assert set(WHEN) == set(RULES)
    items = {x["rule"]: x for x in admin.get("/api/correlation/rules").json()["items"]}
    assert "30 ngày" in items["S02"]["when"] and "{" not in "".join(x["when"] for x in items.values())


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


def test_report_pdf_and_xlsx_match_the_page(seeded, admin):
    import io
    import openpyxl
    import pdfplumber
    page = admin.get("/api/correlation/findings").json()
    pdf = admin.get("/api/correlation/report.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    text = " ".join(" ".join((p.extract_text() or "").split()) for p in pdfplumber.open(io.BytesIO(pdf.content)).pages)
    assert f"{page["total"]} phát hiện đang mở" in text and "I01-AAAAA" in text
    wb = openpyxl.load_workbook(io.BytesIO(admin.get("/api/correlation/report.xlsx").content))
    codes = [c.value for c in wb["Phát hiện"]["A"] if c.value and "-" in str(c.value)]
    assert sorted(codes) == sorted(f["code"] for f in page["items"])
    assert admin.get("/api/correlation/devices").json()["kpi"]["findingsOpen"] == page["total"]


def test_complete_pct_unknown_without_asset_register(seeded, admin):
    with SessionLocal() as db:
        db.query(SerialIndex).delete()
        db.add(SerialIndex(serial_key="SN1", scope="device", family="virtualization", ref_type="host", ref_id="h1",
                           first_seen=NOW, last_seen=NOW))
        db.commit()
    try:
        k = admin.get("/api/correlation/devices").json()["kpi"]
        assert (k["running"], k["completePct"]) == (1, None)      # no sổ DC source: unknown, not 0 %
    finally:
        with SessionLocal() as db:
            db.query(SerialIndex).delete()
            db.commit()


def test_kpi_has_bad_count_and_worst_for_the_verdict(seeded, admin):
    k = admin.get("/api/correlation/devices").json()["kpi"]
    assert (k["findingsOpen"], k["findingsBad"], k["findingsWarn"], k["findingsCrit"], k["ipConflicts"]) == (2, 2, 0, 0, 1)
    assert (k["worst"]["code"], k["worst"]["level"]) == ("I01-AAAAA", "bad")      # the finding the page verdict names


def test_vm_evidence_lines_get_the_vm_ip(monkeypatch):
    from app import vm_ip
    from app.correlation.service import _evidence_ips
    monkeypatch.setattr(vm_ip, "index", lambda db: {("", "vm-a"): "10.0.0.7", ("vc1", "vm-a"): "10.1.1.1", ("vc2", "vm-a"): "10.2.2.2"})
    items = [{"detail": [{"source": "Ảo hoá", "field": "guest", "value": "VM-A"}, {"source": "Ảo hoá", "field": "guest", "value": "vm-gone"},
                         {"source": "Opex", "field": "host", "value": "vm-a"}, {"source": "Sophos", "field": "guest", "value": "vm-a"},
                         {"source": "Ảo hoá", "field": "guest", "value": "vm-a", "vcenterKey": "vc2"}]}]
    d = _evidence_ips(None, items)[0]["detail"]
    assert d[0]["ip"] == "10.0.0.7" and d[1]["ip"] is None and "ip" not in d[2]
    assert "ip" not in d[3]                       # Sophos endpoint hostname: not a VM
    assert d[4]["ip"] == "10.2.2.2"               # the line's own vCenter


def test_matrix_row_carries_its_component_findings(seeded, admin):
    """A predictive disk (S14, serial of the part) marks the server row and answers rule= / level=; a moved part (S15) does not."""
    with SessionLocal() as db:
        db.query(SerialIndex).delete()
        db.add_all([SerialIndex(serial_key="SRV1", scope="device", family=f, ref_type=t, ref_id="1", ci_id=ci, first_seen=NOW, last_seen=NOW)
                    for f, t, ci in (("virtualization", "host", 6), ("hardware", "ome_device", 7))])      # the vCenter row (other CI) comes first
        db.add_all([XcheckFinding(code=c, rule=r, subject_kind="serial", subject=s, level=lv, title=c, detail="[]", state="open",
                                  ci_id=7, first_seen=NOW, last_seen=NOW)
                    for c, r, s, lv in (("S14-CCCCC", "S14", "DISK1", "crit"), ("S15-DDDDD", "S15", "DISK2", "info"))])
        db.commit()
    try:
        d = admin.get("/api/correlation/devices").json()
        assert [f["code"] for f in d["items"][0]["findings"]] == ["S14-CCCCC"]
        assert admin.get("/api/correlation/devices?level=crit").json()["total"] == 1
        assert admin.get("/api/correlation/devices?rule=S14").json()["total"] == 1
        assert admin.get("/api/correlation/devices?rule=S15").json()["total"] == 0
    finally:
        with SessionLocal() as db:
            db.query(SerialIndex).delete()
            db.commit()
