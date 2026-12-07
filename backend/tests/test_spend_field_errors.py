"""H9: a refused form box comes back as `field` (400, Vietnamese string detail); FastAPI's 422 is Vietnamese too."""
from test_spend_opex import _opex, admin, app_, editor  # noqa: F401  (fixtures)


def _viet(text):
    return isinstance(text, str) and any(ch in text for ch in "ăâđêôơưáàạảãéèẹẻẽíìịỉĩóòọỏõúùụủũýỳỵỷỹ")


def test_end_before_start_names_end_date(editor):
    r = editor.post("/api/spend/opex", json=_opex(startDate="2026-06-01", endDate="2026-05-01"))
    assert r.status_code == 400
    assert r.json() == {"detail": "Ngày kết thúc phải sau ngày bắt đầu.", "field": "endDate"}


def test_amount_and_unknown_code_name_their_field(editor):
    r = editor.post("/api/spend/opex", json=_opex(amountNet=-5))
    assert (r.status_code, r.json()["field"]) == (400, "amountNet")
    r = editor.post("/api/spend/contracts", json={"title": "HĐ", "opexCode": "OPX-0000-9999"})
    assert (r.status_code, r.json()["field"]) == (400, "opexCode")
    assert r.json()["detail"] == "Không có khoản Opex OPX-0000-9999."


def test_capex_item_field_carries_row_index(editor):
    r = editor.post("/api/spend/capex", json={"name": "Dự án", "fiscalYear": 2026, "items": [
        {"categoryId": _opex()["categoryId"], "description": "Máy chủ", "vendorName": "Dell", "amountNet": 1, "vatPct": 10},
        {"categoryId": _opex()["categoryId"], "description": "Switch", "vendorName": "Dell", "amountNet": -1}]})
    assert (r.status_code, r.json()["field"]) == (400, "items.1.amountNet")


def test_validation_422_is_vietnamese_with_field(admin):
    r = admin.post("/api/auth/login", json={"username": "x"})
    body = r.json()
    assert r.status_code == 422
    assert body["field"] == "password" and "password" in body["detail"] and _viet(body["detail"]) is True
    assert isinstance(body["errors"], list) and body["errors"][0]["type"] == "missing"
    r = admin.get("/api/spend/opex?page=abc")
    assert (r.status_code, r.json()["field"], r.json()["detail"]) == (422, "page", "page phải là số nguyên.")
    r = admin.get("/api/spend/opex?page=0")
    assert r.json()["detail"] == "page không được nhỏ hơn 1."


def test_plain_bad_has_no_field_key(editor):
    r = editor.post("/api/spend/opex", json=_opex(billingCycle="weekly"))
    assert r.status_code == 400 and "field" in r.json()
    r = editor.post("/api/spend/opex", json=_opex(status="closed"))
    assert r.status_code == 400 and "field" not in r.json()
