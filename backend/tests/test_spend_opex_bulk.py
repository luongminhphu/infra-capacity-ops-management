"""Sửa nhiều khoản Opex (X-9, D4): all-or-nothing theo rowVersion, không đụng tiền / amount_mode."""
from app.database import SessionLocal
from app.models import AuditLog
from app.spend.models import CapexProject, OpexItem

from test_spend_opex import _cat_id, _login, _opex, admin, app_  # noqa: F401  (fixtures)

URL = "/api/spend/opex/bulk"


def _make(c, n=3):
    return [c.post("/api/spend/opex", json=_opex(title=f"Dịch vụ {i}")).json() for i in range(n)]


def _body(rows, **set_):
    return {"items": [{"code": r["code"], "rowVersion": r["rowVersion"]} for r in rows], "set": set_}


def _row(code):
    db = SessionLocal()
    try:
        r = db.query(OpexItem).filter_by(code=code).one()
        return r.owner_name, r.row_version, r.amount_mode
    finally:
        db.close()


def test_bulk_changes_owner_bumps_version_and_audits_each(app_, admin):
    ed = _login(app_, "editor1")
    rows = _make(ed)
    r = ed.post(URL, json=_body(rows, ownerName="Trần Thị B"))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["updated"] == 3 and [i["rowVersion"] for i in out["items"]] == [rows[0]["rowVersion"] + 1] * 3
    assert all(_row(x["code"])[:2] == ("Trần Thị B", x["rowVersion"] + 1) for x in rows)
    db = SessionLocal()
    n = sum(db.query(AuditLog).filter(AuditLog.action == "spend.opex.update", AuditLog.detail.like("%bulk%"),
                                      AuditLog.detail.like(f"%{x['code']}%")).count() for x in rows)
    db.close()
    assert n == 3


def test_stale_version_rejects_everything(app_, admin):
    ed = _login(app_, "editor1")
    rows = _make(ed)
    body = _body(rows, ownerName="Trần Thị B")
    body["items"][1]["rowVersion"] += 5
    r = ed.post(URL, json=body)
    assert r.status_code == 409 and rows[1]["code"] in r.json()["detail"]
    assert all(_row(x["code"])[0] == "Nguyễn Văn A" for x in rows)


def test_renewed_item_is_409(app_, admin):
    ed = _login(app_, "editor1")
    rows = _make(ed, 2)
    assert ed.post(f"/api/spend/opex/{rows[0]['code']}/renew", json={}).status_code == 200
    r = ed.post(URL, json=_body(rows, ownerName="X"))
    assert r.status_code == 409 and rows[0]["code"] in r.json()["detail"]
    assert _row(rows[1]["code"])[0] == "Nguyễn Văn A"


def test_validation_errors(app_, admin):
    ed = _login(app_, "editor1")
    rows = _make(ed, 1)
    assert ed.post(URL, json=_body(rows, ownerEmail="không-phải-email")).status_code == 400
    assert ed.post(URL, json=_body(rows, costCenterId=999999)).status_code == 400
    assert ed.post(URL, json=_body(rows, ownerName="")).status_code == 400
    assert ed.post(URL, json=_body(rows, amountNet=1)).status_code == 400
    assert ed.post(URL, json=_body(rows)).status_code == 400
    many = {"items": [{"code": f"OPX-{i}", "rowVersion": 1} for i in range(101)], "set": {"ownerName": "X"}}
    assert ed.post(URL, json=many).status_code == 400
    assert ed.post(URL, json={"items": [{"code": "NOPE-1", "rowVersion": 1}], "set": {"ownerName": "X"}}).status_code == 404
    assert _row(rows[0]["code"])[0] == "Nguyễn Văn A"


def test_viewer_forbidden(app_, admin):
    ed, viewer = _login(app_, "editor1"), _login(app_, "viewer1")
    rows = _make(ed, 1)
    assert viewer.post(URL, json=_body(rows, ownerName="X")).status_code == 403


def test_capex_planned_keeps_amount_mode(app_, admin):
    ed = _login(app_, "editor1")
    rows = _make(ed, 1)
    db = SessionLocal()
    it = db.query(OpexItem).filter_by(code=rows[0]["code"]).one()
    proj = CapexProject(code="CPX-T1", name="Dự án", fiscal_year=2026, status="approved", created_by="t")
    db.add(proj)
    db.flush()
    it.origin, it.status, it.amount_mode, it.capex_project_id = "capex", "planned", "auto", proj.id
    db.commit()
    db.close()
    assert ed.post(URL, json=_body(rows, ownerEmail="y@corp.example")).status_code == 200     # ownerName is refused (F1)
    assert _row(rows[0]["code"]) == ("Nguyễn Văn A", rows[0]["rowVersion"] + 1, "auto")


def test_bulk_refuses_capex_fields_on_managed_item_but_allows_email(app_, admin):
    from test_spend_import_undo import CAPEX, _import
    ed = _login(app_, "editor1")
    _import(ed, CAPEX, "capex")
    db = SessionLocal()
    g = db.query(OpexItem).filter(OpexItem.capex_project_id.isnot(None)).first()
    code, ver = g.code, g.row_version
    db.close()
    rows = [{"code": code, "rowVersion": ver}]
    r = ed.post(URL, json=_body(rows, categoryId=_cat_id()))
    assert r.status_code == 409 and code in r.json()["detail"] and "dự án" in r.json()["detail"]
    r = ed.post(URL, json=_body(rows, ownerEmail="b@corp.example"))
    assert r.status_code == 200 and r.json()["items"][0]["rowVersion"] == ver + 1


def test_bad_value_types_are_400(app_, admin):
    ed = _login(app_, "editor1")
    rows = _make(ed, 1)
    assert ed.post(URL, json=_body(rows, categoryId="abc")).status_code == 400
    assert ed.post(URL, json=_body(rows, costCenterId="abc")).status_code == 400
    assert ed.post(URL, json=_body(rows, ownerName={"a": 1})).status_code == 400
    assert ed.post(URL, json=_body(rows, ownerName=True)).status_code == 400
    assert ed.put(f"/api/spend/opex/{rows[0]['code']}", json=_opex(categoryId="abc")).status_code == 400
    assert _row(rows[0]["code"])[0] == "Nguyễn Văn A"
