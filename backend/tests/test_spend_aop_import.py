"""NS-4: importing the FAD AOP workbook into a draft budget plan (fake numbers, structure as the two real files)."""
import datetime as dt
import io
import json
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook

from app.database import SessionLocal
from app.spend import aop_import, service
from app.spend.models import BudgetPlan, BudgetPlanLine

from test_spend_opex import _cat_id, _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)

D = dt.date
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _book(rows, unit="Đvt: triệu đồng", year_col=6, header=None, sheet="Ngân sách"):
    """rows: (group | None, l8, title, value) — a str group makes a roman-numbered group row."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.cell(row=1, column=2, value=unit)
    head = header or {3: "L8 Code", 4: "Categories", year_col - 1: "Y2026 (F)", year_col: "Y2027", year_col + 1: "Y2028"}
    for c, v in head.items():
        ws.cell(row=2, column=c, value=v)
    r, roman = 3, 0
    for kind, l8, title, value in rows:
        if kind == "group":
            roman += 1
            ws.cell(row=r, column=1, value="I" * roman)
            ws.cell(row=r, column=2, value=l8)
        elif kind == "total":
            ws.cell(row=r, column=2, value="TOTAL")
            ws.cell(row=r, column=year_col, value=value)
        else:
            ws.cell(row=r, column=3, value=l8)
            ws.cell(row=r, column=4, value=title)
            ws.cell(row=r, column=year_col, value=value)
        r += 1
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


ROWS = [("group", "Information Service", None, None), ("row", "L8-001", "Hợp đồng năm", 132),
        ("group", "Depreciation IT", None, None), ("row", "L8-900", "Khấu hao máy chủ", 50),
        ("group", "NEW INVESTMENT 2027", None, None), ("row", "L8-700, L8-701", "Mua mới switch", 33), ("row", "L8-001", "Mã lặp", 7.7),
        ("row", None, "Dòng không mã", 99), ("total", None, None, 999)]


# ---------------------------------------------------------------- parser
def test_parse_million_unit_groups_codes_total():
    p = aop_import.parse(_book(ROWS), 2027)
    assert p["unit"] == 10 ** 6
    assert [(g["name"], g["kind"], g["defaultSkip"]) for g in p["groups"]] == [
        ("Information Service", "opex", False), ("Depreciation IT", "opex", True), ("NEW INVESTMENT 2027", "capex", False)]
    assert [(r["row"], r["l8"], r["value"], r["group"]) for r in p["rows"]] == [
        (4, ["L8-001"], Decimal(132), "Information Service"), (6, ["L8-900"], Decimal(50), "Depreciation IT"),
        (8, ["L8-700", "L8-701"], Decimal(33), "NEW INVESTMENT 2027"), (9, ["L8-001"], Decimal("7.7"), "NEW INVESTMENT 2027")]
    assert p["skipped"] == {"noCode": 1, "total": 1} and p["errors"] == []


def test_parse_dong_unit_and_year_column_elsewhere():
    p = aop_import.parse(_book([("group", "Network", None, None), ("row", "N1", "Switch", 1_500_000_000)], unit="Đvt: đồng", year_col=8), 2027)
    assert p["unit"] == 1 and p["rows"][0]["value"] == Decimal(1_500_000_000)
    assert aop_import.parse(_book([("group", "Network", None, None), ("row", "N1", "Switch", 2)], unit="Đvt: tỷ đồng"), 2027)["unit"] == 10 ** 9
    assert aop_import.parse(_book([("group", "Network", None, None), ("row", "N1", "Switch", 2)], unit="Báo cáo"), 2027)["unit"] is None


def test_parse_text_in_year_cell_is_a_row_error():
    p = aop_import.parse(_book([("group", "Network", None, None), ("row", "N1", "A", 5), ("row", "N2", "B", "n/a")]), 2027)
    assert [r["row"] for r in p["rows"]] == [4] and "Dòng 5" in p["errors"][0]


@pytest.mark.parametrize("book, text", [
    (_book(ROWS, header={3: "L8 Code", 4: "Categories", 5: "Y2026 (F)", 6: "Y2028"}), "Không thấy cột Y2027"),
    (_book(ROWS, header={3: "L8 Code", 4: "Categories", 5: "Y2027", 6: "Y2027"}), "2 cột Y2027"),
    (_book(ROWS, header={5: "Y2027"}), "L8 Code"),
    (_book(ROWS, sheet="Khác"), "sheet"),
    (_book([("group", "Network", None, None), ("row", "N1", "Switch", None), ("row", "N2", "Switch", 0)]), "lưu lại"),
])
def test_parse_rejects_unusable_files(book, text):
    with pytest.raises(aop_import.AopError) as e:
        aop_import.parse(book, 2027)
    assert text in str(e.value)


def test_net_of_gross_half_up():
    assert service.net_of(Decimal(110), Decimal(10)) == 100 and service.net_of(Decimal(108), Decimal(8)) == 100
    assert service.net_of(Decimal(100), Decimal(10)) == 91 and service.net_of(Decimal(55), Decimal(0)) == 55     # 90,9 -> 91


# ---------------------------------------------------------------- API
def _yearly(c):
    r = c.post("/api/spend/opex", json=_opex(title="Hợp đồng năm", startDate="2026-07-01", endDate="2027-06-30", amountNet=100_000_000, assets=[]))
    assert r.status_code == 200, r.text
    return r.json()


def _plan(c, year=2027):
    r = c.post("/api/spend/plans", json={"fiscalYear": year, "upliftPct": 0})
    assert r.status_code == 200, r.text
    return r.json()


def _preview(c, plan, data, **form):
    return c.post(f"/api/spend/plans/{plan['id']}/import-fad/preview", files={"file": ("aop.xlsx", data, XLSX)}, data=form)


def _commit(c, plan, data, pv, rows=None, **extra):
    ch = {"sha256": pv["sha256"], "rowVersion": pv["rowVersion"], "unit": pv["unit"], "rows": rows or {}, **extra}
    return c.post(f"/api/spend/plans/{plan['id']}/import-fad/commit", files={"file": ("aop.xlsx", data, XLSX)}, data={"choices": json.dumps(ch)})


ONE = _book([("group", "Information Service", None, None), ("row", "L8-001", "Hợp đồng năm", 132)])


def test_preview_suggests_the_split_opex_by_title_and_totals(admin):
    _yearly(admin)
    plan = _plan(admin)
    r = _preview(admin, plan, ONE)
    assert r.status_code == 200, r.text
    pv = r.json()
    (row,) = pv["rows"]
    assert (pv["unit"], row["amountNet"], row["defaultAction"], row["suggestRule"]) == (10 ** 6, 120_000_000, "ico", "title")
    assert len(row["suggest"]) == 2                                   # committed + renewal lines of one Opex
    assert pv["totals"]["fad"] == 120_000_000 and pv["totals"]["ico"] == 49_589_041 + 50_273_224
    assert (pv["replaceCount"], pv["scaleWarning"]) == (0, False)
    assert _preview(admin, plan, ONE, unit=1).json()["rows"][0]["amountNet"] == 120     # unit chosen by the user wins


def test_commit_ico_splits_by_base_net_and_reimport_is_stable(admin):
    _yearly(admin)
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    out = _commit(admin, plan, ONE, pv).json()
    lines = {l["source"]: l for l in out["lines"]}
    assert (lines["committed"]["amountNet"], lines["renewal"]["amountNet"]) == (59_588_924, 60_411_076)
    assert sum(l["amountNet"] for l in lines.values()) == 120_000_000
    assert all(l["amountMode"] == "manual" and l["l8Code"] == "L8-001" for l in lines.values())
    assert out["imported"] == {"added": 0, "updated": 2, "reset": 0, "skipped": 0, "replaced": 0}
    # second round: the lines carry the code now, suggestion by l8 code
    pv2 = _preview(admin, plan, ONE).json()
    assert pv2["rows"][0]["suggestRule"] == "l8" and pv2["totals"]["icoReceived"] == 120_000_000
    again = _commit(admin, plan, ONE, pv2).json()
    assert (len(again["lines"]), again["summary"]["total"]) == (len(out["lines"]), out["summary"]["total"])


def test_commit_fad_lines_replace_and_survive_refresh(admin):
    cat = _cat_id()
    plan = _plan(admin)
    book = _book(ROWS)
    pv = _preview(admin, plan, book).json()
    assert [r["defaultAction"] for r in pv["rows"]] == ["fad", "skip", "fad", "fad"]            # Depreciation skipped
    out = _commit(admin, plan, book, pv, categories={"Information Service": cat, "NEW INVESTMENT 2027": cat}).json()
    fad = [l for l in out["lines"] if l["source"] == "fad"]
    assert [(l["kind"], l["baseNet"], l["amountNet"], l["amountMode"], l["vatPct"], l["startDate"], l["l8Code"]) for l in fad] == [
        ("opex", 120_000_000, 120_000_000, "auto", 10.0, "2027-01-01", "L8-001"),
        ("capex", 30_000_000, 30_000_000, "auto", 10.0, "2027-01-01", "L8-700, L8-701"),
        ("capex", 7_000_000, 7_000_000, "auto", 10.0, "2027-01-01", "L8-001")]
    assert out["imported"] == {"added": 3, "updated": 0, "reset": 0, "skipped": 1, "replaced": 0}
    assert out["summary"]["bySource"]["fad"] == 157_000_000 * 11 // 10
    ref = admin.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    assert [l["id"] for l in ref["lines"] if l["source"] == "fad"] == [l["id"] for l in fad] and ref["summary"]["staleCount"] == 0
    # importing again replaces, never doubles
    pv = _preview(admin, plan, book).json()
    assert pv["replaceCount"] == 3
    out = _commit(admin, plan, book, pv, categories={"Information Service": cat, "NEW INVESTMENT 2027": cat}).json()
    assert len([l for l in out["lines"] if l["source"] == "fad"]) == 3 and out["imported"]["replaced"] == 3
    # a fad line can be edited and deleted like a typed one
    line = next(l for l in out["lines"] if l["source"] == "fad")
    r = admin.put(f"/api/spend/plans/{plan['id']}/lines/{line['id']}", json={"title": "Đổi tên", "baseNet": 90_000_000})
    assert r.status_code == 200 and next(l for l in r.json()["lines"] if l["id"] == line["id"])["amountNet"] == 90_000_000
    assert admin.delete(f"/api/spend/plans/{plan['id']}/lines/{line['id']}").status_code == 200


def test_fad_for_a_row_with_target_and_missing_category_are_refused(admin):
    _yearly(admin)
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    assert pv["rows"][0]["locked"] is False                                       # a title match is only a default
    assert _commit(admin, plan, ONE, pv).status_code == 200
    pv = _preview(admin, plan, ONE).json()                                        # now the lines carry the code
    assert pv["rows"][0]["locked"] is True
    r = _commit(admin, plan, ONE, pv, rows={"4": {"action": "fad", "target": []}})
    assert r.status_code == 400 and "trùng số" in r.json()["detail"]
    other = _book([("group", "Network", None, None), ("row", "ZZ-1", "Không giống gì cả", 20)])
    pv = _preview(admin, plan, other).json()
    assert pv["rows"][0]["defaultAction"] == "fad" and pv["groups"][0]["categoryId"] is None
    assert _commit(admin, plan, other, pv).status_code == 400                     # no category for the group
    assert _commit(admin, plan, other, pv, categories={"Network": _cat_id()}).status_code == 200


def test_ico_target_must_belong_to_the_plan_and_have_usable_lines(admin):
    _yearly(admin)
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    assert _commit(admin, plan, ONE, pv, rows={"4": {"action": "ico", "target": [10 ** 6]}}).status_code == 400
    ids = pv["rows"][0]["suggest"]
    for i in ids:
        admin.put(f"/api/spend/plans/{plan['id']}/lines/{i}", json={"included": False, "note": "bỏ"})
    r = _commit(admin, plan, ONE, _preview(admin, plan, ONE).json(), rows={"4": {"action": "ico", "target": ids}})
    assert r.status_code == 400 and "không có dòng nào" in r.json()["detail"]


def test_scale_needs_confirmation(admin):
    _yearly(admin)
    plan = _plan(admin)
    big = _book([("group", "Information Service", None, None), ("row", "L8-001", "Hợp đồng năm", 5000)])
    pv = _preview(admin, plan, big).json()
    assert pv["scaleWarning"] is True
    r = _commit(admin, plan, big, pv)
    assert r.status_code == 400 and "lệch" in r.json()["detail"]
    assert _commit(admin, plan, big, pv, confirmScale=True).status_code == 200


def test_suggestion_from_last_years_plan_code(admin):
    o = _yearly(admin)
    prev = _plan(admin, 2026)
    db = SessionLocal()
    try:
        line = db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == prev["id"], BudgetPlanLine.source == "committed").first()
        assert line and line.source_id
        line.l8_code = "OLD-77"
        db.commit()
    finally:
        db.close()
    plan = _plan(admin)
    book = _book([("group", "Information Service", None, None), ("row", "OLD-77", "Tên khác hẳn", 100)])
    (row,) = _preview(admin, plan, book).json()["rows"]
    assert row["suggestRule"] == "previous" and len(row["suggest"]) == 2 and o["code"]


def test_revise_keeps_l8_code_and_excel_shows_it(admin):
    cat = _cat_id()
    plan = _plan(admin)
    book = _book([("group", "Information Service", None, None), ("row", "L8-001", "Khoản mới", 10)])
    out = _commit(admin, plan, book, _preview(admin, plan, book).json(), categories={"Information Service": cat}).json()
    assert admin.post(f"/api/spend/plans/{plan['id']}/submit", json={"rowVersion": out["rowVersion"]}).status_code == 200
    ok = admin.post(f"/api/spend/plans/{plan['id']}/approve").json()
    new = admin.post(f"/api/spend/plans/{plan['id']}/revise").json()
    assert [l["l8Code"] for l in new["lines"] if l["source"] == "fad"] == ["L8-001"] and ok["status"] == "approved"
    x = admin.get(f"/api/spend/plans/{new['id']}/export.xlsx")
    assert x.status_code == 200
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(x.content))["Chi tiết"]
    assert ws.cell(row=4, column=17).value == "Mã L8" and "L8-001" in [c.value for c in ws["Q"]]
    assert ws.cell(row=4, column=18).value == "Đề mục FAD" and "Information Service" in [c.value for c in ws["R"]]
    assert [(l["fadGroup"], l["fadOrder"]) for l in new["lines"] if l["source"] == "fad"] == [("Information Service", 1)]


def test_permissions_and_states(app_, admin):
    _yearly(admin)
    plan = _plan(admin)
    viewer = _login(app_, "viewer1")
    assert _preview(viewer, plan, ONE).status_code == 403
    pv = _preview(admin, plan, ONE)
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    bad = {**pv, "sha256": "0" * 64}
    assert _commit(admin, plan, ONE, bad).status_code == 409                          # another file than the one previewed
    assert _commit(admin, plan, ONE, {**pv, "rowVersion": pv["rowVersion"] - 1}).status_code == 409
    r = admin.post(f"/api/spend/plans/{plan['id']}/import-fad/preview", files={"file": ("a.xlsx", b"hello", XLSX)})
    assert r.status_code == 415
    admin.post(f"/api/spend/plans/{plan['id']}/submit", json={})
    assert _preview(admin, plan, ONE).status_code == 409                              # submitted: not a draft any more
    assert db_plan_status(plan["id"]) == "submitted"


def db_plan_status(pid):
    db = SessionLocal()
    try:
        return db.get(BudgetPlan, pid).status
    finally:
        db.close()


def _lines(out):
    return {l["id"]: l for l in out["lines"]}


def test_retarget_puts_the_old_target_back_to_auto(admin):
    """Gate 2 F1: moving a code to another line must not leave the FAD amount on both."""
    _yearly(admin)
    other = admin.post("/api/spend/opex", json=_opex(title="Thuê kênh truyền", startDate="2027-01-01", endDate="2027-12-31",
                                                      amountNet=80_000_000, assets=[])).json()
    assert other["id"]
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    first = _lines(_commit(admin, plan, ONE, pv).json())
    old_ids = pv["rows"][0]["suggest"]
    new_id = next(i for i, l in first.items() if l["title"] == "Thuê kênh truyền")
    pv = _preview(admin, plan, ONE).json()
    out = _commit(admin, plan, ONE, pv, rows={"4": {"action": "ico", "target": [new_id]}}).json()
    got = _lines(out)
    assert out["imported"]["reset"] == 2 and got[new_id]["amountNet"] == 120_000_000 and got[new_id]["l8Code"] == "L8-001"
    assert all(got[i]["amountMode"] == "auto" and got[i]["l8Code"] is None for i in old_ids)
    assert sum(got[i]["amountNet"] for i in old_ids) == 49_589_041 + 50_273_224             # back to the Opex's own amount
    # moving it to a FAD line resets the same way
    pv = _preview(admin, plan, ONE).json()
    out = _commit(admin, plan, ONE, pv, rows={"4": {"action": "skip"}})
    assert out.status_code == 200 and _lines(out.json())[new_id]["l8Code"] == "L8-001"     # skipped row: left as it is


def test_duplicate_code_reimport_is_stable(admin):
    """Gate 2 F3: a code on two FAD rows is never an l8 suggestion, so importing again gives the same plan."""
    cat = _cat_id()
    _yearly(admin)
    plan = _plan(admin)
    book = _book([("group", "Information Service", None, None), ("row", "L8-001", "Hợp đồng năm", 132),
                  ("group", "Network", None, None), ("row", "L8-001", "Không giống gì cả", 7.7)])
    cats = {"Network": cat, "Information Service": cat}
    pv = _preview(admin, plan, book).json()
    assert [r["defaultAction"] for r in pv["rows"]] == ["ico", "fad"]
    first = _commit(admin, plan, book, pv, categories=cats).json()
    pv = _preview(admin, plan, book).json()
    assert [(r["defaultAction"], r["suggest"] != [], r["suggestRule"]) for r in pv["rows"]] == [("ico", True, "title"), ("ico", False, None)]
    assert _commit(admin, plan, book, pv, categories=cats).status_code == 400                  # the user has to pick for row 6
    again = _commit(admin, plan, book, pv, categories=cats, rows={"6": {"action": "fad", "target": []}}).json()
    amounts = lambda o: sorted((l["source"], l["amountNet"]) for l in o["lines"])  # noqa: E731
    assert amounts(again) == amounts(first) and ("fad", 7_000_000) in amounts(again)


def test_scale_check_uses_the_file_total_not_the_choices(admin):
    """Gate 2 F4: skipping rows must not trip a scale check the preview did not show."""
    _yearly(admin)
    plan = _plan(admin)
    book = _book([("group", "Information Service", None, None), ("row", "L8-001", "Hợp đồng năm", 120), ("row", "X-2", "Khác", 5)])
    pv = _preview(admin, plan, book).json()
    assert pv["scaleWarning"] is False
    assert _commit(admin, plan, book, pv, rows={"4": {"action": "skip"}, "5": {"action": "skip"}}).status_code == 200


@pytest.mark.parametrize("rows, extra", [({"4": [1]}, {}), ({"4": "ico"}, {}), ({"4": {"action": "ico", "target": "12"}}, {}),
                                         ({"4": {"action": "ico", "target": [True]}}, {}), ({}, {"rowVersion": float("inf")})])
def test_bad_choice_types_are_400(admin, rows, extra):
    _yearly(admin)
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    assert _commit(admin, plan, ONE, pv, rows=rows, **extra).status_code == 400


def test_roman_looking_cell_with_a_code_is_a_data_row():
    wb = load_workbook(io.BytesIO(_book([("group", "Network", None, None), ("row", "N1", "Switch", 5)])))
    wb.active.cell(row=4, column=1, value="C")                    # column A of the data row looks like a roman numeral
    buf = io.BytesIO()
    wb.save(buf)
    p = aop_import.parse(buf.getvalue(), 2027)
    assert [r["l8"] for r in p["rows"]] == [["N1"]]


def test_gross_turns_net_at_the_vat_of_each_target_line(admin):
    """FAD numbers are after VAT: each ICO line takes its gross share back to net at its own VAT (8 % here, 10 % for new lines)."""
    _yearly(admin)
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    ids = pv["rows"][0]["suggest"]
    for i in ids:
        assert admin.put(f"/api/spend/plans/{plan['id']}/lines/{i}", json={"vatPct": 8}).status_code == 200
    pv = _preview(admin, plan, ONE).json()
    assert (pv["vatPct"], pv["rows"][0]["amountNet"]) == (10.0, 120_000_000)        # shown at the new-line VAT
    got = _lines(_commit(admin, plan, ONE, pv).json())
    assert [got[i]["amountNet"] for i in ids] == [60_692_422, 61_529_800]          # 65.547.816 / 1,08 + 66.452.184 / 1,08 = 132 tr / 1,08


def _set(line_id, **cols):
    db = SessionLocal()
    try:
        line = db.get(BudgetPlanLine, line_id)
        for k, v in cols.items():
            setattr(line, k, v)
        db.commit()
    finally:
        db.close()


def test_base_changed_target_takes_the_fad_amount_and_gone_line_blocks(admin):
    """Gate 2 v2 F1: a line flagged "base changed" is still a target (flag cleared); a line whose source is gone blocks."""
    from app.spend import budget_plan as bp
    _yearly(admin)
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    ids = pv["rows"][0]["suggest"]
    _commit(admin, plan, ONE, pv)
    for i in ids:
        _set(i, stale=True, detail=bp.BASE_CHANGED)
    pv = _preview(admin, plan, ONE).json()
    assert pv["rows"][0]["suggest"] == ids and pv["rows"][0]["locked"] is True
    out = _commit(admin, plan, ONE, pv).json()
    got = _lines(out)
    assert [got[i]["amountNet"] for i in ids] == [59_588_924, 60_411_076] and not any(got[i]["stale"] for i in ids)
    assert out["summary"]["total"] == 132_000_000
    _set(ids[0], stale=True, detail="nguồn không còn")
    r = _commit(admin, plan, ONE, _preview(admin, plan, ONE).json())
    assert r.status_code == 400 and "không còn nguồn" in r.json()["detail"]


def test_repeated_code_paired_by_hand_is_not_silently_moved(admin):
    """Gate 2 v2 F2: a repeated code on an ICO line (paired by hand, title unlike) defaults to 'ico' with no target."""
    cat = _cat_id()
    _yearly(admin)
    plan = _plan(admin)
    book = _book([("group", "Information Service", None, None), ("row", "L8-001", "Tên lạ một", 99),
                  ("group", "Network", None, None), ("row", "L8-001", "Tên lạ hai", 11)])
    cats = {"Network": cat, "Information Service": cat}
    pv = _preview(admin, plan, book).json()
    assert [r["defaultAction"] for r in pv["rows"]] == ["fad", "fad"]
    x = pv["lines"][0]["id"]
    first = _commit(admin, plan, book, pv, categories=cats, rows={"4": {"action": "ico", "target": [x]}}).json()
    pv = _preview(admin, plan, book).json()
    assert [(r["defaultAction"], r["suggest"]) for r in pv["rows"]] == [("ico", []), ("ico", [])]
    assert _commit(admin, plan, book, pv, categories=cats).status_code == 400
    again = _commit(admin, plan, book, pv, categories=cats, rows={"4": {"action": "ico", "target": [x]}, "6": {"action": "fad", "target": []}}).json()
    assert again["summary"]["total"] == first["summary"]["total"] and again["imported"]["reset"] == 0


# ---------------------------------------------------------------- FG: plan lines grouped by FAD heading
def test_fad_lines_carry_heading_and_its_place_in_the_file(admin):
    cat = _cat_id()
    plan = _plan(admin)
    long = "H" * 300
    book = _book(ROWS + [("group", long, None, None), ("row", "L8-990", "Dòng dưới đề mục dài", 1)])
    pv = _preview(admin, plan, book).json()
    out = _commit(admin, plan, book, pv, categories={"Information Service": cat, "NEW INVESTMENT 2027": cat, long: cat},
                  confirmScale=True).json()
    fad = [(l["l8Code"], l["fadGroup"], l["fadOrder"]) for l in out["lines"] if l["source"] == "fad"]
    assert fad == [("L8-001", "Information Service", 1), ("L8-700, L8-701", "NEW INVESTMENT 2027", 3),
                   ("L8-001", "NEW INVESTMENT 2027", 3), ("L8-990", "H" * 255, 4)]          # heading cut to the column size


def test_ico_line_takes_the_heading_that_gave_it_most_then_follows_later_files(admin):
    _yearly(admin)
    plan = _plan(admin)
    big = "B" * 300
    two = _book([("row", "L8-000", "Hợp đồng năm", 500), ("group", "Small", None, None), ("row", "L8-001", "Hợp đồng năm", 10),
                 ("group", big, None, None), ("row", "L8-002", "Hợp đồng năm", 100)])
    pv = _preview(admin, plan, two).json()
    ids = pv["rows"][0]["suggest"]
    pick = {"action": "ico", "target": ids}
    out = _commit(admin, plan, two, pv, rows={"3": pick, "5": pick, "7": pick}, confirmScale=True).json()
    got = _lines(out)
    assert sum(got[i]["amountNet"] for i in ids) == 554_545_455        # 610 tr after VAT → net at 10 %
    # 100 tr beats 10 tr; the 500 tr above the first heading has no heading to give
    assert {(got[i]["fadGroup"], got[i]["fadOrder"]) for i in ids} == {("B" * 255, 3)}
    # a later file that skips those rows: the heading is still there → its new place; heading gone → no heading
    moved = _book([("group", big, None, None), ("row", "L8-002", "Hợp đồng năm", 100)])
    out = _commit(admin, plan, moved, _preview(admin, plan, moved).json(), rows={"4": {"action": "skip"}}, confirmScale=True).json()
    got = _lines(out)
    assert {(got[i]["fadGroup"], got[i]["fadOrder"]) for i in ids} == {("B" * 255, 1)}
    gone = _book([("group", "Other", None, None), ("row", "L8-555", "Khác", 100)])
    out = _commit(admin, plan, gone, _preview(admin, plan, gone).json(), rows={"4": {"action": "skip"}}, confirmScale=True).json()
    got = _lines(out)
    assert {(got[i]["fadGroup"], got[i]["fadOrder"]) for i in ids} == {(None, None)}


def test_reset_line_loses_its_heading(admin):
    _yearly(admin)
    admin.post("/api/spend/opex", json=_opex(title="Thuê kênh truyền", startDate="2027-01-01", endDate="2027-12-31",
                                             amountNet=80_000_000, assets=[]))
    plan = _plan(admin)
    pv = _preview(admin, plan, ONE).json()
    first = _lines(_commit(admin, plan, ONE, pv).json())
    old_ids = pv["rows"][0]["suggest"]
    assert all(first[i]["fadGroup"] == "Information Service" for i in old_ids)
    new_id = next(i for i, l in first.items() if l["title"] == "Thuê kênh truyền")
    got = _lines(_commit(admin, plan, ONE, _preview(admin, plan, ONE).json(), rows={"4": {"action": "ico", "target": [new_id]}}).json())
    assert all(got[i]["fadGroup"] is None and got[i]["fadOrder"] is None for i in old_ids)
    assert (got[new_id]["fadGroup"], got[new_id]["fadOrder"]) == ("Information Service", 1)
