"""When a backup disk pool fills up (N-03): high-water and 100 % ETA with a Vietnam date, usage trend first, catalog fallback,
the NAS what-if and the brief / PDF / Excel reading the same numbers."""
import datetime as dt
import io

from app.backup import analysis, brief as B, offload as off
from test_backup_offload import NOW, TH, UNITS, img, pool
from test_backup_report import _demo_rep, _dr, _tech

TIB = 1024 ** 4


def test_fill_eta_numbers_and_vietnam_dates():
    f = analysis.fill_eta(70, 100, 90, 0.5, NOW, "history")           # NOW = 30/11/2026 03:00 UTC = 10:00 in Vietnam
    assert (f["daysToHwm"], f["dateHwm"], f["daysToFull"], f["dateFull"]) == (40, "2027-01-09", 60, "2027-01-29")
    assert (f["source"], f["confidence"], f["perDayTB"]) == ("history", "cao", 0.5)
    late = analysis.fill_eta(70, 100, 90, 0.5, dt.datetime(2026, 11, 30, 20, 0), "history")      # 03:00 on 1/12 in Vietnam: the date moves a day
    assert late["dateHwm"] == "2027-01-10"
    assert analysis.fill_label(f) == "40 ngày (09/01/2027)" and analysis.fill_label(f, "Full") == "60 ngày (29/01/2027)"
    over = analysis.fill_eta(95, 100, 90, 0.5, NOW, "history")        # already past high-water: 0 days
    assert (over["daysToHwm"], over["daysToFull"]) == (0, 10)


def test_fill_eta_no_rate_flat_and_beyond_three_years():
    assert analysis.fill_eta(70, 100, 90, None, NOW)["note"] == "Chưa đủ dữ liệu để ước tính"
    f = analysis.fill_eta(70, 100, 90, -0.2, NOW, "history")
    assert f["note"] == "Không tăng (ổn định / đang giảm)" and f["daysToFull"] is None
    slow = analysis.fill_eta(70, 100, 90, 0.01, NOW, "history")       # 3.000 days to 100 %, 2.000 to high-water: both past 3 years
    assert slow["daysToFull"] is None and slow["daysToHwm"] is None and slow["note"] == "Không đầy trong 3 năm"
    assert analysis.fill_label(slow) == "Không đầy trong 3 năm"


def _rows(history, catalog=None, used=50.0):
    latest = [{"nbuKey": "n1", "name": "dp", "storageType": "PureDisk", "totalBytes": 100 * TIB, "usedBytes": used * TIB,
               "freeBytes": 0, "highWaterPct": 98.0, "state": "UP", "capturedAt": NOW}]
    hist = [{**latest[0], "usedBytes": u * TIB, "capturedAt": NOW - dt.timedelta(days=10 - d)} for d, u in enumerate(history)]
    calls = []

    def cat():
        calls.append(1)
        return catalog or {}
    return analysis.storage_table(latest, hist, TH, NOW, cat)[0][0], calls


def test_catalog_fallback_when_the_usage_trend_is_flat_or_missing():
    cat = {("n1", "dp"): (100.0, 6.0)}                               # 100 TB logic alive, 6 TB written in 30 days, pool uses 50 TB -> factor 0,5
    r, calls = _rows([50.0] * 11, cat)
    assert (r["fill"]["source"], r["fill"]["confidence"], r["fill"]["perDayTB"]) == ("catalog", "thấp", 0.1) and len(calls) == 1
    assert (r["fill"]["daysToHwm"], r["fill"]["daysToFull"]) == (480, 500)          # (98 - 50) / 0,1 ; (100 - 50) / 0,1
    h, calls = _rows([40.0 + d for d in range(11)], cat, used=50.0)  # growing trend: catalog is not even read
    assert (h["fill"]["source"], h["fill"]["confidence"], h["fill"]["perDayTB"], calls) == ("history", "cao", 1.0, [])
    assert h["fill"]["daysToHwm"] == 48 and h["fill"]["daysToFull"] == 50


