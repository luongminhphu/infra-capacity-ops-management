"""Settings forms refuse out-of-range values with `field`, and write nothing (UI9-9)."""
from app.backup import analysis

from test_spend_opex import admin, app_  # noqa: F401  (fixtures)


def test_check_thresholds_range_and_order():
    th = analysis.BackupThresholds()
    assert analysis.check_thresholds(th) is None
    th.success_target_pct = 500
    assert analysis.check_thresholds(th)[0] == "success_target_pct"
    th = analysis.BackupThresholds(success_target_pct=80)
    assert analysis.check_thresholds(th, ["success_target_pct"]) == ("success_target_pct", "Tỷ lệ nghiêm trọng phải ≤ tỷ lệ mục tiêu (85 > 80).")
    assert analysis.check_thresholds(analysis.BackupThresholds(storage_warn_pct=95))[0] == "storage_crit_pct"
    assert analysis.check_thresholds(analysis.BackupThresholds(rpo_by_criticality="24,24,48"))[0] == "rpo_by_criticality"
    assert analysis.check_thresholds(analysis.BackupThresholds(rpo_hours=float("nan")))[0] == "rpo_hours"


def test_api_refuses_and_writes_nothing(admin):  # noqa: F811
    before = admin.get("/api/backup/thresholds").json()["values"]
    r = admin.put("/api/backup/thresholds", json={"success_target_pct": 500, "queued_hours": 9})
    assert (r.status_code, r.json()["field"]) == (400, "success_target_pct")
    r = admin.put("/api/backup/thresholds", json={"success_crit_pct": 99})          # above the stored target
    assert (r.status_code, r.json()["field"]) == (400, "success_crit_pct")
    assert admin.get("/api/backup/thresholds").json()["values"] == before
    out = admin.put("/api/backup/thresholds", json={"rpo_by_criticality": " 12,2.4e1 ,48,96"}).json()
    assert out["values"]["rpo_by_criticality"] == "12,24,48,96"
    admin.put("/api/backup/thresholds", json={"rpo_by_criticality": before["rpo_by_criticality"]})

    days = next(x for x in admin.get("/api/correlation/rules").json()["items"] if x["rule"] == "S02")["params"]["days"]
    for bad in (-3, None, 1.5, 9999):
        r = admin.put("/api/correlation/rules", json={"rules": {"S01": {"on": False}, "S02": {"days": bad}}})
        assert (r.status_code, r.json()["field"]) == (400, "rules.S02.days")
    items = {x["rule"]: x for x in admin.get("/api/correlation/rules").json()["items"]}
    assert items["S02"]["params"]["days"] == days and items["S01"]["on"] is True
