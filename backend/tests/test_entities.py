"""Super app SA3: global search and entity pages (host / VM), filtered by role and feature."""
import unicodedata
import pytest

from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)

HOSTS = [{"host": "esx01.corp.local", "cluster": "PRD", "cores": 32, "ramGB": 512, "vcenterKey": "vc1", "vendor": "Dell Inc.",
          "model": "PowerEdge R750", "esxiVersion": "8.0.2", "cpuSockets": 2},
         {"host": "esx02.corp.local", "cluster": "PRD", "cores": 32, "ramGB": 512, "vcenterKey": "vc1"}]
VMS = [{"vm": "sql-prod-01", "cluster": "PRD", "host": "esx01.corp.local", "vcpu": 16, "ramGB": 128, "isPoweredOn": True,
        "ipAddress": "10.1.2.3", "vcenterKey": "vc1", "guestFullName": "Microsoft Windows Server 2022 (64-bit)", "guestId": "windows2019srvNext_64Guest"},
       {"vm": "old-app", "cluster": "PRD", "host": "esx01.corp.local", "vcpu": 2, "ramGB": 4, "isPoweredOn": False, "powerOffDays": 120,
        "vcenterKey": "vc1"}]


@pytest.fixture(autouse=True)
def _data(app_, monkeypatch):
    from app import data_access
    from app.services import entities
    entities._cache.clear()
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, VMS, []))


def test_search_hosts_vms_and_spend_codes_by_role(app_, editor):
    o = editor.post("/api/spend/opex", json=_opex(title="Bảo hành esx01 Dell R750",
                                                  assets=[{"serial": "SN-1", "vcenterKey": "vc1", "hostName": "esx01.corp.local"}])).json()
    viewer, nobody = _login(app_, "viewer1"), _login(app_, "nobody1")
    r = viewer.get("/api/search?q=esx01").json()["items"]
    types = [i["type"] for i in r]
    assert "host" in types and "opex" in types
    h = next(i for i in r if i["type"] == "host")
    assert h["entity"] == {"type": "host", "name": "esx01.corp.local", "vcenterKey": "vc1"}
    op = next(i for i in r if i["type"] == "opex")
    assert op["page"] == "spend-opex" and op["query"] == f"code={o['code']}"
    assert [i["type"] for i in viewer.get("/api/search?q=10.1.2").json()["items"]] == ["vm"]
    # No spend role: no business codes.
    assert all(i["type"] in ("host", "vm", "client") for i in nobody.get("/api/search?q=esx01").json()["items"])
    assert nobody.get(f"/api/search?q={o['code']}").json()["items"] == []
    assert viewer.get("/api/search?q=a").status_code == 422
    # Wildcards are literal.
    assert viewer.get("/api/search?q=%25%25").json()["items"] == []


def test_host_card_gathers_modules(app_, editor):
    editor.post("/api/spend/opex", json=_opex(assets=[{"serial": "SN-R750-01", "vcenterKey": "vc1", "hostName": "ESX01.corp.local"}]))
    viewer, nobody = _login(app_, "viewer1"), _login(app_, "nobody1")
    d = viewer.get("/api/entities/host?name=esx01.corp.local&vcenter=vc1").json()
    assert d["hardware"]["model"] == "PowerEdge R750" and d["capacity"]["vcpuUsed"] == 16 and d["capacity"]["vmCount"] == 1
    assert [v["name"] for v in d["vms"]] == ["sql-prod-01", "old-app"] and d["clusterStatus"]["hosts"] == 2
    assert d["devices"][0]["serial"] == "SN-R750-01"
    assert nobody.get("/api/entities/host?name=esx01.corp.local").json()["devices"] is None     # no spend role
    assert viewer.get("/api/entities/host?name=nope").status_code == 404


def test_vm_card_os_and_findings(app_):
    viewer = _login(app_, "viewer1")
    d = viewer.get("/api/entities/vm?name=sql-prod-01").json()
    assert d["host"] == "esx01.corp.local" and d["config"]["ipAddress"] == "10.1.2.3"
    assert d["os"]["category"] and d["os"]["label"]
    off = viewer.get("/api/entities/vm?name=old-app").json()
    assert any(f["typeLabel"] for f in off["findings"])                     # powered off for 120 days → finding
    assert viewer.get("/api/entities/vm?name=missing").status_code == 404


