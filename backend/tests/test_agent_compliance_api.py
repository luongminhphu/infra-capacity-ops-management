"""Tuân thủ agent API: matrix, owner filter, exemptions (admin), Excel / PDF files."""
import datetime as dt
import io
import json

import pytest
from openpyxl import load_workbook

from app import vm_ip
from app.cmdb.models import Ci
from app.database import SessionLocal
from app.models import AuditLog
from app.owners.models import System, SystemMember
from app.report_agents import render_html
from app.std_agents import compliance
from app.std_agents.models import StdAgentExemption
from test_spend_opex import ADMIN, _login, app_  # noqa: F401  (fixture)

NOW = dt.datetime.utcnow()
OLD = NOW - dt.timedelta(days=60)


@pytest.fixture()
def seeded(app_, monkeypatch):
    monkeypatch.setattr(vm_ip, "index", lambda db: {("vc1", "web01"): "10.0.0.1", ("vc1", "<script>x</script>"): "10.0.0.2", ("", "web01"): "10.0.0.1"})
    monkeypatch.setattr(compliance, "agent_sources", lambda db, now, st=None: {a["code"]: {"configured": a["code"] in ("hsoc", "sophos"), "ok": True}
                                                                for a in compliance.AGENTS})
    db = SessionLocal()
    ids = {}
    for name, agents in (("web01", {"hsoc": {"status": "online", "lastCheckin": NOW.isoformat(), "source": "fleet", "matchedBy": ["name"], "confidence": "medium"}}),
                         ("<script>x</script>", {})):
        ci = Ci(type="vm", name=name, source_kind="vcenter", source_key=f"ag-{name}", status="active", first_seen=OLD, last_seen=NOW,
                attrs=json.dumps({"powerOn": True, "vcenterKey": "vc1", "cluster": "PRD", "os": "Windows", "agents": agents}))
        db.add(ci)
        db.flush()
        ids[name] = ci.id
    sy = System(code="SYS-9901", name="Hệ thống A", name_norm="he thong a", owner_email="a@corp.example")
    db.add(sy)
    db.flush()
    db.add(SystemMember(ci_id=ids["web01"], system_id=sy.id, source="manual"))
    db.commit()
    sid = sy.id
    db.close()
    yield {"ids": ids, "system": sid}
    db = SessionLocal()
    db.query(StdAgentExemption).delete()
    db.query(SystemMember).filter_by(system_id=sid).delete()
    db.query(System).filter_by(id=sid).delete()
    db.query(Ci).filter(Ci.source_key.like("ag-%")).delete(synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.action.like("agent.exemption.%")).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_report_owner_scope_and_files(seeded, app_):
    c = _login(app_, ADMIN["username"], ADMIN["password"])
    d = c.get("/api/agent-compliance").json()
    assert {r["name"] for r in d["rows"]} == {"web01", "<script>x</script>"} and d["total"]["vms"] == 2
    web = next(r for r in d["rows"] if r["name"] == "web01")
    assert (web["system"], web["ownerName"], web["ownerEmail"]) == ("Hệ thống A", None, "a@corp.example")
    assert web["ip"] == "10.0.0.1" and web["cells"]["hsoc"] == {**web["cells"]["hsoc"], "state": "ok", "weak": True}
    assert web["cells"]["pmp"]["state"] == "na"
    scoped = c.get("/api/agent-compliance", params={"systems": str(seeded["system"])}).json()
    assert [r["name"] for r in scoped["rows"]] == ["web01"] and scoped["ownerScope"]

    x = c.get("/api/agent-compliance/report.xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Tóm tắt", "Ma trận", "VM thiếu agent", "Miễn trừ", "Nguồn dữ liệu", "Agent không khớp VM", "VM không áp dụng"]
    mx = [[cell.value for cell in r] for r in wb["Ma trận"].iter_rows()]
    row = next(r for r in mx if r[0] == "web01")
    assert row[1] == "10.0.0.1" and "Đạt (ghép theo tên)" in row
    head = next(r for r in mx if r[0] == "VM")
    assert head[3:6] == ["Hệ thống", "Owner", "HĐH"] and row[3:6] == ["Hệ thống A", "a@corp.example", "Windows"]
    assert next(r for r in mx if r[0] == "<script>x</script>")[4] is None      # no system: blank owner
    gaps = [[cell.value for cell in r] for r in wb["VM thiếu agent"].iter_rows()]
    assert next(r for r in gaps if r[0] == "VM")[2:4] == ["Owner", "Agent"]
    assert next(r for r in gaps if r[0] == "web01")[2:4] == ["a@corp.example", "Sophos"]
    for path in ("report-technical.pdf", "report-executive.pdf"):
        r = c.get(f"/api/agent-compliance/{path}")
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")


