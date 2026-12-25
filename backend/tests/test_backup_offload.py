"""What-if "move the backups of some policies to a NAS": before / after dedup as ranges, % cut, growth, release over time,
coverage, duplicate copies, same policy name on two primary servers (backup/offload.py)."""
import datetime as dt
import json

from app.backup import analysis, offload as off

NOW = dt.datetime(2026, 11, 30, 3, 0)
TH = analysis.BackupThresholds()
KB = 1024 ** 3                                            # kilobytes per TB


def pool(name, typ, total, used, growth=None, key="nbu"):
    return {"nbuKey": key, "name": name, "type": typ, "state": "UP", "totalTB": total, "usedTB": used, "freeTB": total - used,
            "usedPct": round(used / total * 100, 1), "highWaterPct": 98, "growthTBPerDay": growth, "daysToFull": None,
            "status": "ok", "levelReason": None}


def img(policy, tb, copies, key="nbu"):
    """copies = [(unit, days to expiry or None)]"""
    u = [[n, (NOW + dt.timedelta(days=d)).isoformat() + "Z" if d is not None else None] for n, d in copies]
    return (key, policy, int(tb * KB), json.dumps(u))


UNITS = {("nbu", "stu-a1"): "poolA", ("nbu", "stu-a2"): "poolA", ("nbu", "stu-b"): "poolB", ("nbu", "stu-adv"): "adv"}


def run(pools, images, sel, units=UNITS):
    return off.simulate(pools, units, images, {("nbu", s) for s in sel}, TH, NOW)


def by(rows, name):
    return next(r for r in rows if r["name"] == name)


def test_msdp_range_percentages_growth_and_nas():
    pools = [pool("poolA", "PureDisk", 100, 80, growth=1.0)]
    images = [img("A", 50, [("stu-a1", 40)]), img("B", 150, [("stu-a2", 40)])]      # logic 200 TB on a pool using 80 TB
    r = run(pools, images, ["A"])
    p = by(r["pools"], "poolA")
    assert p["asIs"]["logicTB"] == 200 and p["asIs"]["dedupRatio"] == 2.5                # 200 / 80 = 2,5:1
    assert (p["selected"]["logicTB"], p["selected"]["logicSharePct"]) == (50, 25.0)
    assert (p["selected"]["physicalLowTB"], p["selected"]["physicalHighTB"]) == (20, 50)  # low = 50 x 0,4; high = min(50, 80)
    assert (p["selected"]["usedReductionPctLow"], p["selected"]["usedReductionPctHigh"]) == (25.0, 62.5)
    assert (p["toBe"]["usedLowTB"], p["toBe"]["usedHighTB"], p["toBe"]["usedPctHigh"]) == (30, 60, 60.0)
    assert p["toBe"]["growthTBPerDay"] == 0.75 and p["toBe"]["growthKnown"]              # 1 TB/day x (1 - 25 %)
    assert (p["toBe"]["daysToFullLow"], p["toBe"]["daysToFullHigh"]) == (51, 91)         # (98 - 60) / 0,75 ; (98 - 30) / 0,75
    pol = by(r["policies"], "A")
    assert (pol["beforeTB"], pol["afterLowTB"], pol["afterHighTB"]) == (50, 20, 50)
    assert (pol["reductionPctLow"], pol["reductionPctHigh"], pol["dedupRatioLow"], pol["dedupRatioHigh"]) == (0.0, 60.0, 1.0, 2.5)
    assert r["total"]["afterLowTB"] == 20 and r["total"]["afterHighTB"] == 50 and not r["coverageWarn"] and r["coveragePct"] == 100
    nas = r["nas"]                                                                       # growth 0,25 TB/day x 365 = 91,25 TB physical
    assert nas["logicNowTB"] == 50 and nas["growth12mPhysicalTB"] == 91.25 and nas["growth12mLogicTB"] == 228.12
    assert (nas["afterLowTB"], nas["afterHighTB"]) == (111.25, 141.25) and nas["beforeTB"] == 278.12
    assert (nas["pctOfPoolsLow"], nas["pctOfPoolsHigh"]) == (111.2, 141.2)               # of the 100 TB pool