def test_license_off_hides_os_and_esxi(app_, admin):
    viewer = _login(app_, "viewer1")
    admin.put("/api/settings/features", json={"features": {"license": False}})
    try:
        assert viewer.get("/api/entities/vm?name=sql-prod-01").json()["os"] is None
        assert "esxiVersion" not in viewer.get("/api/entities/host?name=esx01.corp.local").json()["hardware"]
    finally:
        admin.put("/api/settings/features", json={"features": {"license": True}})


def test_devices_like_is_escaped(app_, editor):
    editor.post("/api/spend/opex", json=_opex(assets=[{"serial": "SN-X", "hostName": "esxA1.corp.local"}]))
    from app.services.entities import _devices_for_host
    from app.database import SessionLocal
    db = SessionLocal()
    assert _devices_for_host(db, "esx_1") == [] and _devices_for_host(db, "esx%") == []
    assert [d["serial"] for d in _devices_for_host(db, "esxa1")] == ["SN-X"]
    db.close()


def test_search_backup_clients_recent_window_only(app_):
    """QRY-02: clients come from the last CLIENT_WINDOW_DAYS of jobs (cached), not the whole table."""
    import datetime as dt
    from app.database import SessionLocal
    from app.models import BackupJob
    from app.services import entities
    now = dt.datetime.utcnow()
    with SessionLocal() as db:
        db.add_all([BackupJob(nbu_key="nbu-qry02", job_id=9100001, client_name="ZqRecent-Client01", start_time=now - dt.timedelta(days=3)),
                    BackupJob(nbu_key="nbu-qry02", job_id=9100002, client_name="ZqStale-Client02", start_time=now - dt.timedelta(days=200)),
                    BackupJob(nbu_key="nbu-qry02", job_id=9100003, client_name="sql-prod-01", start_time=now)])
        db.commit()
    try:
        entities._cache.clear()
        viewer = _login(app_, "viewer1")
        items = viewer.get("/api/search?q=zq").json()["items"]
        assert [(i["type"], i["label"]) for i in items] == [("client", "ZqRecent-Client01")]
        # A client that is also a VM shows once, as the VM.
        assert [i["type"] for i in viewer.get("/api/search?q=sql-prod").json()["items"]] == ["vm"]
    finally:
        with SessionLocal() as db:
            db.query(BackupJob).filter(BackupJob.nbu_key == "nbu-qry02").delete()
            db.commit()


def test_cluster_resolver_by_vcenter_and_ambiguity(app_):
    from app.cmdb.models import Ci, vc_key
    from app.database import SessionLocal
    ids = {}
    with SessionLocal() as db:
        for vc in ("vcA", "vcB"):
            c = Ci(type="cluster", name="ZqPRD", source_kind="vcenter", source_key=vc_key(vc, "ZqPRD"), status="active")
            db.add(c)
            db.flush()
            ids[vc] = c.id
        db.add(Ci(type="cluster", name="ZqOnly", source_kind="vcenter", source_key=vc_key("vcA", "ZqOnly"), status="active"))
        db.commit()
    try:
        c = _login(app_, "viewer1")
        assert c.get("/api/entities/cluster?name=ZqPRD&vcenter=vcB").json() == {"id": ids["vcB"]}
        assert c.get("/api/entities/cluster?name=ZqPRD").status_code == 404          # same name on two vCenters: no guessing
        assert c.get("/api/entities/cluster?name=ZqOnly").status_code == 200
        r = c.get("/api/entities/cluster?name=ZqNone&vcenter=vcA")
        assert (r.status_code, r.json()["detail"]) == (404, "Cluster chưa có trong sổ CI.")
    finally:
        with SessionLocal() as db:
            db.query(Ci).filter(Ci.name.like("Zq%"), Ci.type == "cluster").delete(synchronize_session=False)
            db.commit()


