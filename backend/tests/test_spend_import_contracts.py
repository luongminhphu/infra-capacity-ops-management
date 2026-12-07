"""Nhập Excel "Hợp đồng & đợt": gộp dòng thành hợp đồng, đợt đã trả kiểu dữ liệu cũ, quyền Duyệt, chống nhập trùng."""
import datetime as dt
import io

from openpyxl import load_workbook

from app.database import SessionLocal
from app.models import AuditLog
from app.spend.models import CapexProject, Contract, ContractPayment, PaymentDocument

from test_spend_import import _post, _xlsx
from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)

PV, CM = "/api/spend/import/preview?kind=contract", "/api/spend/import/commit?kind=contract&skipErrors=true"
HEAD = ["Mã Opex / Capex", "Tên hợp đồng", "Nhà cung cấp", "Đợt", "Số tiền đợt", "Hạn thanh toán", "Ngày trả", "Số tiền đã trả", "Số UNC"]


def _lines(admin):
    o = admin.post("/api/spend/opex", json=_opex()).json()["code"]
    db = SessionLocal()
    p = CapexProject(code="CPX-2026-001", name="Dự án B", fiscal_year=2026, status="draft", created_by="t", row_version=1)
    db.add(p)
    db.commit()
    db.close()
    return o, "CPX-2026-001"


def _file(o, c, paid="15/03/2024"):
    return _xlsx([HEAD,
                  [o, "HĐ bảo hành", None, "Đợt 1", 300_000_000, "15/03/2024", paid, None, "UNC-01"],
                  [o, "hđ bảo hành", None, None, 200_000_000, "15/09/2024", None, None, None],
                  [c, "HĐ mua máy", "Dell Việt Nam", None, 900_000_000, None, None, None, None],
                  ["OPX-1999-999", "HĐ lạ", None, None, 1_000, None, None, None, None]])


def test_contract_import_flow(app_, admin):
    o, c = _lines(admin)
    appr, ed = _login(app_, "approver1"), _login(app_, "editor1")
    data = _file(o, c)
    assert _post(ed, PV, data).status_code == 403 and _post(ed, CM, data).status_code == 403
    pv = _post(appr, PV, data).json()
    assert pv["summary"] == {"total": 3, "create": 2, "skip": 0, "error": 1, "payments": 3, "paid": 1, "amountPaid": 300_000_000}
    assert _post(appr, CM, data).json()["summary"]["create"] == 2

    db = SessionLocal()
    cs = {x.title: x for x in db.query(Contract)}
    assert {x.status for x in cs.values()} == {"draft"} and {x.current_version_no for x in cs.values()} == {0}
    pays = db.query(ContractPayment).order_by(ContractPayment.contract_id, ContractPayment.seq).all()
    assert len(pays) == 3 and [p.status for p in pays].count("paid") == 1
    paid = next(p for p in pays if p.status == "paid")
    assert (paid.paid_at, paid.paid_amount, paid.payment_ref, paid.submitted_at) == (dt.date(2024, 3, 15), 300_000_000, "UNC-01", None)
    assert db.query(PaymentDocument).count() == 0
    assert db.query(AuditLog).filter(AuditLog.action == "spend.payment.paid_legacy").count() == 1
    db.close()
    # same file again: nothing new
    again = _post(appr, PV, data).json()["summary"]
    assert (again["create"], again["skip"]) == (0, 2)


def test_contract_import_future_paid_date_and_editor_still_imports_opex(app_, admin):
    o, c = _lines(admin)
    appr, ed = _login(app_, "approver1"), _login(app_, "editor1")
    future = (dt.date.today() + dt.timedelta(days=5)).strftime("%d/%m/%Y")
    pv = _post(appr, PV, _file(o, c, paid=future)).json()
    assert pv["summary"]["error"] == 2 and "trước hôm nay" in pv["contracts"][0]["reason"]
    opex = _xlsx([["Loại", "Dịch vụ", "NCC", "Từ ngày", "Đến ngày", "Giá trị trước VAT"],
                  ["Bảo hành máy chủ", "Dịch vụ Z", "Dell Việt Nam", "01/01/2026", "31/12/2026", 1_000_000]])
    assert _post(ed, "/api/spend/import/preview?kind=opex", opex).status_code == 200


def test_contract_template(app_, admin):
    r = admin.get("/api/spend/import/template.xlsx?kind=contract")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert [c.value for c in wb["Hợp đồng & đợt"][1]][:5] == ["Mã Opex / Capex", "Tên hợp đồng", "Nhà cung cấp", "Đợt", "Số tiền đợt"]
    assert "Hướng dẫn" in wb.sheetnames