def test_non_msdp_factor_one_and_no_growth():
    r = run([pool("adv", "AdvancedDisk", 20, 8, growth=-0.1)], [img("A", 5, [("stu-adv", 10)]), img("B", 20, [("stu-adv", 10)])], ["A"])
    p = r["pools"][0]
    assert (p["selected"]["physicalLowTB"], p["selected"]["physicalHighTB"]) == (5, 5) and p["asIs"]["dedupRatio"] == 1.0
    assert p["toBe"]["growthTBPerDay"] is None and not p["toBe"]["growthKnown"] and p["toBe"]["daysToFullLow"] is None
    assert r["nas"]["growth12mPhysicalTB"] == 0 and r["nas"]["afterLowTB"] == 5 == r["nas"]["afterHighTB"]


def test_copy_expiry_duplicate_copies_and_release_schedule():
    pools = [pool("poolA", "PureDisk", 100, 40), pool("poolB", "PureDisk", 100, 40)]
    images = [img("A", 10, [("stu-a1", -3), ("stu-b", 20)]),            # pool A copy already expired: counts on B only
              img("A", 10, [("stu-a1", 20), ("stu-a2", 100)]),          # two copies on one pool: one image, longest expiry
              img("A", 10, [("stu-a1", None)]),                         # never expires
              img("A", 10, [("stu-a1", 400)]),
              img("O", 30, [("stu-a1", 5)])]
    r = run(pools, images, ["A"])
    a, b = by(r["pools"], "poolA"), by(r["pools"], "poolB")
    assert a["asIs"]["logicTB"] == 60 and a["selected"]["logicTB"] == 30 and b["selected"]["logicTB"] == 10
    got = {x["label"]: x["logicTB"] for x in a["released"]}
    assert got == {"30 ngày": 0, "90 ngày": 0, "365 ngày": 10, "Hết retention": 20} and a["neverLogicTB"] == 10
    assert r["nas"]["logicNowTB"] == 40                                 # the image on A and B is counted once on the NAS


def test_same_policy_name_on_two_servers_and_unmapped_unit_coverage():
    pools = [pool("poolA", "PureDisk", 100, 50), pool("poolA", "PureDisk", 100, 50, key="nbu2")]
    units = {**UNITS, ("nbu2", "stu-a1"): "poolA"}
    images = [img("A", 10, [("stu-a1", 9)]), img("A", 30, [("stu-a1", 9)], key="nbu2"), img("T", 60, [("stu-tape", 9)])]
    r = run(pools, images, ["A"], units)                                # selects nbu|A only
    assert {p["nbuKey"]: p["selected"] for p in r["policies"] if p["name"] == "A"} == {"nbu": True, "nbu2": False}
    assert by([p for p in r["pools"] if p["nbuKey"] == "nbu"], "poolA")["selected"]["logicTB"] == 10
    assert r["coveragePct"] == 40.0 and r["coverageWarn"]               # 40 TB on a pool of 100 TB of live images
    assert by(r["policies"], "T")["afterLowTB"] == 0 and by(r["policies"], "T")["logicTB"] == 60


def test_no_selection_and_no_pool_row():
    r = run([pool("poolA", "PureDisk", 100, 50)], [img("A", 10, [("stu-a1", 9)])], [])
    assert r["total"] is None and r["nas"] is None and r["released"] == [] and r["policies"][0]["name"] == "A"


def test_scenario_inputs_pools_ratio_capacity_start_growth():
    pools = [pool("poolA", "AdvancedDisk", 100, 80), pool("poolB", "AdvancedDisk", 100, 40)]
    images = [img("A", 30, [("stu-a1", 20)]), img("A", 30, [("stu-b", 20)])]
    only_a = run(pools, images, ["A"])
    r = off.simulate(pools, UNITS, images, {("nbu", "A")}, TH, NOW, pools_selected={("nbu", "poolA")})
    assert by(r["pools"], "poolB")["toBe"] is None and by(r["pools"], "poolA")["selected"]["logicTB"] == 30      # B untouched
    assert r["nas"]["logicNowTB"] == 30 and only_a["nas"]["logicNowTB"] == 60
    assert r["inputs"]["pools"] == ["nbu|poolA"] and r["inputs"]["nasRatio"] == 1.0
    r = off.simulate(pools, UNITS, images, {("nbu", "A")}, TH, NOW, nas_ratio=2.0, nas_capacity_tb=20)
    n = r["nas"]
    assert n["nowTB"] == 30 and n["needTB"] == 30                                  # 60 TB logic / 2, no growth
    assert n["fits"] is False and n["shortTB"] == 10 and n["freeTB"] == -10
    assert off.simulate(pools, UNITS, images, {("nbu", "A")}, TH, NOW, nas_ratio=2.0, nas_capacity_tb=50)["nas"]["fits"] is True