def test_pdf_html_escapes_vm_name(seeded, app_):
    db = SessionLocal()
    d = compliance.build(db)
    db.close()
    for view in ("technical", "executive"):
        html = render_html(d, "<b>tester</b>", view)
        assert "<script>x</script>" not in html and "&lt;script&gt;x&lt;/script&gt;" in (html if view == "technical" else html + "&lt;script&gt;x&lt;/script&gt;")
        assert "<b>tester</b>" not in html
    assert "Ma trận VM × agent" in render_html(d, "t", "technical") and "Ma trận VM × agent" not in render_html(d, "t", "executive")


def test_exemptions_admin_only_and_audited(seeded, app_):
    admin, viewer = _login(app_, ADMIN["username"], ADMIN["password"]), _login(app_, "viewer1")
    ci, url = seeded["ids"]["web01"], "/api/agent-compliance/exemptions"
    body = {"ciIds": [ci], "agents": ["sophos"], "reason": "Máy lab"}
    assert viewer.post(url + "/batch", json=body).status_code == 403
    assert viewer.delete(url + "/1").status_code == 403
    assert admin.post(url + "/batch", json={**body, "ciIds": [999999]}).status_code == 404
    assert admin.post(url + "/batch", json={**body, "reason": "ab"}).status_code == 422
    assert admin.post(url + "/batch", json={**body, "reason": "  a   "}).status_code == 422      # length counts after strip
    past = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    assert admin.post(url + "/batch", json={**body, "expiresOn": past}).status_code == 422
    assert admin.post(url + "/batch", json=body).json() == {"ok": True, "count": 1}
    eid = admin.get(url).json()["items"][0]["id"]
    exp = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    admin.post(url + "/batch", json={**body, "reason": "Máy lab 2", "expiresOn": exp})
    items = viewer.get(url).json()["items"]
    assert [(i["id"], i["vm"], i["ip"], i["reason"], i["expiresOn"], i["expired"]) for i in items] == [(eid, "web01", "10.0.0.1", "Máy lab 2", exp, False)]
    assert viewer.get(url, params={"systems": "99999"}).json()["items"] == []
    web = next(r for r in viewer.get("/api/agent-compliance").json()["rows"] if r["name"] == "web01")
    assert web["cells"]["sophos"]["state"] == "exempt"
    past_row = SessionLocal()
    past_row.query(StdAgentExemption).filter_by(id=eid).update({"expires_on": dt.date.today() - dt.timedelta(days=200)})
    past_row.commit()
    past_row.close()
    assert admin.get(url).json()["items"] == []        # expired > 90 days: not listed
    admin.post(url + "/batch", json={**body, "reason": "Lại"})
    assert [i["id"] for i in admin.get(url).json()["items"]] == [eid]       # expired row is updated, not inserted
    db = SessionLocal()
    db.query(Ci).filter_by(id=ci).update({"status": "retired"})
    db.commit()
    db.close()
    it = admin.get(url).json()["items"]
    assert [(i["id"], i["retired"]) for i in it] == [(eid, True)]
    assert admin.post(url + "/batch", json=body).status_code == 404       # POST only takes active VMs
    assert admin.delete(f"{url}/{eid}").status_code == 200
    assert admin.delete(f"{url}/{eid}").status_code == 404
    db = SessionLocal()
    acts = [a for (a,) in db.query(AuditLog.action).filter(AuditLog.action.like("agent.exemption.%")).order_by(AuditLog.id)]
    db.close()
    assert acts == ["agent.exemption.batch"] * 3 + ["agent.exemption.remove"]


