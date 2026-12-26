"""ICO v2 G9d: RPO by criticality (level 1 VM > 24 h is a violation, VM of no system keeps the global target), newest restorable
catalog image + immutable copy, VCSA levels and appliance parsing / allow-list, drill > 12 months, demo seed, inbox items."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app.backup import analysis, client as nbu
from app.dr import rules as R, service
from app.vcenter import appliance
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

NOW = dt.datetime(2026, 11, 21, 3, 0)
TODAY = dt.date(2026, 11, 21)


def test_parse_rpo():
    assert R.parse_rpo("24,24,48,168") == {1: 24, 2: 24, 3: 48, 4: 168}
    assert R.parse_rpo("12; x") == {1: 24, 2: 24, 3: 48, 4: 168}           # unreadable → defaults
    assert R.parse_rpo("12,24") == {1: 12, 2: 24, 3: 48, 4: 168}


def _job(client, hours_ago, status=0):
    t = NOW - dt.timedelta(hours=hours_ago)
    return {"nbuKey": "nbu", "jobId": hash((client, hours_ago)) % 100000, "parentJobId": None, "jobType": "BACKUP", "category": "backup",
            "policyName": "VM-DAILY", "policyType": "VMware", "scheduleType": "INCR", "clientName": client, "clientKey": nbu.client_key(client),
            "state": "DONE", "status": status, "startTime": t, "endTime": t, "elapsedSec": 60, "kbytes": 1000}


def test_rpo_by_criticality_in_backup_analysis():
    jobs = [_job("core-db01", 30), _job("web01", 30)]
    th = analysis.BackupThresholds()
    base = {c["client"]: c for c in analysis.analyze(jobs, [], [], [], None, th, NOW)["clients"]}
    assert (base["core-db01"]["status"], base["core-db01"]["rpoHours"]) == ("warn", 26.0)        # 30 h > global 26 h
    rep = analysis.analyze(jobs, [], [], [], None, th, NOW, client_rpo={"core-db01": (24.0, 1), "web01": (48.0, 3)})
    by = {c["client"]: c for c in rep["clients"]}
    assert (by["core-db01"]["status"], by["core-db01"]["statusLabel"], by["core-db01"]["rpoHours"]) == ("warn", "Quá RPO", 24.0)   # level 1
    assert (by["web01"]["status"], by["web01"]["rpoHours"]) == ("ok", 48.0)                    # level 3: within 48 h
    assert analysis.analyze([_job("x", 30)], [], [], [], None, th, NOW, client_rpo={"other": (24.0, 1)})["clients"][0]["rpoHours"] == 26.0


def test_client_rpo_by_criticality_numbers():
    th = analysis.BackupThresholds()
    run = lambda h, rpo: analysis.analyze([_job("c", h)], [], [], [], None, th, NOW, client_rpo=rpo)["clients"][0]
    c = run(30, {"c": (24.0, 1)})
    assert (c["status"], c["statusLabel"], c["rpoHours"], c["rpoSource"], c["criticality"]) == ("warn", "Quá RPO", 24.0, "criticality", 1)
    assert run(80, {"c": (24.0, 1)})["status"] == "crit"            # crit above 24 + (72 - 26) = 70 h
    assert run(60, {"c": (24.0, 1)})["status"] == "warn"
    assert run(40, {"c": (48.0, 3)})["status"] == "ok"             # no min() with the nightly schedule
    plain = run(40, None)
    assert (plain["rpoSource"], plain["criticality"]) == ("global", None) and plain["rpoHours"] == 26.0


def test_client_rpo_picks_most_critical_system(db):  # noqa: F811
    from app.owners.models import System
    for i, c in ((1, 1), (2, 3)):
        db.add(System(id=i, code=f"SYS-000{i}", name=f"s{i}", name_norm=f"s{i}", criticality=c, status="active"))
    db.flush()
    vm = {"vm": "shared01"}
    assert service.client_rpo(db, "24,24,48,168", {1: [vm], 2: [vm]})["shared01"] == (24.0, 1)
    assert service.client_rpo(db, "24,24,48,168", {2: [vm]})["shared01"] == (48.0, 3)


def _img(client, hours_ago, copies):
    return {"client": client, "clientKey": nbu.client_key(client), "backupTime": NOW - dt.timedelta(hours=hours_ago), "policy": "P",
            "copies": [{"copy": i + 1, "storageUnit": su, "expiration": NOW + dt.timedelta(days=d)} for i, (su, d) in enumerate(copies)]}


def test_newest_restorable_and_immutable():
    images = [_img("a", 5, [("stu-1", -1)]),                                  # newest but expired: not restorable
              _img("a", 30, [("stu-1", 10), ("stu-worm", 30)]),
              _img("b", 6, [("stu-1", 10)]), _img("b", 50, [("stu-worm", 20)]),   # immutable copy on an older image still counts
              _img("c", 6, [("stu-1", 10)])]
    best = R.newest_restorable(images, {"stu-worm"}, NOW)
    assert (best["a"]["lastBackupAt"], best["a"]["copies"], best["a"]["immutable"]) == (NOW - dt.timedelta(hours=30), 2, True)
    assert (best["b"]["lastBackupAt"], best["b"]["immutable"]) == (NOW - dt.timedelta(hours=6), True)
    assert best["c"]["immutable"] is False


def test_catalog_parsing():
    im = nbu.parse_image({"attributes": {"clientName": "APP01.corp.local", "backupTime": "2026-11-20T18:00:00Z", "policyName": "P",
                                         "copies": [{"copyNumber": 2, "storageUnitName": "stu-worm", "expiration": "2026-12-20T18:00:00Z"}]}})
    assert (im["clientKey"], im["copies"][0]["storageUnit"], im["copies"][0]["expiration"]) == ("app01", "stu-worm", dt.datetime(2026, 12, 20, 18))
    assert nbu.parse_storage_unit({"attributes": {"name": "s", "useWorm": True}})["worm"]
    assert not nbu.parse_storage_unit({"attributes": {"name": "s"}})["worm"]


def test_vcsa_levels_parse_and_allow_list():
    ok = {"health": {"system": "green"}, "schedules": 1, "lastJobStatus": "SUCCEEDED", "lastSuccessAt": NOW - dt.timedelta(days=1)}
    assert R.vcsa(ok, NOW) == {"level": "ok", "reasons": []}
    failed = {**ok, "lastJobStatus": "FAILED", "lastJobMessage": "SFTP", "lastSuccessAt": NOW - dt.timedelta(days=9), "health": {"storage": "yellow"}}
    assert R.vcsa(failed, NOW) == {"level": "bad", "reasons": ["storage: vàng", "lần backup gần nhất lỗi: SFTP",
                                                               "không có bản backup VCSA thành công trong 7 ngày"]}
    assert R.vcsa({"health": {"database": "red"}, "schedules": 0}, NOW)["level"] == "crit"
    assert R.vcsa({"error": "403"}, NOW)["level"] == "na"
    d = appliance.parse({"system": "GREEN"}, {"s1": {"enable": True, "location": "sftp://x"}},
                        {"a": {"status": "FAILED", "end_time": "2026-11-20T01:00:00Z", "messages": [{"default_message": "disk full"}]},
                         "b": {"status": "SUCCEEDED", "end_time": "2026-11-19T01:00:00Z"}})
    assert (d["health"]["system"], d["schedules"], d["lastJobStatus"], d["lastJobMessage"], d["lastSuccessAt"]) == \
        ("green", 1, "FAILED", "disk full", "2026-11-19T01:00:00Z")
    assert appliance.allow("POST", "/api/session") and appliance.allow("DELETE", "/api/session")
    assert not appliance.allow("POST", "/api/appliance/recovery/backup/job") and not appliance.allow("PUT", "/api/session")


def test_drill_and_immutable_rules():
    assert R.drill(1, None, TODAY)["level"] == "bad"
    assert R.drill(2, TODAY - dt.timedelta(days=365), TODAY)["level"] == "ok"
    assert R.drill(2, TODAY - dt.timedelta(days=366), TODAY)["reason"] == "diễn tập gần nhất cách đây 366 ngày (> 12 tháng)"
    assert R.drill(3, None, TODAY)["level"] == "ok"
    assert R.immutable(1, 4, 3)["reason"] == "1/4 VM có backup nhưng không có bản trên storage immutable (WORM)"
    assert R.immutable(1, 0, 0)["level"] == "ok" and R.immutable(4, 4, 0)["level"] == "ok"


def test_db_demo_seed_report_client_rpo_and_inbox(db, monkeypatch):  # noqa: F811
    from app import inbox
    from app.backup import demo_generator
    from app.cmdb.models import Ci
    from app.dr.models import RestoreDrill
    monkeypatch.setattr("app.vm_ip.attach", lambda _db, rows, **_k: rows)
    names = [f"core-vm{i:02d}" for i in range(10)]
    db.add_all([Ci(type="vm", name=n, source_kind="vcenter", source_key=f"u-{n}", status="active", first_seen=NOW, last_seen=NOW,
                   attrs=json.dumps({"vcenterKey": "vc1"})) for n in names])
    db.commit()
    service.seed_demo(db)
    db.commit()
    service.seed_demo(db)                                     # only while no system exists
    cfg = NS(key="nbu", demo=True, host="nbu-primary.local")
    images = [nbu.parse_image(x) for x in demo_generator.images_payload(cfg, names, NOW)]
    units = [nbu.parse_storage_unit(x) for x in demo_generator.storage_units_payload(cfg)]
    assert service.store_images(db, "nbu", images, units, NOW) == len({i["clientKey"] for i in images})
    db.commit()
    vc = NS(key="vc2", demo=True)
    assert service.maybe_read_vcsa(db, vc, NOW) is True and service.maybe_read_vcsa(db, vc, NOW + dt.timedelta(hours=1)) is False
    db.commit()
    rep = service.report(db, TODAY, NOW)
    by = {s["name"]: s for s in rep["systems"]}
    core, web = by["Core Banking (demo)"], by["Cổng thông tin (demo)"]
    assert (core["criticality"], core["rpoHours"], core["vms"]) == (1, 24.0, 4) and web["vms"] == 4
    assert core["immutableCheck"]["level"] == "bad" or web["immutableCheck"]["level"] == "bad"     # 1 VM in 3 has no WORM copy
    assert core["drill"]["level"] == "bad" and web["drill"]["reason"].startswith("diễn tập gần nhất cách đây")
    assert rep["vcsa"][0]["level"] == "bad"                                                     # demo vc2: last job failed
    for x in (core, web):                                  # one level per system: the worst of drill, immutable copy and RPO, one reason each
        assert x["level"] == R.worst([x["drill"]["level"], x["immutableCheck"]["level"], "bad" if x["overRpo"] and x["criticality"] in R.CRITICAL else "warn" if x["overRpo"] else "ok"])
        assert len(x["reasons"]) == sum(1 for l in (x["drill"], x["immutableCheck"]) if l["reason"]) + (1 if x["overRpo"] else 0)
    rpo = service.client_rpo(db, "24,24,48,168")
    assert rpo["core-vm00"] == (24.0, 1) and "core-vm09" not in rpo                                  # VM of no system: global target
    titles = [i["title"] for i in inbox.dr_items(db)]
    assert any(t.startswith("VCSA vc2:") for t in titles) and any("Core Banking (demo)" in t for t in titles)
    with pytest.raises(ValueError):
        service.add_drill(db, {"systemId": core["id"], "on": "2027-01-01", "result": "ok", "performedBy": "x"}, "t", TODAY)
    d = service.add_drill(db, {"systemId": core["id"], "on": "2026-11-01", "result": "ok", "performedBy": "Nguyễn A", "rtoMinutes": "45", "evidence": "BB-01"}, "t", TODAY)
    db.commit()
    assert d.rto_minutes == 45 and service.report(db, TODAY, NOW)["systems"][0]["drill"]["level"] == "ok"
    assert db.query(RestoreDrill).count() == 2
    base = {"systemId": core["id"], "on": "2026-11-01", "result": "failed", "performedBy": "x"}
    with pytest.raises(ValueError, match="không thuộc hệ thống"):
        service.add_drill(db, {**base, "vm": "core-vm09"}, "t", TODAY)                    # a VM of no system, so not of this one
    assert service.add_drill(db, {**base, "vm": "core-vm00"}, "t", TODAY).vm == "core-vm00"
    # corrected in place: the recorder stays, and a VM that left the system since does not block the correction
    old = service.RestoreDrill(system_id=core["id"], vm="gone-vm", drilled_on=dt.date(2020, 1, 1), performed_by="A", result="ok", created_by="first")
    db.add(old)
    db.flush()
    fixed = service.add_drill(db, {"systemId": core["id"], "on": "2020-01-01", "vm": "gone-vm", "performedBy": "B", "result": "failed"}, "second", TODAY, old)
    assert fixed is old and (old.result, old.performed_by, old.created_by) == ("failed", "B", "first")
    # a pass needs a measured RTO and minutes, a partial / failed one does not
    ok = {**base, "result": "ok", "rtoMinutes": "45", "evidence": "BB-01"}
    for bad, lacks in (({"rtoMinutes": ""}, "cần có RTO đo được .từ 1 phút.[.]"), ({"rtoMinutes": "0"}, "RTO"), ({"evidence": "  "}, "cần có biên bản[.]"),
                       ({"rtoMinutes": None, "evidence": None}, "RTO đo được .* và biên bản")):
        with pytest.raises(ValueError, match=lacks):
            service.add_drill(db, {**ok, **bad}, "t", TODAY)
    # a pass from before the rule: its text can be corrected as it is, but it cannot become the proof of another day or system
    for rto in (None, 0):
        was = service.RestoreDrill(system_id=core["id"], drilled_on=dt.date(2026, 10, 1), performed_by="A", result="ok", rto_minutes=rto, created_by="first")
        db.add(was)
        db.flush()
        same = {"systemId": core["id"], "on": "2026-10-01", "result": "ok", "performedBy": "Sửa tên", "rtoMinutes": rto}
        assert service.add_drill(db, same, "t", TODAY, was).performed_by == "Sửa tên"
        for moved in ({"on": "2026-11-01"}, {"systemId": web["id"]}):
            with pytest.raises(ValueError, match="cần có"):
                service.add_drill(db, {**same, **moved}, "t", TODAY, was)
        assert service.add_drill(db, {**same, "rtoMinutes": 30, "evidence": "BB-02"}, "t", TODAY, was).evidence == "BB-02"
        with pytest.raises(ValueError, match="biên bản"):                                 # complete now, so it stays complete
            service.add_drill(db, {**same, "rtoMinutes": 30}, "t", TODAY, was)


def test_page_report_adds_the_last_good_job(db, monkeypatch):  # noqa: F811
    """Job history next to the catalog date: the newest good backup job of the last 30 days, per VM."""
    from app.models import BackupJob
    from app.timeutil import to_iso_utc
    now = dt.datetime.utcnow().replace(microsecond=0)
    rows = [{"clientKey": k, "vm": k, "vcenterKey": "vc1"} for k in ("vm-a", "vm-b", "vm-c", None)]
    monkeypatch.setattr(service, "report", lambda *_a, **_k: {"systems": [{"vmRows": rows}]})
    job = lambda i, key, hours, status=0, **kw: BackupJob(nbu_key="n", job_id=i, client_key=key, status=status, **{      # noqa: E731
        "category": "backup", "state": "DONE", "start_time": now - dt.timedelta(hours=hours), "end_time": now - dt.timedelta(hours=hours - 1), **kw})
    db.add_all([job(1, "vm-a", 50), job(2, "vm-a", 26, 1), job(3, "vm-a", 2, 129), job(4, "vm-a", 3, 0, category="copy"),
                job(5, "vm-b", 24 * 31), job(6, "vm-c", 5, None, state="ACTIVE")])
    db.commit()
    got = [r.get("lastSuccessAt") for r in service.page_report(db)["systems"][0]["vmRows"]]
    assert got == [to_iso_utc(now - dt.timedelta(hours=25)), None, None, None]


def test_restore_points_chain_matches_the_policy_a_sample():
    """Sample NetBackup_Policy_A_B_VM600GB.xlsx, policy A: Full monthly 07/11 + Full weekly 14/11 (600 GB) and a 12 GB
    differential incremental each other day. Restore 20/11 = Full-W 14/11 + 6 Incr = 7 images, 672 GB; 14/11 = 1 image."""
    import datetime as dt
    from app.dr.rules import restore_points
    G = 1024 ** 2
    day = lambda d: dt.datetime(2026, 11, d, 23)  # noqa: E731
    ims = [{"backupTime": day(7), "kind": "FULL", "kbytes": 600 * G, "policy": "A", "schedule": "full-monthly"},
           {"backupTime": day(14), "kind": "FULL", "kbytes": 600 * G, "policy": "A", "schedule": "full-weekly"}]
    ims += [{"backupTime": day(d), "kind": "INCR", "kbytes": 12 * G, "policy": "A", "schedule": "incr-daily"}
            for d in list(range(8, 14)) + list(range(15, 21))]
    r = restore_points(ims)
    by_day = {p["at"].day: p for p in r["points"]}
    assert (by_day[20]["images"], by_day[20]["readGB"], by_day[20]["restorable"]) == (7, 672.0, True)
    assert by_day[20]["chain"][0]["schedule"] == "full-weekly"
    assert (by_day[13]["images"], by_day[13]["readGB"]) == (7, 672.0)             # Full-M 07/11 + 6 Incr
    assert (by_day[14]["images"], by_day[14]["readGB"]) == (1, 600.0)
    assert (by_day[15]["images"], by_day[15]["readGB"]) == (2, 612.0)
    s = r["summary"]
    assert (s["points"], s["fulls"], s["incrementals"], s["storedGB"]) == (14, 2, 12, 1344.0)   # 2 × 600 + 12 × 12
    assert (s["lastFullGB"], s["avgIncrGB"], s["maxReadGB"]) == (600.0, 12.0, 672.0)
    assert r["points"][0]["at"].day == 20                                          # newest first


def test_restore_points_cumulative_and_missing_full():
    """A cumulative incremental needs only the FULL before it; an incremental whose FULL expired is not restorable."""
    import datetime as dt
    from app.dr.rules import restore_points
    G = 1024 ** 2
    t = lambda d: dt.datetime(2026, 11, d)  # noqa: E731
    r = restore_points([{"backupTime": t(1), "kind": "FULL", "kbytes": 100 * G, "policy": "P"},
                        {"backupTime": t(2), "kind": "INCR", "kbytes": 5 * G, "policy": "P"},
                        {"backupTime": t(3), "kind": "INCR", "cumulative": True, "kbytes": 8 * G, "policy": "P"},
                        {"backupTime": t(4), "kind": "INCR", "kbytes": 2 * G, "policy": "P"},
                        {"backupTime": t(5), "kind": "INCR", "kbytes": 3 * G, "policy": "Q"}])   # Q: its FULL is gone
    by_day = {p["at"].day: p for p in r["points"]}
    assert [c["at"].day for c in by_day[4]["chain"]] == [1, 3, 4] and by_day[4]["readGB"] == 110.0
    assert by_day[5]["restorable"] is False and r["summary"]["restorable"] == 4


def test_catalog_kept_incrementally(db):  # noqa: F811
    """First read fills every live image; later reads add only new backupIds and drop expired ones."""
    from app.dr.models import BackupImage
    from app.dr.service import store_restore_images
    def im(bid, days_ago, keep):
        t = NOW - dt.timedelta(days=days_ago)
        return {"backupId": bid, "client": "vm1", "clientKey": "vm1", "backupTime": t, "kind": "INCR", "kbytes": 1,
                "copies": [{"storageUnit": "stu", "expiration": t + dt.timedelta(days=keep)}]}
    assert store_restore_images(db, "nbu", [im("a", 30, 60), im("b", 20, 10), im("c", 2, 14)], NOW) == 2   # b already expired
    db.commit()
    later = NOW + dt.timedelta(days=13)
    assert store_restore_images(db, "nbu", [im("c", 2, 14), im("d", 1, 30)], later) == 1                 # c is stored: only d
    db.commit()
    assert sorted(r.backup_id for r in db.query(BackupImage)) == ["a", "d"]                          # c expired at day 12
    store_restore_images(db, "nbu", [], NOW + dt.timedelta(days=31))                                  # a and d expired
    db.commit()
    assert db.query(BackupImage).count() == 0


def test_drill_due_dates_and_consistency_with_drill():
    d = dt.date
    assert R.drill_due(1, None, d(2026, 11, 28)) == d(2026, 11, 28)
    assert R.drill_due(2, d(2025, 12, 1), d(2026, 11, 28)) == d(2026, 12, 1)
    assert R.drill_due(3, None, d(2026, 11, 28)) is None
    for last in (None, TODAY - dt.timedelta(days=364), TODAY - dt.timedelta(days=365), TODAY - dt.timedelta(days=366)):
        assert (R.drill(1, last, TODAY)["level"] == "bad") == (R.drill_due(1, last, TODAY) < TODAY or last is None)


def test_failed_drill_stays_open_and_partial_is_watched():
    day = TODAY - dt.timedelta(days=10)
    assert R.drill(1, day, TODAY, "failed") == {"level": "bad", "reason": "lần diễn tập gần nhất không đạt"}
    assert R.drill(1, day, TODAY, "partial")["level"] == "warn" and R.drill(3, day, TODAY, "failed")["level"] == "ok"
    assert R.drill_due(1, day, TODAY, "failed") == day and R.drill_due(1, day, TODAY, "partial") == day + dt.timedelta(days=365)


def test_due_drills_and_agenda(db, monkeypatch):  # noqa: F811
    from app.cmdb.models import Ci
    from app.models import User
    from app.routers import home
    from app.spend.fiscal import today_vn
    monkeypatch.setattr("app.vm_ip.attach", lambda _db, rows, **_k: rows)
    db.add_all([Ci(type="vm", name=f"core-vm{i:02d}", source_kind="vcenter", source_key=f"u{i}", status="active", first_seen=NOW, last_seen=NOW,
                   attrs=json.dumps({"vcenterKey": "vc1"})) for i in range(10)])
    db.commit()
    service.seed_demo(db)
    db.commit()
    today = today_vn()
    rows = {x["code"]: x for x in service.due_drills(db, today, 400)}
    assert len(rows) == 2 and all(r["daysLeft"] <= 400 for r in rows.values())
    rep = service.report(db, today, NOW)
    s = rep["systems"][0]
    assert s["drillDue"] == rows[s["code"]]["due"].isoformat() and s["drillDaysLeft"] == rows[s["code"]]["daysLeft"]
    user = User(username="u", access_scope="full")
    items = [i for i in home.agenda(days=400, user=user, db=db)["items"] if i["kind"] == "drill"]
    assert len(items) == len([r for r in rows.values() if r["daysLeft"] >= -90])
    one = next(i for i in items if i["detail"].startswith("lần gần nhất"))
    assert one["page"] == "bk-dr" and one["tone"] == {True: "crit"}.get(one["daysLeft"] < 0, "bad" if one["daysLeft"] <= 30 else "warn" if one["daysLeft"] <= 60 else "ok")
    never = [r for r in rows.values() if r["last"] is None]
    assert never and all(i["tone"] == "crit" for i in items if any(i["title"].endswith(r["name"]) for r in never))



def test_storage_unit_disk_pool_from_id_or_relationship():
    """Real NetBackup storage units carry the pool as diskPoolId / a relationship; resolved to the disk-pool list's name."""
    from app.backup.client import parse_storage_unit
    from app.dr.service import pool_name
    a = parse_storage_unit({"id": "stu1", "attributes": {"name": "stu1", "diskPoolId": "PureDisk_nbu-hsc_Backup_Storage"}})
    b = parse_storage_unit({"id": "stu2", "attributes": {"name": "stu2"}, "relationships": {"diskPool": {"data": {"id": "dp_Backup_Storage"}}}})
    c = parse_storage_unit({"id": "tape", "attributes": {"name": "tape"}})
    names = {"Backup_Storage", "Storage", "msdp2"}
    assert pool_name(a["diskPool"], names) == "Backup_Storage" and pool_name(b["diskPool"], names) == "Backup_Storage"
    assert c["diskPool"] is None and pool_name("msdp2", names) == "msdp2" and pool_name("unknown_x", names) == "unknown_x"
