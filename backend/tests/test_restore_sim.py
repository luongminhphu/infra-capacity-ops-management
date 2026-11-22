"""Backup policy what-if (dr/simulate): sample NetBackup_Policy_A_B_VM600GB.xlsx — VM 600 GB, 2 % change a day."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest

from app.dr import simulate as S

AT = dt.datetime(2026, 11, 20, 17)            # 00:00 21/11 Việt Nam: end of 20/11
POLICY_A = [{"name": "full-monthly", "type": "FULL", "nth": 1, "weekday": 4, "start": "22:00", "retentionDays": 365},
            {"name": "full-weekly", "type": "FULL", "days": [4], "start": "22:00", "retentionDays": 42},
            {"name": "incr-daily", "type": "INCR", "days": [0, 1, 2, 3, 4, 6], "start": "00:00", "retentionDays": 31}]
POLICY_B = [{"name": "Monthly-fullbackup", "type": "FULL", "monthDay": 1, "start": "21:00", "retentionDays": 365},
            {"name": "Daily-Fullbackup", "type": "FULL", "days": list(range(7)), "start": "21:00", "retentionDays": 31}]


def test_policy_a_vs_b_matches_the_sample():
    res = S.compare({"sizeGB": 600, "changePct": 2, "scenarios": [{"name": "A", "schedules": POLICY_A},
                                                                   {"name": "B", "schedules": POLICY_B}]}, AT)
    a, b = (s["summary"] for s in res["scenarios"])
    # A: Full weekly + 6 differential Incr a week → restore needs up to 7 images, 600 + 6 × 12 GB
    assert (a["maxReadGB"], a["minReadGB"], b["maxReadGB"]) == (672.0, 600.0, 600.0)
    assert (a["fullsPerYear"], a["incrementalsPerYear"], b["fullsPerYear"]) == (53, 313, 365)
    assert (a["writtenPerYearGB"], b["writtenPerYearGB"]) == (35556.0, 219000.0)       # 53 × 600 + 313 × 12; 365 × 600
    assert (a["storedGB"], b["storedGB"]) == (10512.0, 25200.0)
    assert a["rpoHours"] == 26.0 and b["rpoHours"] == 24.0                             # Fri 00:00 Incr → Fri 22:00 Full → Sun 00:00
    assert b["broken"] == 0 and a["broken"] == 2                                       # oldest Incr whose earlier Incr expired
    cal = {c["date"]: c["runs"] for c in res["scenarios"][0]["calendar"]}
    assert len(cal) == 42 and [r["schedule"] for r in cal["2026-11-06"]] == ["incr-daily", "full-monthly"]   # first Friday
    assert [r["state"] for r in cal["2026-11-22"]] == ["future"] and cal["2026-11-21"] == []


def test_short_full_retention_breaks_incrementals():
    """Full weekly kept 7 days but Incr 31 days: an Incr older than its Full's life cannot be restored."""
    scheds = [{"name": "full", "type": "FULL", "days": [5], "start": "20:00", "retentionDays": 7},
              {"name": "incr", "type": "INCR", "days": [0, 1, 2, 3, 4, 6], "start": "20:00", "retentionDays": 31}]
    s = S.compare({"sizeGB": 100, "changePct": 5, "scenarios": [{"schedules": scheds}]}, AT)["scenarios"][0]["summary"]
    assert s["restorable"] < s["points"] and s["broken"] == s["points"] - s["restorable"] > 20


def test_cumulative_grows_and_validation():
    scheds = [{"name": "full", "type": "FULL", "days": [6], "start": "20:00", "retentionDays": 14},
              {"name": "cumul", "type": "INCR", "cumulative": True, "days": [0, 1, 2], "start": "20:00", "retentionDays": 14}]
    pts = S.compare({"sizeGB": 100, "changePct": 1, "scenarios": [{"schedules": scheds}]}, AT)["scenarios"][0]["points"]
    by_day = {p["at"].date(): p for p in pts}
    assert by_day[dt.date(2026, 11, 16)]["sizeGB"] == 1.0 and by_day[dt.date(2026, 11, 18)]["sizeGB"] == 3.0
    assert by_day[dt.date(2026, 11, 18)]["images"] == 2                                # cumulative: Full + itself
    for bad, msg in [({"sizeGB": 0, "changePct": 2, "scenarios": [{"schedules": scheds}]}, "Dung lượng"),
                     ({"sizeGB": 10, "changePct": 2, "scenarios": []}, "So sánh"),
                     ({"sizeGB": 10, "changePct": 2, "scenarios": [{"schedules": [{"type": "FULL", "start": "25:00"}]}]}, "HH:MM"),
                     ({"sizeGB": 10, "changePct": 2, "scenarios": [{"schedules": [{"type": "FULL", "start": "20:00", "retentionDays": 7}]}]},
                      "ngày chạy")]:
        with pytest.raises(ValueError, match=msg):
            S.compare(bad, AT)


def test_baseline_from_real_backups_and_netbackup_schedules():
    G = 1024 ** 2
    t = lambda d: dt.datetime(2026, 11, d, 15)  # noqa: E731
    ims = [{"backupTime": t(1), "kind": "FULL", "kbytes": 500 * G}, {"backupTime": t(2), "kind": "INCR", "kbytes": 10 * G},
           {"backupTime": t(8), "kind": "FULL", "kbytes": 520 * G}, {"backupTime": t(9), "kind": "INCR", "kbytes": 13 * G},
           {"backupTime": t(10), "kind": "INCR", "kbytes": 26 * G}, {"backupTime": t(11), "kind": "INCR", "cumulative": True, "kbytes": 31.2 * G}]
    b = S.baseline(ims, vm_used_gb=700)
    # rates: 2 %, 2.5 %, 5 %, 31.2 / 520 / 3 days = 2 % → median 2.25 %; size = newest Full, not the VM disk
    assert (b["sizeGB"], b["sizeSource"], b["changePct"], b["samples"]) == (520.0, "full", 2.25, 4)
    assert S.baseline([], vm_used_gb=700) == {"sizeGB": 700.0, "sizeSource": "vm", "changePct": None, "samples": 0, "fullAt": None}
    from app.backup import client as nbu, demo_generator
    pol = next(p for p in (nbu.parse_policy(x) for x in demo_generator.policies_payload(NS(key="nbu", host="nbu.local"), ["a-prod"]))
               if p["name"] == "VM-PROD-DAILY")
    forms = {s["name"]: s for s in S.from_netbackup(pol["schedules"])}
    assert forms["Full-Weekly"]["days"] == [5] and forms["Full-Weekly"]["retentionDays"] == 35   # Saturday 20:00 VN, 5 weeks
    assert forms["Diff-Daily"]["retentionDays"] == 14 and len(forms["Diff-Daily"]["days"]) == 6
    monthly = nbu.parse_schedule({"scheduleName": "m", "backupType": "Full Backup", "scheduleType": "Calendar",
                                  "includeDates": {"recurringDaysOfWeek": ["1:7"]},
                                  "startWindow": [{"dayOfWeek": 7, "startSeconds": 79200, "durationSeconds": 3600}]}, "1 years")
    assert S.from_netbackup([monthly])[0] == {"name": "m", "type": "FULL", "cumulative": False, "start": "22:00", "retentionDays": 365,
                                                   "days": [], "monthDay": None, "nth": 1, "weekday": 5}
