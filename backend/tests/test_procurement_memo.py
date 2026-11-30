"""Procurement M-06: tờ trình .docx filled from the newest uploaded template + procurement/dossier.build."""
import io

import docx

from app.procurement import dossier, memo
from app.spend import proposal_doc
from test_procurement_dossier import TODAY, YEAR, _app_world, _cleanup
from test_spend_opex import admin, app_, _login  # noqa: F401  (fixtures)


def _tpl() -> bytes:
    d = docx.Document()
    d.add_paragraph("TỜ TRÌNH")
    t = d.add_table(rows=2, cols=2)
    for r, (a, b) in zip(t.rows, [("Về việc:", "cũ"), ("Thời gian:", "cũ")]):
        r.cells[0].text, r.cells[1].text = a, b
    d.add_paragraph("Kính gửi: Anh Mẫu")
    d.add_paragraph("Mở đầu cũ.")
    for h, body in (("Sự cần thiết", "Nội dung cũ."), ("Dự toán chi phí", "Bảng cũ."), ("Phương án khác", "Nội dung khác cũ.")):
        d.add_paragraph(h, style="List Number")
        d.add_paragraph(body)
    d.add_table(rows=2, cols=2)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_docx_reasons_cost_table_and_untouched_section(app_, admin):  # noqa: F811
    from app.database import SessionLocal
    pid, _ = _app_world()
    try:
        assert admin.get(f"/api/spend/plans/{pid}/dossier.docx?template=A").status_code == 404      # no template yet
        r = admin.post("/api/spend/proposals/templates", files={"file": ("a.docx", _tpl())}, data={"kind": "A", "name": "Mẫu A"})
        assert r.status_code == 200, r.text
        assert _login(app_, "nobody1").get(f"/api/spend/plans/{pid}/dossier.docx").status_code == 403
        assert admin.get(f"/api/spend/plans/{pid}/dossier.docx?template=C").status_code == 400
        r = _login(app_, "viewer1").get(f"/api/spend/plans/{pid}/dossier.docx?template=A")
        assert r.status_code == 200 and f"To_trinh_mua_sam_{YEAR}_v1.docx" in r.headers["content-disposition"]
        text = proposal_doc.text_of(r.content)
        s = SessionLocal()
        from app.spend.models import BudgetPlan
        d = dossier.build(s, s.get(BudgetPlan, pid), today=TODAY)
        s.close()
        m = __import__("app.spend.service", fromlist=["x"]).money_vn
        net = sum(i["amountNet"] for i in d["items"])
        assert any(f"KH-{YEAR}-v1" in t for t in text)
        assert any(t.startswith("Tổng cộng") and m(net) in t and m(d["totals"]["total"]) in t for t in text)
        assert any(t.startswith(d["items"][0]["title"] + ":") for t in text)            # reason bullets, one per item
        assert "[Cần soạn: Phương án khác]" in text and "Nội dung cũ." not in text
    finally:
        _cleanup()


def test_special_characters_in_titles_keep_the_xml_valid():
    d = {"plan": {"fiscalYear": 2027, "code": "KH-2027-v1"}, "totals": {"total": 11},
         "items": [{"title": "A & <B> \"x\"", "lines": [{"priceNote": None}], "amountNet": 10, "amountGross": 11,
                    "why": ["Lý do <script> & hơn."]}]}
    out = proposal_doc.fill(_tpl(), {"subject": "x & <y>"}, [], memo._content(d, proposal_doc.outline(_tpl())["sections"]), [])
    text = proposal_doc.text_of(out)
    assert "A & <B> \"x\": Lý do <script> & hơn." in text and any("A & <B>" in t and "10 đ" in t for t in text)