def test_unmatched_agents_in_pdf_and_excel():
    from app.excel_agents import build_xlsx
    agents = [{"code": c, "label": c.upper(), "desc": c, "kind": c} for c in ("hsoc", "sophos", "pmp", "sdp")]
    st = [{"code": a["code"], "label": a["label"], "desc": a["desc"], "configured": True, "ok": 1, "stale": 0, "missing": 0, "unknown": 0, "exempt": 0,
           "na": 0, "den": 1, "pct": 100.0, "level": "ok", "weak": 0, "agentsTotal": 3, "agentsMatched": 2, "agentsUnmatched": 1} for a in agents]
    d = {"agents": agents, "stats": st, "rows": [], "total": {"vms": 0, "full": 0, "den": 0, "pct": None, "level": None}, "worst": None,
         "conclusion": "x", "unmatched": [{"agent": "hsoc", "source": "fleet-1", "hostname": "<i>orphan</i>", "ips": ["10.9.9.9"], "os": "Linux",
                                           "lastCheckin": "2026-12-01T00:00:00", "state": "online", "reason": "Không có VM cùng tên / IP"}]}
    html = render_html(d, "t", "technical")
    assert "Agent không khớp VM" in html and "&lt;i&gt;orphan&lt;/i&gt;" in html and "<i>orphan</i>" not in html
    wb = load_workbook(io.BytesIO(build_xlsx(d)))
    assert "Agent không khớp VM" in wb.sheetnames and wb.sheetnames[-1] == "VM không áp dụng"
    rows = [[c.value for c in r] for r in wb["Agent không khớp VM"].iter_rows()]
    assert ["HSOC", "fleet-1", "<i>orphan</i>", "10.9.9.9", "Linux", "2026-12-01T00:00:00", "online", "Không có VM cùng tên / IP"] in rows
    assert [c.value for c in wb["Tóm tắt"][4]][10:] == ["Tổng agent", "Agent đã ghép VM", "Agent không khớp VM"]
    d.pop("unmatched")
    assert "Mọi agent đã ghép" in render_html(d, "t", "technical")