def test_nas_fill_start_and_manual_growth():
    pools = [pool("adv", "AdvancedDisk", 200, 100)]
    images = [img("A", 60, [("stu-adv", 20)])]
    sel = {("nbu", "A")}
    pct = 0.1 * 365 / 60 * 100                                                     # 60 TB x pct / 365 = 0,1 TB / day
    r = off.simulate(pools, UNITS, images, sel, TH, NOW, nas_capacity_tb=100, growth_pct_year=pct)
    n = r["nas"]
    assert n["growthTBPerDay"] == 0.1 and n["fill"]["daysToFull"] == 400 and n["usedPct"] == 60.0       # (100 - 60) / 0,1
    p = r["pools"][0]
    assert p["toBe"]["growthTBPerDay"] == 0 and p["asIs"]["growthTBPerDay"] is None                       # nothing else on the pool
    r = off.simulate([pool("adv", "AdvancedDisk", 200, 100)], UNITS, [*images, img("B", 40, [("stu-adv", 20)])], sel, TH, NOW, growth_pct_year=12)
    assert r["pools"][0]["toBe"]["growthTBPerDay"] == round(40 * 0.12 / 365, 3) and r["nas"]["growth12mLogicTB"] == round(60 * 0.12, 2)
    s30 = off.simulate(pools, UNITS, images, sel, TH, NOW, start=NOW + dt.timedelta(days=30))
    assert {x["label"]: x["logicTB"] for x in s30["released"]}["30 ngày"] == 0                            # the image expires before the switch
    assert {x["label"]: x["logicTB"] for x in s30["released"]}["Hết retention"] == 0
    s0 = off.simulate(pools, UNITS, images, sel, TH, NOW)
    assert {x["label"]: x["logicTB"] for x in s0["released"]}["30 ngày"] == 60 and s30["inputs"]["start"] == "2026-12-30"


