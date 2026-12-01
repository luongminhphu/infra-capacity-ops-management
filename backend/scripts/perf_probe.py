"""Q-00 probe: time + SQL count of the heavy report endpoints on N demo vCenters (SQLite, Sophos demo, systems of 8 VMs).
Usage: cd backend && python scripts/perf_probe.py [vcenters=8]   (never touches real infrastructure; temp DB)"""
import os
import sys
import tempfile
import time

N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
tmp = tempfile.mkdtemp(prefix="ico-probe-")
os.environ.update(DATABASE_URL=f"sqlite:///{tmp}/p.db", SPEND_FILES_DIR=f"{tmp}/files", JWT_SECRET="probe-secret-0123456789",
                  ADMIN_PASSWORD="Admin12345!", ENABLE_SCHEDULER="false", NETBACKUP_1_DEMO="true", NETBACKUP_1_KEY="nbu-p",
                  NETBACKUP_1_HOST="nbu.p.local", VCENTER_COUNT=str(N))
for i in range(1, N + 1):
    os.environ.update({f"VCENTER_{i}_HOST": f"vc{i}.demo", f"VCENTER_{i}_DEMO": "true", f"VCENTER_{i}_KEY": f"vc{i}"})
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event  # noqa: E402

from app.collectors import scheduler  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

cnt = [0]
event.listen(engine, "before_cursor_execute", lambda *a: cnt.__setitem__(0, cnt[0] + 1))


def timed(label, fn, rep=3):
    best, q, cold = 1e9, 0, None
    for _ in range(rep):
        cnt[0] = 0
        t = time.perf_counter()
        fn()
        d = time.perf_counter() - t
        cold = d if cold is None else cold
        best, q = min(best, d), cnt[0]
    print(f"{label:44s} cold {cold * 1000:7.0f} ms  warm {best * 1000:7.0f} ms {q:6d} sql")


with TestClient(app) as c:
    from app.cmdb import builder
    from app.cmdb.models import Ci
    from app.dr import service as dr
    from app.endpoint import collector
    from app.healthscore import service as hs
    from app.owners.models import System, SystemMember
    s = get_settings()
    scheduler.sync_vcenters(s)
    for cfg in s.netbackups():
        scheduler._sync_backup_task(cfg, s)
    from app.endpoint import EndpointConfig
    with SessionLocal() as db:
        builder.build_all(db)
        vms = [r[0] for r in db.query(Ci.id).filter(Ci.type == "vm", Ci.status == "active").order_by(Ci.name)]
        for k in range(0, len(vms), 8):
            sy = System(code=f"SYS-{k // 8 + 1:04d}", name=f"Sys {k // 8}", name_norm=f"sys {k // 8}", criticality=k // 8 % 4 + 1, env="prod", status="active")
            db.add(sy)
            db.flush()
            db.add_all(SystemMember(ci_id=v, system_id=sy.id, source="manual") for v in vms[k:k + 8])
        db.commit()
        print(f"vCenters={N} VMs={len(vms)} systems={(len(vms) + 7) // 8}")
        dr.seed_demo(db)
        db.commit()
    from app import sources
    from app.models import DataSource
    with SessionLocal() as db:
        db.add(DataSource(kind="sophos", key="sp-p", name="Sophos demo", host="api.central.sophos.com", port=443, demo=True, enabled=True))
        db.commit()
        sources._cache.clear()
        try:
            collector.sync_endpoint(db, EndpointConfig(key="sp-p", name="Sophos demo", demo=True))
        except Exception as e:  # noqa: BLE001
            print("sophos demo skipped:", e)
        builder.build_all(db)
        cl = db.query(Ci.id).filter(Ci.type == "cluster").first()[0]
        sid = db.query(System.id).first()[0]
    c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"})
    for path in ("/api/health-score", f"/api/health-score/entity?ci={cl}", f"/api/health-score/entity?system={sid}", "/api/dr", "/api/endpoint",
                 "/api/reports/brief"):
        timed(path, lambda p=path: c.get(p).raise_for_status())
    print("endpoints:", len(c.get("/api/endpoint").json().get("endpoints", c.get("/api/endpoint").json().get("rows", []))))
    if os.environ.get("PROBE_PROFILE"):
        import cProfile
        import pstats
        pr = cProfile.Profile()
        pr.enable()
        c.get(os.environ["PROBE_PROFILE"])
        pr.disable()
        pstats.Stats(pr).sort_stats(os.environ.get("PROBE_SORT", "cumulative")).print_stats(int(os.environ.get("PROBE_N", "28")))
    with SessionLocal() as db:
        rep = hs.report(db)
        bad = [x["entity"] for x in rep["clusters"] + rep["systems"]
               if hs.entity(db, **({"ci": x["ciId"]} if "ciId" in x else {"system": x["id"]})) != x]
        print(f"entity == report row for {len(rep['clusters'])} clusters + {len(rep['systems'])} systems; mismatches: {bad}")
    print("-- segments")
    with SessionLocal() as db:
        from app import data_access
        timed("hs._graph", lambda: hs._graph(db))
        timed("hs.report", lambda: hs.report(db))
        timed("dr.system_members", lambda: dr.system_members(db))
        timed("  data_access.get_latest_combined", lambda: data_access.get_latest_combined(db, None))
        timed("dr.report", lambda: dr.report(db))