def test_appliance_rules_and_bulk_mark_api(seeded, app_):
    admin, viewer = _login(app_, ADMIN["username"], ADMIN["password"]), _login(app_, "viewer1")
    ok = {"match": "name_prefix", "value": "f5-", "reason": "Bộ cân bằng tải"}
    assert viewer.put("/api/agent-compliance/appliance-rules", json={"rules": [ok]}).status_code == 403
    assert viewer.post("/api/agent-compliance/appliances", json={"ciIds": [1], "reason": "NAS"}).status_code == 403
    for bad in ({**ok, "match": "regex"}, {**ok, "value": ""}, {**ok, "value": "x" * 101}, {**ok, "reason": ""}):
        assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": [bad]}).status_code == 422
    assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": [ok] * 201}).status_code == 422
    long = {"match": "name_contains", "value": '"' * 100, "reason": '"' * 80}          # JSON-escaped > 255 chars
    assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": [long]}).status_code == 422
    put = admin.put("/api/agent-compliance/appliance-rules", json={"rules": [ok]}).json()
    assert put == {"ok": True}
    g = viewer.get("/api/agent-compliance/appliance-rules").json()
    assert g["rules"] == [{**ok, "action": "exclude", "matched": 0}] and "vcsa" in g["defaults"]["nameWords"] and "matched" in g["defaults"]
    db = SessionLocal()
    a = db.query(AuditLog).filter_by(action="agent.appliance_rules.set").order_by(AuditLog.id.desc()).first()
    assert json.loads(a.detail)["rules"] == [{**ok, "action": "exclude"}]
    db.close()
    inc = {**ok, "match": "name_exact", "action": "include"}
    assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": [inc]}).status_code == 200
    assert viewer.get("/api/agent-compliance/appliance-rules").json()["rules"] == [{**inc, "matched": 0}]
    assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": [{**ok, "action": "x"}]}).status_code == 422
    assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": [ok]}).status_code == 200
    assert admin.put("/api/agent-compliance/appliance-rules", json={"rules": []}).status_code == 200
    assert viewer.get("/api/agent-compliance/appliance-rules").json()["rules"] == []

    ids = list(seeded["ids"].values())
    body = {"ciIds": ids, "reason": "Thiết bị mạng"}
    assert admin.post("/api/agent-compliance/appliances", json={**body, "ciIds": ids + [999999]}).status_code == 404
    assert admin.post("/api/agent-compliance/appliances", json={**body, "ciIds": []}).status_code == 422
    assert admin.post("/api/agent-compliance/appliances", json=body).json()["count"] == 2
    assert admin.post("/api/agent-compliance/appliances", json={**body, "reason": "Đổi lý do"}).json()["count"] == 2   # upsert
    items = viewer.get("/api/agent-compliance/exemptions").json()["items"]
    assert sorted((i["agent"], i["reason"]) for i in items) == [("all", "Đổi lý do")] * 2
    rows = viewer.get("/api/agent-compliance").json()["rows"]
    assert all(c["state"] == "na" for r in rows for c in r["cells"].values())
    db = SessionLocal()
    db.query(AuditLog).filter(AuditLog.action.like("agent.appliance%")).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_exemptions_batch_one_transaction_one_audit(seeded, app_):
    admin, viewer = _login(app_, ADMIN["username"], ADMIN["password"]), _login(app_, "viewer1")
    ids = list(seeded["ids"].values())
    body = {"ciIds": ids, "agents": ["hsoc", "sophos"], "reason": "Máy lab"}
    url = "/api/agent-compliance/exemptions/batch"
    assert viewer.post(url, json=body).status_code == 403
    for bad in ({**body, "ciIds": []}, {**body, "agents": []}, {**body, "agents": ["all"]}, {**body, "reason": " a "}, {**body, "ciIds": list(range(1, 502))}):
        assert admin.post(url, json=bad).status_code == 422
    r = admin.post(url, json={**body, "ciIds": ids + [999999]})
    assert r.status_code == 404 and "1 VM" in r.json()["detail"]
    assert admin.get("/api/agent-compliance/exemptions").json()["items"] == []        # nothing written on failure
    assert admin.post(url, json=body).json()["count"] == 4
    assert admin.post(url, json={**body, "reason": "Đổi lý do"}).json()["count"] == 4   # upsert, no duplicates
    items = admin.get("/api/agent-compliance/exemptions").json()["items"]
    assert len(items) == 4 and {i["reason"] for i in items} == {"Đổi lý do"}
    db = SessionLocal()
    audits = db.query(AuditLog).filter_by(action="agent.exemption.batch").count()
    db.close()
    assert audits == 2
    assert admin.get("/api/agent-compliance/appliance-rules").json()["vmTotal"] == 2


def test_owner_text():
    from app.report_agents import owner_text
    assert owner_text({"system": "A", "ownerName": "Nam", "ownerEmail": "n@x"}) == "Nam"
    assert owner_text({"system": "A", "ownerName": None, "ownerEmail": "n@x"}) == "n@x"
    assert owner_text({"system": "A", "ownerName": "Nam", "ownerEmail": None}) == "Chưa có owner"      # name without e-mail = no owner
    assert owner_text({"system": None, "ownerName": None, "ownerEmail": None}) == ""