def test_demo_api_and_owner_scope():
    from fastapi.testclient import TestClient
    from app.database import SessionLocal, ensure_schema
    from app.main import app
    ensure_schema()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        c.post("/api/backup/servers/nbu-test/sync")
        from app.backup import demo_generator
        from app.config import get_settings
        from app.dr import service as dr
        cfg = next(x for x in get_settings().netbackups() if x.key == "nbu-test")
        db = SessionLocal()
        dr.sync_catalog(db, cfg)                           # storage units + their disk pool (no VM known here: no images)
        from app.backup import client as nbu
        now = dt.datetime.utcnow()
        dr.store_restore_images(db, cfg.key, [nbu.parse_image(x) for x in demo_generator.images_payload(cfg, [f"app-vm-{i:03d}" for i in range(1, 9)], now)], now)
        db.commit()
        db.close()
        r = c.get("/api/backup/offload?server=nbu-test").json()
        assert r["policies"] and r["total"] is None
        pick = [p["key"] for p in r["policies"][:2]]
        r = c.get("/api/backup/offload", params={"server": "nbu-test", "policy": pick}).json()
        msdp = by(r["pools"], "msdp-pool-01")
        assert msdp["dedup"] and msdp["selected"]["physicalLowTB"] <= msdp["selected"]["physicalHighTB"] and msdp["toBe"]
        assert all(x["physicalHighTB"] >= x["physicalLowTB"] for x in r["released"]) and r["nas"]["afterHighTB"] > 0
        assert demo_generator.STORAGE_UNITS[0][2] == "msdp-pool-01"
        # reports: one scenario (policy=, repeated) for the Technical / Executive PDF and the workbook
        import io
        import pdfplumber
        from openpyxl import load_workbook
        q = {"server": "nbu-test", "policy": pick}
        tech = c.get("/api/backup/report/pdf", params={**q, "view": "technical"})
        with pdfplumber.open(io.BytesIO(tech.content)) as pdf:
            text = " ".join(pg.extract_text() or "" for pg in pdf.pages)
        assert tech.status_code == 200 and "Giả định chuyển policy ra NAS" in text and "Tổng các policy chọn" in text
        plain = c.get("/api/backup/report/pdf", params={"server": "nbu-test", "view": "technical"})
        with pdfplumber.open(io.BytesIO(plain.content)) as pdf:
            assert "Chưa chọn policy nào" in " ".join(" ".join(pg.extract_text() or "" for pg in pdf.pages).split())      # wraps over two lines
        ex = c.get("/api/backup/report/pdf", params={**q, "view": "executive"})
        with pdfplumber.open(io.BytesIO(ex.content)) as pdf:
            assert ex.status_code == 200 and len(pdf.pages) == 3 and "ra NAS: kho chính giảm" in " ".join(pg.extract_text() or "" for pg in pdf.pages)
        wb = load_workbook(io.BytesIO(c.get("/api/backup/report/xlsx", params=q).content))
        assert "Giả định NAS" in wb.sheetnames

        for q, msg in (({"nasRatio": "0.5"}, "Tỷ lệ dedup NAS"), ({"nasTB": "abc"}, "phải là số"), ({"growthPct": "300"}, "Tăng trưởng"),
                       ({"start": "2020-01-01"}, "Ngày bắt đầu"), ({"pool": "khong-co"}, "Disk pool")):
            bad = c.get("/api/backup/offload", params={"server": "nbu-test", "policy": pick, **q})
            assert bad.status_code == 422 and msg in str(bad.json()["detail"])
        sc = {"server": "nbu-test", "policy": pick, "pool": "nbu-test|msdp-pool-01", "nasTB": "500", "nasRatio": "2", "growthPct": "10"}
        r = c.get("/api/backup/offload", params=sc).json()
        assert r["inputs"]["nasRatio"] == 2 and r["nas"]["fits"] is not None and r["inputs"]["pools"] == ["nbu-test|msdp-pool-01"]
        with pdfplumber.open(io.BytesIO(c.get("/api/backup/report/pdf", params={**sc, "view": "technical"}).content)) as pdf:
            assert "Giả định đầu vào" in " ".join(pg.extract_text() or "" for pg in pdf.pages)
        assert c.get("/api/backup/report/xlsx", params={**sc, "nasRatio": "99"}).status_code == 422


def test_images_without_copies_stay_live_by_expiry_and_policy_without_image_is_listed():
    """NetBackup gave no storage unit ("[]"): live by the image's own expires_at, on no pool; a policy with no image is listed with no size."""
    soon, past = NOW + dt.timedelta(days=30), NOW - dt.timedelta(days=1)
    images = [("nbu", "A", 10 * KB, "[]", NOW, soon), ("nbu", "A", 5 * KB, "[]", NOW, None), ("nbu", "B", 7 * KB, "[]", NOW, past),
              ("nbu", "C", 4 * KB, json.dumps([["stu-a1", None]]), NOW, None)]
    r = off.simulate([pool("poolA", "AdvancedDisk", 100, 50)], UNITS, images, {("nbu", "A"), ("nbu", "Z")}, TH, NOW, known_policies=[("nbu", "Z"), ("nbu", "A")])
    pols = {p["name"]: p for p in r["policies"]}
    assert pols["A"]["logicTB"] == 15 and pols["A"]["images"] == 2 and "B" not in pols       # expired image dropped; A has logic but no pool
    assert pols["A"]["afterLowTB"] == 0 and pols["A"]["beforeTB"] == 0
    assert pols["Z"]["logicTB"] is None and pols["Z"]["noCatalog"] and pols["Z"]["selected"] and pols["Z"]["afterHighTB"] is None
    assert r["coveragePct"] == 21.1 and r["coverageWarn"]                 # 4 of 19 live TB sit on a known pool
    assert r["catalog"] == {"images": 4, "withUnits": 1, "live": 3, "livePooled": 1, "unitsKnown": True, "unitsFromJobs": 0, "poolsKnown": True,
                            "unmappedUnits": []}
    assert r["total"] is not None                                                              # a chosen policy: scenario exists, sizes are 0


