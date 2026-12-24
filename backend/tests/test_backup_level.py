"""U-01: one object, one level. A disk pool is the worse of "% used" and "days to the high-water mark" (with the reason), and the
page data, brief, PDF and Excel read that level; the report prints the 4 levels, never the old free-text labels."""
import datetime as dt
import io

from app.backup import analysis, brief as B
from test_backup_offload import NOW, TH
from test_backup_report import _demo_rep, _dr, _tech

TIB = 1024 ** 4
OLD_LABELS = ("Sắp đầy", "Cần theo dõi", "Lỗi nhiều", "Có lỗi", "Lỗi liên tiếp")


def _pool_row(used=84.0, written=100.0):
    """84 % used (THEO DÕI by %), flat usage trend, catalog rate (100 TB alive, `written` TB in 30 days) -> (98 - 84) / 2,8 = 5 days."""
    latest = [{"nbuKey": "n1", "name": "msdp-pool-01", "storageType": "PureDisk", "totalBytes": 100 * TIB, "usedBytes": used * TIB,
               "freeBytes": 0, "highWaterPct": 98.0, "state": "UP", "capturedAt": NOW}]
    hist = [{**latest[0], "capturedAt": NOW - dt.timedelta(days=10 - d)} for d in range(11)]
    return analysis.storage_table(latest, hist, TH, NOW, lambda: {("n1", "msdp-pool-01"): (100.0, written)})[0][0]


def test_pool_level_is_the_worse_of_percent_and_days_to_full():
    r = _pool_row()
    assert r["usedPct"] == 84.0 and r["fill"]["daysToHwm"] == 5 and r["fill"]["source"] == "catalog"
    assert (r["status"], r["levelReason"]) == ("crit", "chạm ngưỡng dừng ghi sau 5 ngày theo catalog")       # 84 % alone would be THEO DÕI
    slow = _pool_row(written=1.0)                                                           # 0,028 TB / day: 500 days -> only the 84 % counts
    assert (slow["status"], slow["levelReason"]) == ("warn", "đã dùng 84%")
    assert analysis.storage_level(95.0, 5.0, "UP", TH) == ("crit", "đã dùng 95%; chạm ngưỡng dừng ghi sau 5 ngày")
    assert analysis.storage_level(10.0, 90.0, "UP", TH) == ("ok", None)
    assert analysis.storage_level(10.0, 90.0, "DOWN", TH) == ("crit", "pool DOWN")


def test_brief_pdf_and_excel_use_the_pool_level_and_no_old_label():
    from openpyxl import load_workbook
    from app import excel_backup
    r = _pool_row()
    rep = _demo_rep(30)
    rep["storage"] = [{**rep["storage"][0], **{k: r[k] for k in ("usedPct", "usedTB", "totalTB", "fill", "status", "levelReason", "daysToFull")}}]
    rep["kpis"] = {**rep["kpis"], "storageMaxPct": 84.0, "storageMaxLevel": "crit", "storageMaxReason": r["levelReason"]}
    brief = B.backup_brief(rep, _dr(), no_system=0)
    assert brief["details"]["storage"][0]["level"] == "crit"
    html = _tech(rep, _dr())[1]
    assert "VƯỢT NGƯỠNG" in html and "chạm ngưỡng dừng ghi sau 5 ngày theo catalog" in html
    assert not any(f"</svg>{t}</span>" in html for t in OLD_LABELS + ("Đạt",))     # a pill is a level; the old word survives only as the reason line
    ws = load_workbook(io.BytesIO(excel_backup.build_backup_xlsx(rep, [], [], "Tất cả")))["Storage"]
    cells = {c.value for row in ws.iter_rows() for c in row if c.value is not None}
    assert "VƯỢT NGƯỠNG — chạm ngưỡng dừng ghi sau 5 ngày theo catalog" in cells


def test_headline_names_the_pool_by_its_level():
    rep = _demo_rep(30)
    k = {**rep["kpis"], "storageMaxPct": 84.0, "storageMaxName": "msdp-pool-01", "storageMaxLevel": "crit", "storageMaxReason": "chạm ngưỡng dừng ghi sau 5 ngày theo catalog"}
    assert "disk pool msdp-pool-01 đã dùng 84% (chạm ngưỡng dừng ghi sau 5 ngày theo catalog)" in analysis._headline(k, TH, rep["coverage"], 7)


def test_pool_reason_counts_to_high_water_and_says_when_it_is_reached():
    assert analysis.storage_level(44.0, 0, "UP", TH, "theo catalog") == ("crit", "đã chạm ngưỡng dừng ghi")      # not "đầy sau 0 ngày" at 44 %
    assert analysis.storage_level(44.0, 0, "UP", TH, hwm=40.0) == ("crit", "đã chạm ngưỡng dừng ghi 40%")       # names the mark: 44 % alone looks low
    assert analysis.storage_level(10.0, 0.2, "UP", TH) == ("crit", "chạm ngưỡng dừng ghi sau 1 ngày")


def test_a_pool_at_its_mark_is_not_forecast_to_reach_it():
    pool = lambda used: {"nbuKey": "n", "name": "p1", "usedBytes": used * 1e12, "totalBytes": 100e12, "usedPct": float(used), "freeBytes": (100 - used) * 1e12,
                         "highWaterPct": 98.0, "state": "UP", "capturedAt": NOW}
    def finding(used):
        hist = [{**pool(used), "capturedAt": NOW - dt.timedelta(days=d), "usedBytes": (used - d) * 1e12, "usedPct": float(used - d)} for d in range(10, -1, -1)]
        rep = analysis.analyze([], [], [pool(used)], hist, None, TH, NOW)
        return next(f for f in rep["findings"] if f["area"] == "Storage")
    at, near = (str(finding(u)) for u in (99, 93))
    assert analysis.fill_eta(97.6, 100.0, 98.0, 1.0, NOW, "history")["daysToHwm"] == 1        # 0.4 day left is not "already there"
    assert analysis.fill_eta(98.0, 100.0, 98.0, 1.0, NOW, "history")["daysToHwm"] == 0
    assert "đã chạm ngưỡng dừng ghi 98%" in at and "sau ~" not in at          # 1 TB / day, 5 TB left below the mark
    assert "sau ~5 ngày" in near


def test_pool_incident_key_does_not_change_with_days_or_percent(monkeypatch):
    from app import inbox
    from app.database import SessionLocal
    from app.backup import service

    def key(title, pool="nbu1|msdp-pool-01"):
        rep = {"kpis": {}, "findings": [{"severity": "critical", "area": "Storage", "entity": "msdp-pool-01", "key": pool, "title": title, "detail": "", "action": ""}]}
        monkeypatch.setattr(service, "build_summary", lambda *a, **k: rep)
        with SessionLocal() as db:
            return [i["alertKey"] for i in inbox.backup_items(db) if "msdp-pool-01" in i["title"]]
    assert key("Disk pool msdp-pool-01 đã dùng 84%") == key("Disk pool msdp-pool-01 đã dùng 86% — chạm sau 4 ngày") != []
    assert key("Disk pool msdp-pool-01 đã dùng 84%", "nbu2|msdp-pool-01") != key("Disk pool msdp-pool-01 đã dùng 84%")      # same pool name on another NetBackup
    assert all(f["key"].endswith(f"|{f['entity']}") for f in _demo_rep(30)["findings"] if f["area"] == "Storage")
