"""Quotation table layouts (ICO quote parsing B1–B4): golden set, reconcile, layout switch, vendor memory."""
from decimal import Decimal as D

import pytest

from app.spend import quote_eval, quote_layout as ql
from app.spend import quotes as qm
from test_spend_opex import app_, editor  # noqa: F401  (fixtures)
from test_spend_quotes import _new_request, _upload, _xlsx

GOLDEN = "tests/fixtures/quotes"


def test_golden_set_reads_without_hand_edits():
    r = quote_eval.evaluate(quote_eval.load_dir(GOLDEN))
    assert r["total"] >= 12
    assert r["auto"] == r["total"], [x for x in r["rows"] if not x["ok"]]
    by = {x["name"]: x["layout"] for x in r["rows"]}
    assert by["cmc_network_priced_groups"] == "Giá trên dòng nhóm"
    assert by["bundle_and_group_sums"] == "Bỏ dòng cộng nhóm / cộng trang + Gói × N, chi tiết cho 1 bộ"
    assert by["hpt_vc_multiplied"] == "Như bản chép"


def _opt_lines():
    return [qm.Line("item", "Firewall", qty=D(1), unit_price=D(100_000_000), amount=D(100_000_000), vat_amount=D(8_000_000)),
            qm.Line("item", "Tuỳ chọn: phần mềm quản trị", qty=D(1), unit_price=D(40_000_000), amount=D(40_000_000),
                    vat_amount=D(0))]


def test_remembered_layout_decides_when_nothing_is_printed():
    assert ql.reconcile(_opt_lines(), ql.Stated()).best.keys == ()
    assert ql.reconcile(_opt_lines(), ql.Stated(), prior=("options",)).best.keys == ("options",)


def test_two_readings_that_both_match_are_flagged():
    # only the VAT is printed: the optional line is KCT, so both readings give 8.000.000
    c = ql.reconcile(_opt_lines(), ql.Stated(vat=D(8_000_000)))
    assert c.ambiguous and c.best.keys == () and len(c.candidates) == 2


def test_signature_reads_the_table_shape():
    lines = quote_eval.case_lines(next(c for c in quote_eval.load_dir(GOLDEN) if c["name"] == "cmc_network_priced_groups"))
    assert ql.signature(lines, "ai") == "ai:RPV"
    assert ql.signature([qm.Line("item", "x", qty=D(1), amount=D(1))], "excel") == "excel:"
    assert ql.parse_keys("bundles,priced_groups") == ("priced_groups", "bundles")


# ---------------------------------------------------------------- API
HEAD = ["STT", "Mô tả", "Mã hàng", "SL", "Đơn giá", "Thành tiền", "Thuế GTGT"]
ROWS = [HEAD, ["I", "Cisco Catalyst 9300", None, 2, 100_000_000, 200_000_000, 16_000_000],
        [None, "Catalyst 9300 48-port", "C9300-48T-E", 1, None, None, None],
        [None, "Network module 8x10G", "C9300-NM-8X", 1, None, None, None],
        ["II", "Lắp đặt", None, 1, 10_000_000, 10_000_000, 800_000],
        [None, "Cộng trước thuế", None, None, None, 210_000_000, None],
        [None, "Thuế GTGT 8%", None, None, None, 16_800_000, None],
        [None, "Tổng cộng", None, None, None, 226_800_000, None]]