def test_no_rate_at_all_gives_a_reason():
    r, _ = _rows([50.0], {})                                         # one point, empty catalog
    assert r["fill"]["source"] is None and r["fill"]["note"] == "Chưa đủ dữ liệu để ước tính"
    r, _ = _rows([50.0 - d for d in range(11)], {})                  # shrinking, empty catalog
    assert r["fill"]["note"] == "Không tăng (ổn định / đang giảm)"


def test_catalog_growth_counts_each_pool_once_and_only_new_images():
    old = img("A", 10, [("stu-a1", 40), ("stu-a2", 40)])             # two copies, same pool: counted once
    new = img("A", 6, [("stu-b", 40)])
    stamp = lambda x, days: (*x, NOW - dt.timedelta(days=days))      # noqa: E731
    g = off.catalog_growth([stamp(old, 90), stamp(new, 5), stamp(img("A", 3, [("stu-tape", 9)]), 1)], UNITS, NOW)
    assert g == {("nbu", "poolA"): (10.0, 0.0), ("nbu", "poolB"): (6.0, 6.0)}      # the tape copy has no pool


def test_nas_what_if_gives_the_100_percent_date_as_is_and_to_be():
    p = pool("poolA", "PureDisk", 100, 80, growth=1.0)
    p["fill"] = analysis.fill_eta(80, 100, 98, 1.0, NOW, "history")
    r = off.simulate([p], UNITS, [img("A", 50, [("stu-a1", 40)]), img("B", 150, [("stu-a2", 40)])], {("nbu", "A")}, TH, NOW)
    t = r["pools"][0]["toBe"]
    assert (r["pools"][0]["asIs"]["fill"]["daysToFull"], t["fillLow"]["daysToFull"], t["fillHigh"]["daysToFull"]) == (20, 53, 93)   # 40 / 0,75 ; 70 / 0,75
    assert (t["fillHigh"]["dateFull"], t["fillHigh"]["source"]) == ("2027-03-03", "history")
    c = dict(p, fill=analysis.fill_eta(80, 100, 98, 0.4, NOW, "catalog"), growthTBPerDay=None)     # no usage trend: to-be reuses the catalog rate
    t = off.simulate([c], UNITS, [img("A", 50, [("stu-a1", 40)]), img("B", 150, [("stu-a2", 40)])], {("nbu", "A")}, TH, NOW)["pools"][0]["toBe"]
    assert t["growthKnown"] and t["growthTBPerDay"] == 0.3 and t["fillHigh"]["source"] == "catalog" and t["fillHigh"]["confidence"] == "thấp"


def test_brief_pdf_and_excel_print_the_same_estimate():
    from openpyxl import load_workbook
    from app import excel_backup
    f = analysis.fill_eta(95, 100, 98, 0.5, NOW, "catalog")
    store = [{"name": "pool", "usedPct": 95.0, "usedTB": 95.0, "totalTB": 100.0, "daysToFull": None, "status": "crit", "fill": f}]
    rep = _demo_rep(30)
    rep["storage"] = [{**rep["storage"][0], "usedPct": 95.0, "usedTB": 95.0, "totalTB": 100.0, "status": "crit", "statusLabel": "Sắp đầy", "fill": f}]
    brief = B.backup_brief({**rep, "storage": store}, _dr(), no_system=0)
    card = next(c for c in brief["proposals"] if c["key"].startswith("store"))
    hwm, full = analysis.fill_label(f), analysis.fill_label(f, "Full")
    assert hwm in card["meaning"] and full in card["meaning"] and "theo catalog" in card["meaning"]
    assert brief["details"]["storage"][0]["daysToFull"] == 6 and brief["details"]["storage"][0]["fill"] == f
    html = _tech(rep, _dr())[1]
    assert hwm in html and full in html
    ws = load_workbook(io.BytesIO(excel_backup.build_backup_xlsx(rep, [], [], "Tất cả")))["Storage"]
    cells = {c.value for row in ws.iter_rows() for c in row if c.value is not None}
    assert {hwm, full, 10} <= cells
