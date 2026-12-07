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


def test_contract_import_row_error_fails_whole_contract_and_creates_nothing(app_, admin):
    o, c = _lines(admin)
    appr = _login(app_, "approver1")
    data = _xlsx([HEAD,
                  [o, "HĐ lỗi", None, None, 100, None, None, None, None],
                  [o, "HĐ lỗi", None, None, "abc", None, None, None, None]])
    pv = _post(appr, PV, data).json()
    assert (pv["summary"]["error"], pv["summary"]["create"]) == (1, 0)
    assert _post(appr, CM, data).json()["created"] == []
    db = SessionLocal()
    assert db.query(Contract).count() == 0
    db.close()


def test_contract_import_paid_without_date_zero_amount_vendor_mismatch(app_, admin):
    o, c = _lines(admin)
    appr = _login(app_, "approver1")
    pv = _post(appr, PV, _xlsx([HEAD,
                                [o, "HĐ A", None, None, 100, None, None, 100, None],
                                [o, "HĐ B", None, None, 0, None, None, None, None],
                                [o, "HĐ C", "NCC 1", None, 100, None, None, None, None],
                                [o, "HĐ C", "NCC 2", None, 100, None, None, None, None]])).json()
    by = {x["title"]: x for x in pv["contracts"]}
    assert all(x["action"] == "error" for x in by.values())
    assert "Thiếu ngày trả" in by["HĐ A"]["reason"] and "lớn hơn 0" in by["HĐ B"]["reason"] and "nhà cung cấp khác" in by["HĐ C"]["reason"]


def test_contract_import_vendor_from_later_row_amount_warning_and_numeric_seq(app_, admin):
    o, c = _lines(admin)
    appr = _login(app_, "approver1")
    data = _xlsx([HEAD,
                  [o, "HĐ D", None, 1, 300, "15/03/2024", "15/03/2024", 250, None],
                  [o, "HĐ D", "Dell Việt Nam", 2, 200, None, None, None, None]])
    pv = _post(appr, PV, data).json()
    g = pv["contracts"][0]
    assert g["action"] == "create" and g["vendorName"] == "Dell Việt Nam" and "Đã trả khác số tiền đợt" in g["reason"]
    assert [p["title"] for p in g["payments"]] == ["Đợt 1", "Đợt 2"]
    assert pv["headers"]["paidAt"] == "Ngày trả"


def test_contract_import_expected_payment_date_is_not_paid(app_, admin):
    o, c = _lines(admin)
    appr = _login(app_, "approver1")
    head = [h if h != "Ngày trả" else "Ngày thanh toán dự kiến" for h in HEAD]
    pv = _post(appr, PV, _xlsx([head, [o, "HĐ E", None, None, 100, "15/03/2024", "15/03/2024", None, None]])).json()
    assert "paidAt" not in pv["columns"] and pv["summary"]["paid"] == 0
    assert pv["contracts"][0]["payments"][0]["paidAt"] is None