def test_catalog_growth_counts_no_copy_image_on_no_pool():
    assert off.catalog_growth([("nbu", "A", KB, "[]", NOW, None)], UNITS, NOW) == {}


def test_storage_unit_from_policy_jobs_when_catalog_gives_none():
    """No storage unit per copy: the policy's main backup-job storage unit (most data, 60 days) stands in, expiring with the image."""
    from app.backup import service
    from app.database import SessionLocal, ensure_schema
    from app.models import BackupJob
    ensure_schema()
    db = SessionLocal()
    now = dt.datetime.utcnow()
    db.query(BackupJob).filter(BackupJob.nbu_key == "nbu-jobs").delete()
    for i, (pol, unit, kb, age, cat) in enumerate([("A", "stu-a1", 900, 1, "backup"), ("A", "stu-b", 100, 2, "backup"),
                                                    ("A", "stu-b", 5000, 90, "backup"), ("A", "stu-adv", 9000, 1, "copy")]):
        db.add(BackupJob(nbu_key="nbu-jobs", job_id=i + 1, category=cat, policy_name=pol, storage_unit=unit, kbytes=kb,
                         start_time=now - dt.timedelta(days=age)))
    db.commit()
    exp = NOW + dt.timedelta(days=30)
    images = [("nbu-jobs", "A", 10 * KB, "[]", NOW, exp), ("nbu-jobs", "A", 2 * KB, None, NOW, None),
              ("nbu-jobs", "B", KB, "[]", NOW, None), ("nbu-jobs", "A", KB, json.dumps([["stu-b", None]]), NOW, None)]
    out = service._units_from_jobs(db, ["nbu-jobs"], images)
    db.close()
    assert out[0][3] == [["stu-a1", exp.isoformat()]] and out[0][6]          # 900 KB in 60 days beats 100; old and copy jobs ignored
    assert out[1][3] == [["stu-a1", None]] and out[1][6]
    assert out[2][3] == "[]" and not out[2][6]                                          # no job for B: stays on no pool
    assert out[3][3] == json.dumps([["stu-b", None]]) and not out[3][6]                 # catalog copies kept as they are
    units = {("nbu-jobs", "stu-a1"): "poolA"}
    r = off.simulate([pool("poolA", "AdvancedDisk", 100, 50, key="nbu-jobs")], units, out, {("nbu-jobs", "A")}, TH, NOW)
    assert by(r["policies"], "A")["beforeTB"] == 12 and r["catalog"]["unitsFromJobs"] == 2 and r["catalog"]["withUnits"] == 1


def test_unit_named_after_a_pool_is_mapped_and_unknown_units_are_reported():
    """A job's storage unit missing from the storage-unit list but named after a disk pool goes on that pool; the rest are listed."""
    from app.backup import service
    images = [("nbu", "P", 6 * KB, json.dumps([["stu_disk_Backup_Storage", None]]), NOW, None, True),
              ("nbu", "P", 4 * KB, json.dumps([["SLP_gold", None]]), NOW, None, True)]
    rows = [pool("Backup_Storage", "PureDisk", 100, 50), pool("Storage", "PureDisk", 100, 50)]
    units = service._units_named_like_pools({}, images, rows)
    assert units == {("nbu", "stu_disk_Backup_Storage"): "Backup_Storage"}                # longest pool name wins, SLP name stays unknown
    r = off.simulate(rows, units, images, {("nbu", "P")}, TH, NOW)
    assert by(r["policies"], "P")["beforeTB"] == 6
    assert r["catalog"]["unmappedUnits"] == [{"unit": "SLP_gold", "images": 1, "logicTB": 4}]


