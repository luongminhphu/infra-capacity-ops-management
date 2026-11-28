"""Báo cáo "Sự cố & SLA": one builder (events.report) for PDF / Excel / ISO A.5.24-A.5.27; period filter, owner filter, hidden source."""
import datetime as dt
import io

import pytest

from app.cmdb.models import Ci
from app.database import SessionLocal
from app.events import report
from app.events.models import ChangeLog, OpsIncident
from app.monthly import service as monthly
from app.owners.models import System, SystemMember
from app.scope import OwnerScope
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

OCT, NOV = dt.datetime(2026, 10, 15, 3, 0), dt.datetime(2026, 11, 10, 3, 0)


def _wipe(db):
    db.query(OpsIncident).delete()
    db.query(ChangeLog).delete()
    db.query(System).filter(System.code == "SYS-RPT1").delete()
    db.query(Ci).filter(Ci.source_key.like("rptvc:%")).delete(synchronize_session=False)
    db.commit()


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()
    _wipe(s)
    yield s
    _wipe(s)
    s.close()


def _inc(db, key, opened, source="health", ci_id=None, level="crit", ticket=None):
    i = OpsIncident(group_key=key, source=source, title=key, status="resolved", peak_level=level, opened_at=opened, ci_id=ci_id,
                    acked_at=opened + dt.timedelta(minutes=10), resolved_at=opened + dt.timedelta(minutes=60), event_count=1, ticket_ref=ticket)
    db.add(i)
    db.commit()
    return i


def _month(db, m, osc=None):
    start, end = monthly.window(m)
    return report.build(db, start, end, monthly.label(m), osc, month=m)


def test_month_report_holds_only_that_month_and_matches_monthly_stats(db):
    _inc(db, "oct", OCT, ticket="123")
    _inc(db, "nov", NOV, source="backup")
    d = _month(db, "2026-10")
    assert d["stats"]["total"] == 1 and [r["key"] for r in d["stats"]["bySource"]] == ["health"]
    assert [i["title"] for i in d["incidents"]["items"]] == ["oct"] and d["incidents"]["items"][0]["ticketRef"] == "123"
    assert d["stats"]["byMonth"] == [r for r in monthly.build(db, "2026-10")["incidents"].values() if r and r["key"] == "2026-10"]
    assert d["sla"]["month"] == "10/2026"
    q = report.build(db, *monthly.window("2026-10")[:1], monthly.window("2026-12")[0], "Quý 4/2026")     # Oct → Nov, no SLA
    assert q["sla"] is None and q["stats"]["total"] == 2 and [r["key"] for r in q["stats"]["byMonth"]] == ["2026-10", "2026-11"]


def test_changes_counted_and_listed_with_period(db):
    for n, at in (("vm-a", OCT), ("vm-b", OCT), ("vm-c", NOV)):
        db.add(ChangeLog(at=at, vcenter_key="rptvc", vc_event_id=hash(n) % 10 ** 6, kind="vm_powered_on", object_type="vm", object_name=n, handled=True))
    db.commit()
    c = _month(db, "2026-10")["changes"]
    assert c["total"] == 2 and c["byKind"] == [{"kind": "vm_powered_on", "label": "Bật VM", "count": 2}]
    assert {x["object"] for x in c["items"]} == {"vm-a", "vm-b"}


def test_owner_filter_narrows_list_and_stats(db):
    a = Ci(type="vm", source_kind="vcenter", source_key="rptvc:a", name="rpt-a", status="active", attrs="{}")
    b = Ci(type="vm", source_kind="vcenter", source_key="rptvc:b", name="rpt-b", status="active", attrs="{}")
    db.add_all([a, b])
    db.flush()
    s = System(code="SYS-RPT1", name="Rpt", name_norm="rpt", owner_email="o@x.example", criticality=1, env="prod")
    db.add(s)
    db.flush()
    db.add(SystemMember(ci_id=a.id, system_id=s.id, source="manual"))
    _inc(db, "mine", OCT, ci_id=a.id)
    _inc(db, "other", OCT, ci_id=b.id)
    d = _month(db, "2026-10", OwnerScope(systems=["SYS-RPT1"]))
    assert [i["title"] for i in d["incidents"]["items"]] == ["mine"] and d["stats"]["total"] == 1
    assert [x["code"] for x in d["sla"]["items"]] == ["SYS-RPT1"] and d["ownerScope"]
    assert _month(db, "2026-10")["stats"]["total"] == 2


def test_hidden_source_is_not_reported_and_routes(db, admin):  # noqa: F811
    _inc(db, "bk", OCT, source="backup")
    _inc(db, "hl", OCT)
    try:
        admin.put("/api/settings/features", json={"features": {"backup": False}})
        d = _month(db, "2026-10")
        assert [i["title"] for i in d["incidents"]["items"]] == ["hl"] and d["stats"]["total"] == 1
    finally:
        admin.put("/api/settings/features", json={"features": {"backup": True}})
    assert admin.get("/api/incidents/report.pdf?month=2026-13").status_code == 400
    assert admin.get("/api/incidents/report.xlsx?month=abc").status_code == 400
    pdf = admin.get("/api/incidents/report.pdf?month=2026-10")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    x = admin.get("/api/incidents/report.xlsx?month=2026-10")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Tóm tắt", "Sự cố", "Thay đổi", "SLA"]
    assert [r[0].value for r in wb["Sự cố"].iter_rows(min_row=1, max_row=8) if r[0].value == 1 or isinstance(r[0].value, int)] != []
    assert admin.get("/api/incidents/report.pdf").status_code == 200            # default = last month


def test_vm_incident_carries_ip_in_pdf_and_excel(db, monkeypatch):
    monkeypatch.setattr("app.vm_ip.index", lambda _db: {("", "rpt-a"): "10.9.9.9"})
    a = Ci(type="vm", source_kind="vcenter", source_key="rptvc:a", name="rpt-a", status="active", attrs="{}")
    db.add(a)
    db.flush()
    _inc(db, "vm-down", OCT, ci_id=a.id)
    d = _month(db, "2026-10")
    assert d["incidents"]["items"][0]["ci"]["ip"] == "10.9.9.9" and d["stats"]["topCis"][0]["ci"]["ip"] == "10.9.9.9"
    from app import excel_incidents, report_incidents
    html = report_incidents.render_html(d, "admin")
    assert html.count("10.9.9.9") == 2
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(excel_incidents.build_xlsx(d)))["Sự cố"]
    rows = list(ws.iter_rows(values_only=True))
    head = next(r for r in rows if r[0] == "Mã")
    assert head[3:6] == ("Đối tượng", "IP", "Gốc sự cố") and next(r for r in rows if r[2] == "vm-down")[4] == "10.9.9.9"


def test_pdf_escapes_external_text_and_id_is_plain(db):
    evil = "<img src=x onerror=1>"
    s = System(code="SYS-RPT1", name=evil, name_norm="rpt", owner_email="o@x.example", criticality=1, env="prod")
    db.add(s)
    db.add(ChangeLog(at=OCT, vcenter_key="rptvc", vc_event_id=7, kind="vm_powered_on", object_type="vm", object_name=evil, user_name=evil, message=evil, handled=True))
    i = _inc(db, evil, OCT)
    i.id = 1234
    db.commit()
    from app import report_incidents
    html = report_incidents.render_html(_month(db, "2026-10"), evil)
    assert "<img" not in html and "&lt;img" in html and "#1234<" in html


def test_future_month_is_400(admin):  # noqa: F811
    r = admin.get("/api/incidents/report.pdf?month=2099-01")
    assert r.status_code == 400 and "chưa đến" in r.json()["detail"]