# ---------------------------------------------------------------- Đ2 / T-09: pattern + LIKE hits and their visibility
def _seed_search(db):
    import datetime as dt
    from app.cmdb.models import Ci
    from app.correlation.models import XcheckFinding
    from app.endpoint.models import EpEndpoint
    from app.events.models import OpsIncident
    from app.itsm.models import ItsmRequest
    from app.owners.models import System
    now = dt.datetime.utcnow()
    db.add_all([
        Ci(type="cluster", name="ZqClu", source_kind="vcenter", source_key="vcA:ZqClu", status="active", attrs='{"vcenterKey": "vcA"}'),
        Ci(type="storage_array", name="ZqArray", source_kind="storage", source_key="zqarr", status="active"),
        Ci(type="backup_client", name="zq-bkclient", source_kind="netbackup", source_key="zqbk", status="active"),
        XcheckFinding(code="S06-AB0001", rule="S06", subject_kind="serial", subject="X", level="bad", title="Opex trả bảo hành", detail="[]",
                      role_hint="spend", state="open", first_seen=now, last_seen=now),
        XcheckFinding(code="I01-AB0002", rule="I01", subject_kind="ip", subject="Y", level="bad", title="IP trùng", detail="[]",
                      state="open", first_seen=now, last_seen=now),
        ItsmRequest(source_key="sdp1", req_id="778899", subject="BI MAT subject", kind="new_vm", status="Open"),
        System(code="SYS-9901", name="ZqSystem", name_norm="zqsystem", owner_email="zq.owner@example.com", status="active", criticality=2, env="prod"),
        EpEndpoint(source_key="sp1", endpoint_id="e1", hostname="zq-endpoint-01", type="server", health="good")])
    db.flush()
    ids = {"bk": OpsIncident(group_key="g1", source="backup", title="Backup lỗi", status="open", peak_level="bad", opened_at=now, event_count=1),
           "hl": OpsIncident(group_key="g2", source="health", title="Cảm biến", status="open", peak_level="bad", opened_at=now, event_count=1)}
    db.add_all(ids.values())
    db.commit()
    return {k: v.id for k, v in ids.items()}


def _clean_search(db):
    from app.cmdb.models import Ci
    from app.correlation.models import XcheckFinding
    from app.endpoint.models import EpEndpoint
    from app.events.models import OpsIncident
    from app.itsm.models import ItsmRequest
    from app.owners.models import System
    for m in (XcheckFinding, ItsmRequest, EpEndpoint, OpsIncident):
        db.query(m).delete()
    db.query(System).filter(System.code == "SYS-9901").delete()
    db.query(Ci).filter(Ci.name.in_(["ZqClu", "ZqArray", "zq-bkclient"])).delete(synchronize_session=False)
    db.commit()


def test_search_pattern_and_like_hits_with_visibility(app_, editor):
    from app.database import SessionLocal
    from app.models import AppSetting
    with SessionLocal() as db:
        ids = _seed_search(db)
    try:
        viewer, nobody = _login(app_, "viewer1"), _login(app_, "nobody1")
        by = lambda c, q: {(i["type"], i["label"]): i for i in c.get(f"/api/search?q={q}").json()["items"]}   # noqa: E731
        # incident #N: visible; the backup one disappears with the Backup feature
        assert ("incident", f"Sự cố #{ids['hl']}") in by(viewer, f"%23{ids['hl']}")
        assert ("incident", f"Sự cố #{ids['hl']}") in by(viewer, "s%E1%BB%B1%20c%E1%BB%91%20" + str(ids["hl"]))      # "sự cố N", the way people type it
        from urllib.parse import quote
        for typed in ("sự  cố số %s", unicodedata.normalize("NFD", "Sự cố %s"), "SU CO #%s"):
            assert ("incident", f"Sự cố #{ids['hl']}") in by(viewer, quote(typed % ids["hl"])), typed
        assert ("incident", f"Sự cố #{ids['bk']}") in by(viewer, f"%23{ids['bk']}")
        # SDP request number: kind + status only, never the subject
        sdp = viewer.get("/api/search?q=7788").json()["items"]
        assert [(i["type"], i["label"], i["page"], i["query"]) for i in sdp if i["type"] == "sdp"] == [("sdp", "Phiếu #778899", "itsm-requests", "q=778899")]
        assert "BI MAT" not in str(sdp)
        # reconciliation codes: the Opex one only with a spend role
        assert ("xcheck", "S06-AB0001") in by(viewer, "S06-AB0")
        assert ("xcheck", "S06-AB0001") not in by(nobody, "S06-AB0") and ("xcheck", "I01-AB0002") in by(nobody, "I01-AB0")
        assert _login(app_, "viewer1").get("/api/search?q=CFG-ABC").status_code == 200      # CFG- codes read the cached baseline report
        # LIKE types
        got = by(viewer, "zq")
        assert got[("cluster", "ZqClu")]["entity"] == {"type": "cluster", "name": "ZqClu", "vcenterKey": "vcA"}
        assert ("storage_array", "ZqArray") in got and ("endpoint", "zq-endpoint-01") in got
        sysh = got[("system", "SYS-9901 — ZqSystem")]
        assert sysh["page"] == "systems" and sysh["query"].startswith("id=")
        assert ("system", "SYS-9901 — ZqSystem") in by(viewer, "zq.owner")
        # Backup off: no backup incident, no backup_client CI (and no client hit)
        with SessionLocal() as db:
            prev = db.get(AppSetting, "feature.backup")
            prev = prev.value if prev else None
            db.merge(AppSetting(key="feature.backup", value="false"))
            db.commit()
        try:
            assert ("incident", f"Sự cố #{ids['bk']}") not in by(viewer, f"%23{ids['bk']}")
            assert not [k for k in by(viewer, "zq") if k[1] == "zq-bkclient"]
        finally:
            with SessionLocal() as db:
                if prev is None:
                    db.query(AppSetting).filter(AppSetting.key == "feature.backup").delete()
                else:
                    db.merge(AppSetting(key="feature.backup", value=prev))
                db.commit()
    finally:
        with SessionLocal() as db:
            _clean_search(db)