def test_image_without_any_unit_takes_policy_storage_or_the_only_pool():
    """No unit in the catalog nor in recent jobs: the policy's named storage, or the server's only disk pool for "any available"."""
    from app.backup import service
    images = [("nbu", "P", 3 * KB, "[]", NOW, None, False), ("nbu", "Q", 2 * KB, "[]", NOW, None, False),
              ("nbu", "R", KB, json.dumps([["stu-a1", None]]), NOW, None, False)]
    rows = [pool("Backup_Storage", "PureDisk", 100, 50)]
    out = service._units_from_policy(images, [{"nbuKey": "nbu", "name": "P", "storage": ""}, {"nbuKey": "nbu", "name": "Q", "storage": "WORM"}], rows)
    assert out[0][3] == [["Backup_Storage", None]] and out[0][6]          # any storage, one pool
    assert out[1][3] == [["WORM", None]] and out[1][6]                    # named storage, left to the unit map
    assert out[2][3] == json.dumps([["stu-a1", None]]) and not out[2][6]              # catalog copy kept
    units = service._units_named_like_pools({}, out, rows)
    r = off.simulate(rows, units, out, {("nbu", "P"), ("nbu", "Q")}, TH, NOW)
    assert by(r["policies"], "P")["beforeTB"] == 3 and by(r["policies"], "Q")["beforeTB"] == 2   # one disk pool: WORM leads to it
    assert r["catalog"]["unmappedUnits"] == []
    two = rows + [pool("Other", "PureDisk", 100, 50)]
    r = off.simulate(two, service._units_named_like_pools({}, out, two), out, {("nbu", "Q")}, TH, NOW)
    assert r["catalog"]["unmappedUnits"] == [{"unit": "WORM", "images": 1, "logicTB": 2}]   # two pools: not guessed


def test_unit_pool_kept_as_raw_id_is_renamed_to_the_pool_row():
    """The storage-unit list mapped the unit to a pool id ("PureDisk_nbu01_Backup_Storage") the pool rows do not use: renamed."""
    from app.backup import service
    images = [("nbu", "P", 5 * KB, json.dumps([["stu1", None]]), NOW, None, False)]
    rows = [pool("Backup_Storage", "PureDisk", 100, 50)]
    units = service._units_named_like_pools({("nbu", "stu1"): "PureDisk_nbu01_Backup_Storage"}, images, rows)
    assert units == {("nbu", "stu1"): "Backup_Storage"}
    r = off.simulate(rows, units, images, {("nbu", "P")}, TH, NOW)
    assert by(r["policies"], "P")["beforeTB"] == 5 and r["catalog"]["unmappedUnits"] == []
    r = off.simulate(rows, {("nbu", "stu1"): "Other_Pool"}, images, {("nbu", "P")}, TH, NOW)
    assert r["catalog"]["unmappedUnits"] == [{"unit": "stu1", "images": 1, "logicTB": 5}]       # unit on a pool with no row: listed


def test_msdp_upper_bound_follows_the_nas_ratio():
    """Pool 504,5 TB logic on 60,4 TB (8,35:1), policy 70 TB, NAS 3:1: the policy holds 8,4 TB (pool average) to 23,3 TB
    (70 / 3, deduplicated on its own) of the pool — not all 60,4 TB, which would leave the pool empty."""
    images = [("nbu", "P", 70 * KB, json.dumps([["stu-a1", None]]), NOW, None), ("nbu", "O", 434.5 * KB, json.dumps([["stu-a1", None]]), NOW, None)]
    rows = [pool("poolA", "PureDisk", 66.9, 60.4)]
    r = off.simulate(rows, UNITS, images, {("nbu", "P")}, TH, NOW, nas_ratio=3.0)
    p = by(r["policies"], "P")
    assert (p["afterLowTB"], p["afterHighTB"]) == (8.38, 23.33)
    to_be = r["pools"][0]["toBe"]
    assert (to_be["usedLowTB"], to_be["usedHighTB"]) == (37.07, 52.02)
    assert (r["total"]["usedReductionPctLow"], r["total"]["usedReductionPctHigh"]) == (13.9, 38.6)
    one = off.simulate(rows, UNITS, images, {("nbu", "P")}, TH, NOW, nas_ratio=1.0)
    assert by(one["policies"], "P")["afterHighTB"] == 60.4                  # 1:1 = no dedup assumed: upper bound is the whole use


def test_totals_name_the_policy_without_catalog_data():
    from app.report_backup import _nas_card, _no_catalog
    r = off.simulate([pool("poolA", "PureDisk", 100, 80, growth=1.0)], UNITS, [img("A", 50, [("stu-a1", 40)])],
                     {("nbu", "A"), ("nbu", "Z")}, TH, NOW, known_policies=[("nbu", "Z"), ("nbu", "A")])
    assert _no_catalog(r) == "Z" and "chưa gồm Z" in _nas_card(r)["action"]