def test_layout_switch_and_vendor_memory(editor):
    code = _new_request(editor)["code"]
    q = _upload(editor, code, "Netcom", _xlsx(ROWS)).json()["quotations"][0]
    assert q["computedSubtotal"] == 210_000_000 and not q["findings"] and "có giá trên dòng nhóm" in q["message"]
    base = f"/api/spend/quotes/{code}/quotations/{q['id']}"
    full = editor.get(base).json()
    assert full["layout"]["current"] == "priced_groups"
    assert [c["layout"] for c in full["layout"]["candidates"]][:2] == ["priced_groups", ""]
    assert [l["lineType"] for l in full["lines"]][:3] == ["item", "note", "note"]

    as_is = editor.post(f"{base}/layout", json={"layout": ""}).json()     # read as transcribed: parts become items again
    assert [l["lineType"] for l in as_is["lines"]][:3] == ["item", "item", "item"]
    assert {f["code"] for f in as_is["findings"]} == {"MISSING"}
    assert editor.post(f"{base}/layout", json={"layout": "bogus"}).status_code == 400
    back = editor.post(f"{base}/layout", json={"layout": "priced_groups"}).json()
    assert not back["findings"]
    assert editor.post(f"{base}/verify").status_code == 200              # teaches Netcom's layout

    code2 = _new_request(editor, title="Mở rộng mạng FL10")["code"]
    q2 = _upload(editor, code2, "Netcom", _xlsx(ROWS)).json()["quotations"][0]
    assert q2["message"].count("đã ghi nhớ") == 1

    lines = editor.get(f"/api/spend/quotes/{code2}/quotations/{q2['id']}").json()
    body = {"rowVersion": lines["rowVersion"], "currency": "VND", "lines": [
        {"lineType": l["lineType"], "description": l["description"], "qty": l["qty"], "unitPrice": l["unitPrice"],
         "amount": l["amount"]} for l in lines["lines"]]}
    edited = editor.put(f"/api/spend/quotes/{code2}/quotations/{q2['id']}", json=body).json()
    assert "layout" not in edited                                         # edited by hand: nothing to re-apply
    r = editor.post(f"/api/spend/quotes/{code2}/quotations/{q2['id']}/layout", json={"layout": ""})
    assert r.status_code == 409


# ---------------------------------------------------------------- B5: PDF with a text layer
def _pdf(rows):
    from weasyprint import HTML
    cells = "".join("<tr>" + "".join(f"<td>{'' if c is None else c}</td>" for c in r) + "</tr>" for r in rows)
    return HTML(string=f"<table style='border-collapse:collapse' border='1'>{cells}</table>"
                       "<style>td{border:1px solid #000;padding:2px}</style>").write_pdf()


def test_pdf_text_layer_is_read_without_ai(editor):
    pytest.importorskip("pdfplumber")
    rows = [[f"{c:,}".replace(",", ".") if isinstance(c, int) else c for c in r] for r in ROWS]
    ex = qm.read_pdf(_pdf(rows))
    assert ex.subtotal == D(210_000_000) and [l.seq for l in ex.lines][:2] == ["I", None]
    code = _new_request(editor)["code"]
    q = _upload(editor, code, "PdfCo", _pdf(rows), name="bao-gia.pdf").json()["quotations"][0]
    assert q["method"] == "pdf" and q["computedSubtotal"] == 210_000_000 and not q["findings"]
    assert qm.read_pdf(b"%PDF-1.7\n% not a real pdf").lines == []


def test_learned_layouts_page_lists_and_forgets(editor):
    code = _new_request(editor)["code"]
    q = _upload(editor, code, "Learnco", _xlsx(ROWS)).json()["quotations"][0]
    assert editor.post(f"/api/spend/quotes/{code}/quotations/{q['id']}/verify").status_code == 200
    d = editor.get("/api/spend/quote-layouts").json()
    row = next(x for x in d["items"] if x["vendorLabel"] == "Learnco")
    assert row["shape"] == "Excel · nhóm I, II… · dòng chỉ có SL · VAT từng dòng · có dòng tổng"
    assert row["label"] == "Giá trên dòng nhóm"
    assert d["stats"]["total"] >= 1 and d["stats"]["byMethod"]["excel"]["auto"] >= 1
    assert editor.delete(f"/api/spend/quote-layouts/{row['id']}").json() == {"ok": True}
    assert all(x["id"] != row["id"] for x in editor.get("/api/spend/quote-layouts").json()["items"])
    assert editor.delete(f"/api/spend/quote-layouts/{row['id']}").status_code == 404