def test_search_has_no_total_cap_but_keeps_per_type_cap_and_spend(app_, editor, monkeypatch):
    """C-32: only the per-type cap applies; the Opex code is still there."""
    many_h = [{"host": f"zz-host{i}", "cluster": "PRD", "vcenterKey": "vc1"} for i in range(30)]
    many_v = [{"vm": f"zz-vm{i}", "cluster": "PRD", "host": "zz-host0", "vcenterKey": "vc1"} for i in range(30)]
    from app import data_access
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (many_h, many_v, []))
    o = editor.post("/api/spend/opex", json=_opex(title="zz hợp đồng")).json()
    items = _login(app_, "viewer1").get("/api/search?q=zz").json()["items"]
    assert sum(i["type"] == "host" for i in items) == 8 and sum(i["type"] == "vm" for i in items) == 8
    assert any(i["type"] == "opex" and o["code"] in i["label"] for i in items)


def test_like_pattern_escapes_wildcards():
    from app.shared.text import like_pattern
    assert like_pattern("a_b%c\\d") == "%a\\_b\\%c\\\\d%"


def test_search_underscore_and_percent_are_literal(app_):
    """C-30: `a_b` finds the cluster / system named so (not `a b`); `%` is not a wildcard."""
    from app.cmdb.models import Ci
    from app.database import SessionLocal
    from app.owners.models import System
    with SessionLocal() as db:
        db.add_all([Ci(type="cluster", name="Zq_a_b", source_kind="vcenter", source_key="vcA:Zq_a_b", status="active", attrs='{"vcenterKey": "vcA"}'),
                    Ci(type="cluster", name="Zq-axb", source_kind="vcenter", source_key="vcA:Zq-axb", status="active", attrs='{"vcenterKey": "vcA"}'),
                    System(code="SYS-9902", name="Zq_sys", name_norm="zq_sys", status="active", criticality=2, env="prod")])
        db.commit()
    try:
        c = _login(app_, "viewer1")
        names = [i["label"] for i in c.get("/api/search?q=zq_a_b").json()["items"]]
        assert "Zq_a_b" in names and "Zq-axb" not in names
        assert any("Zq_sys" in i["label"] for i in c.get("/api/search?q=zq_sys").json()["items"])
        assert c.get("/api/search?q=%25%25").json()["items"] == []
    finally:
        with SessionLocal() as db:
            db.query(Ci).filter(Ci.name.like("Zq%")).delete(synchronize_session=False)
            db.query(System).filter(System.code == "SYS-9902").delete()
            db.commit()


def test_search_exact_name_first_cut_types_counted_and_full(app_, monkeypatch):
    hosts = [{"host": f"qq-esx{i:02d}", "cluster": "C", "vcenterKey": "vc1"} for i in range(11)] + [{"host": "qq", "cluster": "C", "vcenterKey": "vc1"}]
    from app.services import entities as svc
    from app import data_access
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (hosts, [], []))
    svc._cache.clear()
    c = _login(app_, "viewer1")
    r = c.get("/api/search?q=qq").json()
    assert [i["label"] for i in r["items"]][:2] == ["qq", "qq-esx00"] and len(r["items"]) == 8 and r["more"] == {"host": 12}
    full = c.get("/api/search?q=qq&full=host").json()
    assert len(full["items"]) == 12 and full["more"] == {}
    assert c.get("/api/search?q=qq&full=x").status_code == 422
    svc._cache.clear()
