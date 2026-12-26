"""Backup module: NetBackup payload parsing, analysis criteria, demo sync and API."""
import datetime as dt
import json

import time_machine

from app.backup import analysis, client, status_codes

NOW = dt.datetime(2026, 11, 11, 3, 0, 0)  # 10:00 VN


# ---------------------------------------------------------------------------
# Parsers (shapes of the NetBackup REST API)
# ---------------------------------------------------------------------------
def test_parse_job_payload():
    j = client.parse_job({"type": "job", "id": "101", "attributes": {
        "jobId": 101, "parentJobId": 101, "jobType": "BACKUP", "policyName": "P1", "policyType": "VMware",
        "scheduleType": "FULL", "clientName": "App01.corp.local", "state": "DONE", "status": 1,
        "startTime": "2026-11-10T15:00:00.000Z", "endTime": "2026-11-10T16:30:00.000Z", "elapsedTime": "PT1H30M",
        "kilobytesTransferred": 1048576}})
    assert j["jobId"] == 101 and j["parentJobId"] is None  # parentJobId == jobId means "no parent"
    assert j["category"] == "backup" and j["elapsedSec"] == 5400
    assert j["startTime"] == dt.datetime(2026, 11, 10, 15, 0) and j["status"] == 1
    running = client.parse_job({"attributes": {"jobId": 5, "jobType": "BACKUP", "state": "ACTIVE", "status": 0,
                                               "startTime": "2026-11-10T15:00:00Z", "endTime": "1970-01-01T00:00:00Z"}})
    assert running["status"] is None and running["endTime"] is None
    assert client.parse_job({"attributes": {"jobId": 6, "jobType": "DUPLICATION"}})["category"] == "copy"


def test_parse_policy_and_pool():
    p = client.parse_policy({"type": "policy", "id": "WIN-FS", "attributes": {"policy": {
        "policyName": "WIN-FS", "policyType": "MS-Windows", "policyAttributes": {"active": False, "storage": "stu1"},
        "clients": [{"hostName": "fs01"}, {"hostName": "fs02"}],
        "schedules": [{"scheduleName": "Full", "scheduleType": "FULL", "frequencySeconds": 604800,
                       "backupCopies": {"copies": [{"retentionPeriod": {"value": 4, "unit": "WEEKS"}}]}}]}}})
    assert p["active"] is False and p["clients"] == ["fs01", "fs02"] and p["schedules"][0]["retention"] == "4 weeks"
    pool = client.parse_disk_pool({"id": "dp1", "attributes": {"name": "dp1", "sType": "PureDisk", "usableSizeBytes": 1000,
                                                               "availableSpaceBytes": 250, "highWaterMark": 98}})
    assert pool["usedBytes"] == 750 and pool["state"] == "UP"
    vols = client.parse_disk_pool({"id": "dp2", "attributes": {"diskVolumes": [
        {"totalCapacityBytes": 600, "freeCapacityBytes": 100, "state": "UP"}, {"totalCapacityBytes": 400, "freeCapacityBytes": 100, "state": "DOWN"}]}})
    assert vols["totalBytes"] == 1000 and vols["usedBytes"] == 800 and vols["state"] == "DOWN"


def test_client_key_and_codes():
    assert client.client_key("SRV01.Corp.Local") == "srv01" and client.client_key("10.1.2.3") == "10.1.2.3"
    assert status_codes.outcome(0) == "success" and status_codes.outcome(1) == "partial" and status_codes.outcome(58) == "failed"
    assert status_codes.group_of(58) == "client" and status_codes.group_of(129) == "storage" and status_codes.group_of(99999) == "other"


# ---------------------------------------------------------------------------
# Analysis criteria
# ---------------------------------------------------------------------------
def _job(jid, client_name, status, hours_ago, parent=None, jtype="BACKUP", policy="P1", ptype="Standard"):
    st = NOW - dt.timedelta(hours=hours_ago)
    return {"nbuKey": "n1", "jobId": jid, "parentJobId": parent, "jobType": jtype, "category": client.job_category(jtype),
            "policyName": policy, "policyType": ptype, "scheduleType": "FULL", "clientName": client_name,
            "clientKey": client.client_key(client_name), "state": "DONE" if status is not None else "ACTIVE",
            "status": status, "startTime": st, "endTime": st + dt.timedelta(hours=1) if status is not None else None,
            "elapsedSec": 3600, "kbytes": 1024 ** 2}


def test_analysis_rates_rpo_and_coverage():
    jobs = [
        # VMware run: parent 1 → snapshot 2 → backup 3 (only the leaf job 3 is counted)
        _job(1, "nbu-master", 0, 10, ptype="VMware"), _job(2, "vm-ok", 0, 10, parent=1, jtype="SNAPSHOT", ptype="VMware"),
        _job(3, "vm-ok", 0, 10, parent=2, ptype="VMware"),
        # fs03: two failures in a row after an old success → consecutive failure (critical)
        _job(10, "fs03", 0, 80), _job(11, "fs03", 58, 50), _job(12, "fs03", 58, 26),
        # db01: last success 40 h ago → over the nightly RPO (fixed window 20:00→04:00: 24 + 8 + 1 = 33 h)
        _job(20, "db01.corp.local", 0, 41),
        # app02: partial success only
        _job(30, "app02", 1, 5),
    ]
    policies = [{"nbuKey": "n1", "name": "P1", "policyType": "Standard", "active": True, "clients": ["ghost01"], "schedules": []}]
    vms = [{"vm": "vm-ok", "isPoweredOn": True, "vcenterKey": "vc", "cluster": "C1"},
           {"vm": "VM-NEW", "isPoweredOn": True, "vcenterKey": "vc", "cluster": "C1", "guestHostname": "db01.corp.local"},
           {"vm": "orphan", "isPoweredOn": True, "vcenterKey": "vc", "cluster": "C1"},
           {"vm": "vCLS-1", "isPoweredOn": True, "vcenterKey": "vc", "cluster": "C1"},
           {"vm": "off", "isPoweredOn": False, "vcenterKey": "vc", "cluster": "C1"}]
    r = analysis.analyze(jobs, policies, [], [], vms, analysis.BackupThresholds(), NOW, days=7)
    k = r["kpis"]
    assert k["jobs"] == 6 and k["failed"] == 2 and k["partial"] == 1  # parent + snapshot not counted
    assert k["successRate"] == round(4 * 100 / 6, 1)
    by = {c["key"]: c for c in r["clients"]}
    assert by["fs03"]["status"] == "crit" and by["fs03"]["consecutiveFail"] == 2
    assert by["db01"]["status"] == "warn" and by["db01"]["statusLabel"] == "Quá RPO"
    assert by["app02"]["status"] == "warn" and by["vm-ok"]["status"] == "ok"
    assert by["ghost01"]["status"] == "crit" and by["ghost01"]["statusLabel"] == "Không có job"
    assert "nbu-master" not in by  # parent discovery job is not a client
    cov = r["coverage"]
    assert cov["total"] == 3 and cov["protected"] == 2 and cov["unprotected"] == 1  # db01 matched via guest hostname
    assert cov["excluded"] == 1 and cov["poweredOff"] == 1
    assert r["readiness"] == "crit" and r["failureGroups"][0]["group"] == "client"
    assert sum(d["byGroup"].get("client", 0) for d in r["daily"]) == 2 and all(sum(d["byGroup"].values()) == d["failed"] for d in r["daily"])


def test_storage_forecast_and_thresholds():
    hist = [{"nbuKey": "n1", "name": "dp", "totalBytes": 100.0, "usedBytes": 70.0 + d, "capturedAt": NOW - dt.timedelta(days=10 - d)}
            for d in range(11)]
    latest = [{**hist[-1], "storageType": "PureDisk", "highWaterPct": 98.0, "state": "UP", "freeBytes": 20.0}]
    r = analysis.analyze([], [], latest, hist, None, analysis.BackupThresholds(), NOW, days=7)
    s = r["storage"][0]
    assert s["usedPct"] == 80.0 and s["daysToFull"] == 18 and s["status"] == "warn"
    # shared metrics.linear_forecast: shrinking pool → no full date; history under 3 days → no forecast
    shrink = [{**h, "usedBytes": 80.0 - d} for d, h in enumerate(hist)]
    s = analysis.analyze([], [], [{**latest[0], "usedBytes": 70.0}], shrink, None, analysis.BackupThresholds(), NOW, days=7)["storage"][0]
    assert s["daysToFull"] is None and s["growthTBPerDay"] is not None and s["status"] == "ok"
    s = analysis.analyze([], [], latest, hist[-2:], None, analysis.BackupThresholds(), NOW, days=7)["storage"][0]
    assert s["daysToFull"] is None and s["growthTBPerDay"] is None
    th = analysis.thresholds_from({"backup_rpo_hours": "48", "backup_consecutive_fail": "3", "backup_coverage_exclude": "tmp"})
    assert th.rpo_hours == 48.0 and th.consecutive_fail == 3 and th.coverage_exclude == "tmp"
    assert analysis.check_thresholds(th) is None
    assert analysis.check_thresholds(analysis.thresholds_from({"backup_coverage_exclude": "x" * 256}))[0] == "coverage_exclude"      # refused, never cut


# ---------------------------------------------------------------------------
# Demo sync + API
# ---------------------------------------------------------------------------
def test_demo_sync_upsert_and_api():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.database import SessionLocal, ensure_schema
    from app.models import BackupJob
    ensure_schema()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        first = c.post("/api/backup/servers/nbu-test/sync").json()
        assert first["ok"] and first["jobs"] > 100 and first["pools"] == 3
        db = SessionLocal()
        n1 = db.query(BackupJob).count()
        c.post("/api/backup/sync-all")
        assert db.query(BackupJob).count() == n1  # re-sync updates, never duplicates
        db.close()
        s = c.get("/api/backup/summary?days=7").json()
        assert s["kpis"]["jobs"] > 0 and s["storage"] and s["policies"] and s["findings"]
        assert c.get("/api/backup/jobs?days=7&outcome=failed").json()["total"] > 0
        # restore points of a VM client + what-if on its real baseline (catalog Full size, Incr change rate)
        import datetime as dt
        from app.backup import client as nbu, demo_generator
        from app.config import get_settings
        from app.dr import service as dr
        cfg = next(x for x in get_settings().netbackups() if x.key == "nbu-test")
        db = SessionLocal()                                   # no vCenter here: the catalog of the policy's fallback VMs
        now = dt.datetime.utcnow()
        dr.store_restore_images(db, cfg.key, [nbu.parse_image(x) for x in demo_generator.images_payload(cfg, ["app-vm-001"], now)], now)
        db.commit()
        db.close()
        key = "app-vm-001"
        d = c.get(f"/api/dr/clients/{key}").json()
        assert d["summary"]["restorable"] > 5 and d["points"][0]["chain"] and d["policies"] and len(d["calendar"]) == 42
        assert d["baseline"]["sizeSource"] == "full" and d["baseline"]["from"] == "catalog" and 1 < d["baseline"]["changePct"] < 6
        cur = d["policies"][0]["schedules"]
        sim = c.post("/api/dr/simulate", json={"sizeGB": d["baseline"]["sizeGB"], "changePct": d["baseline"]["changePct"],
                                               "scenarios": [{"name": "Hiện tại", "schedules": cur},
                                                             {"name": "Giả định", "schedules": [dict(x, retentionDays=60) for x in cur]}]}).json()
        now_, new_ = (x["summary"] for x in sim["scenarios"])
        assert new_["storedGB"] > now_["storedGB"] and new_["points"] > now_["points"]
        assert c.post("/api/dr/simulate", json={"sizeGB": 1, "changePct": 1, "scenarios": []}).status_code == 422
        sysid = c.post("/api/systems", json={"name": "Hệ thống diễn tập"}).json()["id"]      # a drill entry corrected in place
        body = {"systemId": sysid, "on": dt.date.today().isoformat(), "vm": "", "performedBy": "Người sửa", "result": "partial"}
        drill = c.post("/api/dr/drills", json={**body, "performedBy": "Người ghi"}).json()["drills"][0]
        after = c.put(f"/api/dr/drills/{drill['id']}", json=body)
        assert after.status_code == 200 and next(x for x in after.json()["drills"] if x["id"] == drill["id"])["performedBy"] == "Người sửa"
        assert c.put(f"/api/dr/drills/{drill['id']}", json={**body, "result": "x"}).status_code == 422 and c.put("/api/dr/drills/0", json=body).status_code == 404
        # undo gives the record back word for word, also a pass from before the proof rule, once
        from app.dr.models import RestoreDrill
        url = f"/api/dr/drills/{drill['id']}"
        row = lambda: (lambda s: ([getattr(r, k.key) for r in s.query(RestoreDrill).filter_by(id=drill["id"]) for k in RestoreDrill.__table__.columns], s.close())[0])(SessionLocal())  # noqa: E731
        with SessionLocal() as s:
            s.query(RestoreDrill).filter_by(id=drill["id"]).update({"result": "ok", "drilled_on": dt.date(2020, 1, 1), "vm": "vm-da-roi"})
            s.commit()
        was = row()
        good = {**body, "result": "ok", "rtoMinutes": 45, "evidence": "BB-01"}
        assert c.post("/api/dr/drills", json={**good, "evidence": ""}).status_code == 422
        assert c.put(url, json=good).status_code == 200 and row() != was
        assert c.put(url, json={**good, "evidence": ""}).status_code == 422                    # a refused edit leaves the kept copy alone
        assert c.post(url + "/restore").status_code == 200 and row() == was and c.post(url + "/restore").status_code == 409
        assert c.delete(url).status_code == 200 and row() == []
        assert c.post(url + "/restore").status_code == 200 and row() == was
        assert c.delete(url).status_code == 200
        with SessionLocal() as s:                                                                 # the id went to another record: not touched
            s.add(RestoreDrill(id=drill["id"], system_id=sysid, drilled_on=dt.date(2026, 1, 1), performed_by="Khác", result="failed"))
            s.commit()
        other = row()
        assert c.post(url + "/restore").status_code == 409 and row() == other
        assert c.delete(url).status_code == 200
        from app.owners.models import System
        with SessionLocal() as s:                                                                 # its system is gone: a message, not an error page
            s.delete(s.get(System, sysid))
            s.commit()
        gone = c.post(url + "/restore")
        assert gone.status_code == 409 and "hệ thống" in gone.json()["detail"] and row() == []
        th = c.put("/api/backup/thresholds", json={"rpo_hours": 30}).json()
        import json
        from app.models import AuditLog
        with SessionLocal() as s:       # who changed it, from what to what
            assert json.loads(s.query(AuditLog).filter(AuditLog.action == "backup.thresholds").order_by(AuditLog.id.desc()).first().detail)["rpo_hours"][1] == 30
        assert th["values"]["rpo_hours"] == 30
        pdf = c.get("/api/backup/report/pdf?days=7")
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and "_dieu_hanh_" in pdf.headers["content-disposition"]
        tech = c.get("/api/backup/report/pdf?days=7&view=technical&server=nbu-test")
        assert tech.status_code == 200 and tech.content[:4] == b"%PDF" and "_ky_thuat_" in tech.headers["content-disposition"]
        assert c.get("/api/backup/report/pdf?view=planning").status_code == 422
        xlsx = c.get("/api/backup/report/xlsx?days=7")
        assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
        assert c.get("/api/health").json()["app"] == "Infra Capacity Ops Management"


# ---------------------------------------------------------------------------
# TLS: NetBackup internal CA has no keyUsage extension (rejected by Python 3.13 strict mode)
# ---------------------------------------------------------------------------
def _nbu_like_pki(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    now = time_machine.escape_hatch.datetime.datetime.now(dt.timezone.utc)          # OpenSSL checks against the real clock
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "NBU Internal CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(1).not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=1))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))  # deliberately no KeyUsage, like the NetBackup CA
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
            .issuer_name(ca_name).public_key(key.public_key()).serial_number(2)
            .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    pem = lambda c: c.public_bytes(serialization.Encoding.PEM)  # noqa: E731
    (tmp_path / "ca.pem").write_bytes(pem(ca))
    (tmp_path / "srv.pem").write_bytes(pem(leaf))
    (tmp_path / "srv.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                                         serialization.NoEncryption()))
    return tmp_path


def _https_server(pki):
    import json
    import ssl
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = json.dumps({"data": []}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), H)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(pki / "srv.pem"), str(pki / "srv.key"))
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _cfg(port, **kw):
    from app.config import NetBackupConfig
    return NetBackupConfig("t", "t", kw.get("host", "localhost"), port, "KEY", "", "", "unixpwd", "", kw.get("verify", True),
                           "8.0", timeout=5, ca_cert=kw.get("ca", ""))


def test_ssl_context_flags():
    import ssl
    off = client.nbu_ssl_context(_cfg(1, verify=False))
    assert off.verify_mode == ssl.CERT_NONE and not off.check_hostname
    on = client.nbu_ssl_context(_cfg(1))
    assert on.verify_mode == ssl.CERT_REQUIRED and on.check_hostname
    assert not on.verify_flags & getattr(ssl, "VERIFY_X509_STRICT", 0)
    try:
        client.nbu_ssl_context(_cfg(1, ca="/no/such/ca.pem"))
        raise AssertionError("missing CA file must fail")
    except client.NetBackupError as exc:
        assert "CA_CERT" in str(exc)


def test_ssl_accepts_netbackup_ca_without_key_usage(tmp_path):
    import ssl
    pki = _nbu_like_pki(tmp_path)
    srv = _https_server(pki)
    port = srv.server_address[1]
    since = dt.datetime(2026, 11, 1)
    try:
        assert client.NetBackupClient(_cfg(port, ca=str(pki / "ca.pem"))).fetch_jobs(since) == []
        if hasattr(ssl, "VERIFY_X509_STRICT"):  # the strict default is exactly what the shared context removes
            strict = client.NetBackupClient(_cfg(port, ca=str(pki / "ca.pem")))
            strict.ctx.verify_flags |= ssl.VERIFY_X509_STRICT
            try:
                strict.fetch_jobs(since)
                raise AssertionError("strict mode should reject the CA")
            except client.NetBackupError as exc:
                assert "key usage" in str(exc).lower()
        for bad in (_cfg(port), _cfg(port, ca=str(pki / "ca.pem"), host="127.0.0.1")):  # no CA / wrong host name
            try:
                client.NetBackupClient(bad).fetch_jobs(since)
                raise AssertionError("verification must fail")
            except client.NetBackupError as exc:
                assert "không được tin cậy" in str(exc)
        assert client.NetBackupClient(_cfg(port, verify=False)).fetch_jobs(since) == []
    finally:
        srv.shutdown()


def test_query_string_is_tomcat_safe(monkeypatch):
    """NetBackup's API runs on Tomcat, which answers 400 to a raw '[' or ']' in the URL."""
    import urllib.parse
    seen = []

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b'{"data": []}'

    monkeypatch.setattr(client.urllib.request, "urlopen", lambda req, **kw: (seen.append(req.full_url), _Resp())[1])
    client.NetBackupClient(_cfg(1556, verify=False)).fetch_jobs(dt.datetime(2026, 11, 1))
    query = seen[0].split("?", 1)[1]
    assert "[" not in query and "]" not in query and " " not in query
    q = urllib.parse.parse_qs(query)
    assert q["page[limit]"] == ["100"] and q["page[offset]"] == ["0"]
    assert q["filter"] == ["startTime ge 2026-11-01T00:00:00.000Z"]


def test_error_detail_from_json_and_html():
    import io
    import urllib.error
    j = urllib.error.HTTPError("u", 400, "", {}, io.BytesIO(b'{"errorCode":9973,"errorMessage":"Invalid filter"}'))
    assert client._error_detail(j) == "Invalid filter (errorCode 9973)"
    h = urllib.error.HTTPError("u", 400, "", {}, io.BytesIO(b"<html><body><h1>HTTP Status 400 - Bad Request</h1></body></html>"))
    assert client._error_detail(h) == "HTTP Status 400 - Bad Request"


def test_backup_scope_rules_and_coverage():
    rules = [{"vcenterKey": "vc1", "cluster": "PROD-A"}, {"vcenterKey": "vc2"}, {"vcenterKey": "vc1", "cluster": "MIX", "host": "esx9"}]
    assert analysis.in_scope({"vcenterKey": "vc1", "cluster": "PROD-A", "host": "esx1"}, rules)
    assert analysis.in_scope({"vcenterKey": "vc2", "cluster": "ANY", "host": "x"}, rules)          # whole vCenter
    assert analysis.in_scope({"vcenterKey": "vc1", "cluster": "MIX", "host": "esx9"}, rules)      # single host
    assert not analysis.in_scope({"vcenterKey": "vc1", "cluster": "MIX", "host": "esx1"}, rules)
    assert not analysis.in_scope({"vcenterKey": "vc1", "cluster": "DEV", "host": "esx1"}, rules)
    assert analysis.in_scope({"vcenterKey": "vc1", "cluster": "DEV"}, [])                        # no rules = everything
    vms = [{"vm": "prod-app", "isPoweredOn": True, "vcenterKey": "vc1", "cluster": "PROD-A", "host": "esx1"},
           {"vm": "dev-app", "isPoweredOn": True, "vcenterKey": "vc1", "cluster": "DEV", "host": "esx5"},
           {"vm": "dr-db", "isPoweredOn": True, "vcenterKey": "vc2", "cluster": "DR", "host": "esx7"}]
    jobs = [_job(1, "prod-app", 0, 5)]
    r = analysis.analyze(jobs, [], [], [], vms, analysis.BackupThresholds(), NOW, days=7,
                         scope=[{"vcenterKey": "vc1", "cluster": "PROD-A"}, {"vcenterKey": "vc2", "cluster": "DR"}])
    cov = r["coverage"]
    assert cov["scopeActive"] and cov["outOfScope"] == 1 and cov["total"] == 2
    assert cov["protected"] == 1 and [v["vm"] for v in cov["unprotectedVms"]] == ["dr-db"]   # dev-app no longer flagged
    assert "vc1 / PROD-A" in cov["scopeLabel"] and "vc2 / DR" in cov["scopeLabel"]


def test_scope_api_roundtrip():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        rules = [{"vcenterKey": "vc1", "cluster": "PROD-A"}, {"vcenterKey": "vc2", "cluster": "PROD-B"}, {"vcenterKey": "vc2", "cluster": "PROD-B"}]
        out = c.put("/api/backup/scope", json={"rules": rules}).json()
        assert out["rules"] == [{"vcenterKey": "vc1", "cluster": "PROD-A", "host": None}, {"vcenterKey": "vc2", "cluster": "PROD-B", "host": None}]
        assert c.put("/api/backup/scope", json={"rules": [{"vcenterKey": "vc1", "host": "esx1"}]}).status_code == 400
        assert c.get("/api/backup/scope").json()["rules"] == out["rules"]
        assert c.put("/api/backup/scope", json={"rules": []}).json()["rules"] == []


def test_ensure_schema_retries_concurrent_create(monkeypatch):
    """Old and new pod starting together on an empty DB: the second CREATE TABLE fails once."""
    from sqlalchemy.exc import IntegrityError
    from app import database
    calls = {"n": 0}
    real = database.Base.metadata.create_all

    def flaky(**kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise IntegrityError("CREATE TABLE users", {}, Exception("duplicate key pg_type_typname_nsp_index"))
        return real(**kw)

    monkeypatch.setattr(database.Base.metadata, "create_all", flaky)
    monkeypatch.setattr("time.sleep", lambda s: None)
    database.ensure_schema()
    assert calls["n"] == 2


# ---------------------------------------------------------------------------
# Backup schedule (nightly window 20:00 → 04:00 next day)
# ---------------------------------------------------------------------------
def _vn_utc(y, m, d, hh, mm=0):
    """VN local time → naive UTC (how job times are stored)."""
    return dt.datetime(y, m, d, hh, mm) - dt.timedelta(hours=7)


def _sjob(jid, client_name, status, start, end, stype="DIFFERENTIAL_INCREMENTAL", policy="CORE-EQ-DB"):
    return {"nbuKey": "n1", "jobId": jid, "parentJobId": None, "jobType": "BACKUP", "category": "backup", "policyName": policy,
            "policyType": "Standard", "scheduleType": stype, "clientName": client_name, "clientKey": client.client_key(client_name),
            "state": "DONE" if status is not None else "ACTIVE", "status": status, "startTime": start, "endTime": end,
            "elapsedSec": 3600, "kbytes": 1024 ** 2}


def test_schedule_excel_import_and_rules():
    from app.backup import schedule as bs
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    def block(row, name, full, start, end, ret, incr=True):
        ws.cell(row=row, column=2, value=name)
        for i, d in enumerate(days):
            ws.cell(row=row + 2, column=2 + i, value=d)
            col = chr(66 + i)
            ws.cell(row=row + 3, column=2 + i, value=f'=IF({col}{row + 2}=$K${row + 2},"Full Backup","{"Incremental" if incr else ""}")')
            ws.cell(row=row + 4, column=2 + i, value=f'=IF({col}{row + 3}="","","Restore point")')
        for k, (label, val) in enumerate([("Full Backup", full), ("Full backup Retention (days)", ret), ("Date of creation", None),
                                          ("Start time", dt.time(*start)), ("End Time", dt.time(*end))]):
            ws.cell(row=row + 2 + k, column=10, value=label)
            ws.cell(row=row + 2 + k, column=11, value=val)
    block(2, "P-CORE-EQUITY", "Friday", (20, 0), (4, 0), 14)
    block(12, "OTBK-TRADE", "Thursday", (22, 0), (4, 0), 90, incr=False)
    buf = io.BytesIO()
    wb.save(buf)
    rules = {r["system"]: r for r in bs.parse_schedule_xlsx(buf.getvalue())}
    assert set(rules) == {"P-CORE-EQUITY", "OTBK-TRADE"}
    eq, ot = rules["P-CORE-EQUITY"], rules["OTBK-TRADE"]
    assert eq["fullDays"] == [4] and eq["incrDays"] == [0, 1, 2, 3, 5, 6] and eq["startTime"] == "20:00" and eq["endTime"] == "04:00"
    assert ot["fullDays"] == [3] and ot["incrDays"] == [] and ot["retentionDays"] == 90
    assert round(bs.rule_rpo_hours(eq, 60)) == 33 and round(bs.rule_rpo_hours(ot, 60)) == 175
    assert bs.retention_days("2 weeks") == 14 and bs.retention_days("90 days") == 90
    assert bs.policy_matches({"policyPatterns": "core-eq-*, VM-TRADE"}, "CORE-EQ-DB") and not bs.policy_matches({"policyPatterns": ""}, "X")


def test_schedule_nightly_compliance_across_midnight():
    from app.backup import schedule as bs
    rule = bs.validate_rule({"system": "P-CORE-EQUITY", "policyPatterns": "CORE-EQ-*", "fullDays": "Friday",
                             "incrDays": "Mon,Tue,Wed,Thu,Sat,Sun", "startTime": "20:00", "endTime": "04:00", "retentionDays": 14})
    # Nights of Mon 2026-11-02 .. Sun 11-08, evaluated on Mon 11-09 at 10:00 VN
    jobs = [
        _sjob(1, "db1", 0, _vn_utc(2026, 11, 2, 20), _vn_utc(2026, 11, 3, 1)),                 # Mon ok
        _sjob(2, "db1", 0, _vn_utc(2026, 11, 4, 0, 30), _vn_utc(2026, 11, 4, 3)),              # Tue night, started after midnight → still Tue
        _sjob(3, "db1", 0, _vn_utc(2026, 11, 4, 20), _vn_utc(2026, 11, 5, 6)),                 # Wed: ends 06:00 > 04:00 + 1h → late
        _sjob(4, "db1", 58, _vn_utc(2026, 11, 5, 20), _vn_utc(2026, 11, 5, 21)),               # Thu: fails …
        _sjob(5, "db1", 0, _vn_utc(2026, 11, 5, 22), _vn_utc(2026, 11, 6, 2)),                 # … retried OK same night → ok
        _sjob(6, "db1", 0, _vn_utc(2026, 11, 6, 20), _vn_utc(2026, 11, 7, 3)),                 # Fri: incremental only → wrong type
        _sjob(7, "db1", 13, _vn_utc(2026, 11, 7, 20), _vn_utc(2026, 11, 7, 22)),               # Sat: failed
        # Sun: nothing → missing
    ]
    now = _vn_utc(2026, 11, 9, 10)
    res = bs.evaluate([rule], jobs, [{"name": "CORE-EQ-DB", "schedules": [{"name": "Full", "type": "FULL", "retention": "1 weeks"}]}],
                      now, days=7, grace_minutes=60)
    r = res["rules"][0]
    by = {c["date"]: c["status"] for c in r["nights"]}
    assert by == {"2026-11-02": "ok", "2026-11-03": "ok", "2026-11-04": "late", "2026-11-05": "ok", "2026-11-06": "wrongtype",
                  "2026-11-07": "failed", "2026-11-08": "missing"}   # at 10:00 Monday the latest night is Sunday
    assert r["compliancePct"] == round(3 * 100 / 7, 1) and r["evaluated"] == 7
    assert r["retentionIssues"] == ["CORE-EQ-DB/Full: 1 weeks"]
    titles = " | ".join(f[2] for f in res["findings"])
    assert "2 đêm backup thiếu / lỗi" in titles and "đêm Full không chạy Full" in titles and "retention" in titles


def test_weekly_schedule_rpo_not_flagged():
    from app.backup import schedule as bs
    rule = bs.validate_rule({"system": "OTBK-TRADE", "policyPatterns": "OTBK-*", "fullDays": "Thursday", "incrDays": "",
                             "startTime": "22:00", "endTime": "04:00", "retentionDays": 90})
    jobs = [_sjob(1, "otbk1", 0, _vn_utc(2026, 11, 5, 22), _vn_utc(2026, 11, 6, 2), stype="FULL", policy="OTBK-TRADE")]
    now = _vn_utc(2026, 11, 10, 10)    # Tuesday, 104 h after the Thursday Full
    r = analysis.analyze(jobs, [{"nbuKey": "n1", "name": "OTBK-TRADE", "policyType": "Standard", "active": True, "clients": [],
                                  "schedules": []}], [], [], None, analysis.BackupThresholds(), now, days=7, schedules=[rule])
    c = next(c for c in r["clients"] if c["key"] == "otbk1")
    assert c["status"] == "ok" and c["rpoHours"] == 176.0   # 7 days + 8 h window + 2 h grace
    assert not any(p["statusLabel"] == "Không chạy" for p in r["policies"])
    night = {n["date"]: n["status"] for n in r["schedule"]["rules"][0]["nights"]}
    assert night["2026-11-05"] == "ok" and r["kpis"]["scheduleCompliancePct"] == 100.0


def test_policy_partial_every_night_is_not_ok():
    """One system, no good night in the week: the policy that only ends partial is watched, the one that only ends late is not blamed for it."""
    from app.backup import schedule as bs
    rule = bs.validate_rule({"system": "OTBK", "policyPatterns": "OTBK-*", "fullDays": "Mon,Tue,Wed,Thu,Fri,Sat,Sun", "incrDays": "",
                             "startTime": "20:00", "endTime": "04:00"})
    jobs = [j for d in range(2, 9) for j in (
        _sjob(d, "a1", 1, _vn_utc(2026, 11, d, 20), _vn_utc(2026, 11, d, 21), stype="FULL", policy="OTBK-A"),
        _sjob(200 + d, "a2", 0, _vn_utc(2026, 11, d, 20), _vn_utc(2026, 11, d, 21), stype="FULL", policy="OTBK-A"),
        _sjob(100 + d, "b1", 0, _vn_utc(2026, 11, d, 20), _vn_utc(2026, 11, d + 1, 8), stype="FULL", policy="OTBK-B"))]
    pols = [{"nbuKey": "n1", "name": n, "policyType": "Standard", "active": True, "clients": [], "schedules": []} for n in ("OTBK-A", "OTBK-B")]
    r = analysis.analyze(jobs, pols, [], [], None, analysis.BackupThresholds(), _vn_utc(2026, 11, 9, 10), days=7, schedules=[rule])
    assert r["schedule"]["rules"][0]["compliancePct"] == 0
    assert {p["name"]: (p["status"], p["statusLabel"]) for p in r["policies"]} == {"OTBK-A": ("warn", "Không đêm nào đạt"), "OTBK-B": ("ok", "Đạt")}


def test_schedule_read_from_netbackup_policy():
    """Generic-schema policy payload: Full = Calendar Friday 20:00 +8h, Incremental = Frequency 1 day
    on the other nights; an Oracle policy whose window opens at 02:00 belongs to the previous night."""
    from app.backup import schedule as bs
    def win(days, start_h, hours=8):
        return [{"dayOfWeek": d, "startSeconds": start_h * 3600, "durationSeconds": hours * 3600 if d in days else 0} for d in range(1, 8)]
    pol = client.parse_policy({"type": "policy", "id": "CORE-EQ-DB", "attributes": {"policy": {
        "policyName": "CORE-EQ-DB", "policyType": "Standard", "policyAttributes": {"active": True},
        "schedules": [
            {"scheduleName": "Full", "backupType": "Full Backup", "scheduleType": "Calendar",
             "includeDates": {"recurringDaysOfWeek": ["1:6", "2:6", "3:6", "4:6", "5:6"]}, "startWindow": win([6], 20),
             "backupCopies": {"copies": [{"retentionPeriod": {"value": 2, "unit": "WEEKS"}}]}},
            {"scheduleName": "Incr", "backupType": "Differential Incremental Backup", "scheduleType": "Frequency",
             "frequencySeconds": 86400, "startWindow": win([1, 2, 3, 4, 5, 7], 20)},
        ]}}})
    assert pol["schedules"][0]["type"] == "FULL" and pol["schedules"][0]["calendarDays"] == [4]
    rule = bs.derive_rule(pol)
    assert rule["fullDays"] == [4] and rule["incrDays"] == [0, 1, 2, 3, 5, 6]
    assert rule["windows"][4] == {"start": "20:00", "end": "04:00"} and rule["retentionDays"] == 14
    ora = bs.derive_rule(client.parse_policy({"id": "ORA", "attributes": {"policy": {"policyName": "ORA", "schedules": [
        {"scheduleName": "Daily", "backupType": "Full Backup", "scheduleType": "Frequency", "frequencySeconds": 86400,
         "startWindow": win([3], 2, 6)}]}}}))   # Tuesday 02:00 → night of Monday
    assert ora["fullDays"] == [0]
    s, e = bs.window(ora, dt.date(2026, 11, 2))
    assert (s.day, s.hour, e.hour) == (3, 2, 8)
    weekly_any = bs.derive_rule(client.parse_policy({"id": "W", "attributes": {"policy": {"policyName": "W", "schedules": [
        {"scheduleName": "F", "backupType": "Full Backup", "scheduleType": "Frequency", "frequencySeconds": 604800,
         "startWindow": win([1, 2, 3, 4, 5, 6, 7], 20)},
        {"scheduleName": "I", "backupType": "Cumulative Incremental Backup", "scheduleType": "Frequency", "frequencySeconds": 86400,
         "startWindow": win([1, 2, 3, 4, 5, 6, 7], 20)}]}}}))
    assert weekly_any["fullEveryDays"] == 7 and weekly_any["fullDays"] == [] and len(weekly_any["incrDays"]) == 7
    # evaluate(auto=True) picks the policy up without any manual schedule
    jobs = [_sjob(1, "db1", 0, _vn_utc(2026, 11, 6, 20), _vn_utc(2026, 11, 7, 2), stype="FULL")]
    res = bs.evaluate([], jobs, [pol], _vn_utc(2026, 11, 7, 10), days=1, auto=True)
    assert res["rules"][0]["source"] == "netbackup" and res["rules"][0]["nights"][0]["status"] == "ok"


def test_fixed_window_mode():
    """Mode 'fixed': every active policy must succeed each night between 20:00 and 04:00 (+ grace)."""
    from app.backup import schedule as bs
    jobs = [_sjob(1, "a", 0, _vn_utc(2026, 11, 2, 21), _vn_utc(2026, 11, 3, 3), policy="P1"),
            _sjob(2, "a", 0, _vn_utc(2026, 11, 3, 21), _vn_utc(2026, 11, 4, 6), policy="P1"),      # 06:00 > 04:00 + 1 h
            _sjob(3, "a", 0, _vn_utc(2026, 11, 5, 1), _vn_utc(2026, 11, 5, 3), policy="P1")]       # 01:00 → night of 11-04
    pols = [{"name": "P1", "active": True, "schedules": [{"name": "F", "type": "FULL", "kind": "Calendar", "calendarDays": [4],
                                                          "windows": [{"day": 4, "startMin": 1200, "durationMin": 480}]}]},
            {"name": "OLD", "active": False, "schedules": []}]
    res = bs.evaluate([], jobs, pols, _vn_utc(2026, 11, 6, 10), days=4, grace_minutes=60, auto=True, mode="fixed")
    assert [r["system"] for r in res["rules"]] == ["P1"] and res["rules"][0]["source"] == "fixed"
    assert [c["status"] for c in res["rules"][0]["nights"]] == ["ok", "late", "ok", "missing"]
    assert round(bs.rule_rpo_hours(res["rules"][0], 60)) == 33
    nb = bs.evaluate([], jobs, pols, _vn_utc(2026, 11, 6, 10), days=4, auto=True, mode="netbackup")
    assert nb["rules"][0]["source"] == "netbackup" and nb["rules"][0]["fullDays"] == [4]


def test_schedule_from_real_policy_payload():
    """Shape returned by the company's NetBackup: Calendar 'full-monthly' with no include dates (never runs
    on its own) + Frequency 'full-daily' with a 02:14 → 05:30 window every day."""
    from app.backup import schedule as bs
    win = lambda start, dur: [{"dayOfWeek": d, "startSeconds": start, "durationSeconds": dur} for d in range(1, 8)]  # noqa: E731
    empty = {"lastDayOfMonth": False, "recurringDaysOfMonth": [], "recurringDaysOfWeek": [], "specificDates": []}
    pol = client.parse_policy({"id": "DB1", "attributes": {"policy": {"policyName": "DB1", "schedules": [
        {"scheduleName": "full-monthly", "backupType": "Full Backup", "scheduleType": "Calendar", "frequencySeconds": 604800,
         "startWindow": win(8040, 11759), "includeDates": empty},
        {"scheduleName": "full-daily", "backupType": "Full Backup", "scheduleType": "Frequency", "frequencySeconds": 86400,
         "startWindow": win(8100, 11699), "includeDates": empty}]}}})
    rule = bs.derive_rule(pol)
    assert rule["fullDays"] == list(range(7)) and rule["incrDays"] == []
    assert rule["startTime"] == "02:15" and rule["endTime"] == "05:29"
    assert rule["scheduleNotes"] == ["full-monthly: lịch Calendar chưa chọn ngày chạy (không tính)"]
    s, e = bs.window(rule, dt.date(2026, 11, 2))            # night of Monday → Tuesday 02:15 – 05:29
    assert (s.day, s.hour, s.minute, e.hour, e.minute) == (3, 2, 15, 5, 29)
    # A real monthly calendar: Full on day 1 of each month at 02:14 → night of the last day of the previous month
    monthly = bs.derive_rule(client.parse_policy({"id": "M", "attributes": {"policy": {"policyName": "M", "schedules": [
        {"scheduleName": "full-monthly", "backupType": "Full Backup", "scheduleType": "Calendar", "startWindow": win(8040, 11759),
         "includeDates": {**empty, "recurringDaysOfMonth": [1]}},
        {"scheduleName": "incr", "backupType": "Differential Incremental Backup", "scheduleType": "Frequency",
         "frequencySeconds": 86400, "startWindow": win(8040, 11759), "includeDates": empty}]}}}))
    assert bs.expected_type(monthly, dt.date(2026, 10, 31)) == "full" and bs.expected_type(monthly, dt.date(2026, 11, 1)) == "incr"



def test_purge_keeps_six_months_and_latest_ok_run():
    """Decision Q5 (16/11): 6 months of jobs, sync runs and storage snapshots; the newest successful
    run survives whatever its age; batches do not change the result."""
    from app.backup import collector
    from app.config import get_settings
    from app.database import SessionLocal
    from app.database import ensure_schema
    from app.models import BackupJob, BackupPolicySnapshot, BackupStorageSnapshot, BackupSyncRun
    ensure_schema()
    assert get_settings().backup_retention_days == 183
    key = "nbu-purge-test"
    now = dt.datetime(2026, 11, 16)
    cfg = type("C", (), {"key": key})()
    db = SessionLocal()
    try:
        def run(days_ago, status="ok"):
            r = BackupSyncRun(nbu_key=key, source="live", status=status, started_at=now - dt.timedelta(days=days_ago))
            db.add(r)
            db.flush()
            db.add(BackupStorageSnapshot(run_id=r.id, nbu_key=key, name="pool", captured_at=r.started_at))
            db.add(BackupPolicySnapshot(run_id=r.id, nbu_key=key, name="P", captured_at=r.started_at))
            return r
        old_id, recent_id = run(400).id, run(10).id
        for i, days in enumerate((200, 184, 182, 1)):
            db.add(BackupJob(nbu_key=key, job_id=900000 + i, start_time=now - dt.timedelta(days=days)))
        db.commit()
        monkey = collector.PURGE_BATCH
        collector.PURGE_BATCH = 1                     # force several batches
        try:
            collector._purge(db, cfg, get_settings(), now)
        finally:
            collector.PURGE_BATCH = monkey
        db.commit()
        jobs = sorted((now - j.start_time).days for j in db.query(BackupJob).filter_by(nbu_key=key))
        assert jobs == [1, 182]
        runs = {r.id for r in db.query(BackupSyncRun).filter_by(nbu_key=key)}
        assert runs == {recent_id}
        assert db.query(BackupStorageSnapshot).filter_by(nbu_key=key, run_id=old_id).count() == 0
        assert db.query(BackupStorageSnapshot).filter_by(nbu_key=key, run_id=recent_id).count() == 1
        # alone and old: the latest ok run is kept with its snapshots
        db.query(BackupSyncRun).filter_by(id=recent_id).update({"started_at": now - dt.timedelta(days=500)})
        db.commit()
        collector._purge(db, cfg, get_settings(), now)
        db.commit()
        assert {r.id for r in db.query(BackupSyncRun).filter_by(nbu_key=key)} == {recent_id}
    finally:
        db.query(BackupJob).filter_by(nbu_key=key).delete()
        db.query(BackupStorageSnapshot).filter_by(nbu_key=key).delete()
        db.query(BackupPolicySnapshot).filter_by(nbu_key=key).delete()
        db.query(BackupSyncRun).filter_by(nbu_key=key).delete()
        db.commit()
        db.close()


def test_money_to_integer_minor_units():
    """DAT-10 step 1: integer twins of the Float money columns."""
    from app.shared.money import to_minor, usd_to_micros
    assert to_minor(1_234_567.5, "VND") == 1_234_568
    assert to_minor("1234.5", "usd") == 123450
    assert to_minor(0.1 + 0.2, "USD") == 30
    assert to_minor(None) is None and to_minor("", "VND") is None
    assert usd_to_micros(0.0123456789) == 12346
    assert usd_to_micros(None) == 0


def _sized(jid, name, kb_gb, hours_ago, stype="FULL", status=0):
    j = _job(jid, name, status, hours_ago)
    j.update(scheduleType=stype, kbytes=kb_gb * 1024 ** 2)
    return j


def test_size_stats_rank_servers_by_last_full_and_by_total():
    jobs = [
        # db01: full 500 GB 3 days ago, newer full 520 GB yesterday, 2 incrementals of 30 GB → size 520, total 1080
        _sized(1, "db01", 500, 72), _sized(2, "db01", 520, 20), _sized(3, "db01", 30, 44, "DIFFERENTIAL_INCREMENTAL"),
        _sized(4, "db01", 30, 10, "DIFFERENTIAL_INCREMENTAL"),
        # fs01: no full in the period → size = largest job (300 GB incremental), flagged "job"; total 450
        _sized(5, "fs01", 300, 30, "DIFFERENTIAL_INCREMENTAL"), _sized(6, "fs01", 150, 6, "DIFFERENTIAL_INCREMENTAL"),
        # app01: one full of 100 GB plus a FAILED 900 GB full that must not count
        _sized(7, "app01", 100, 12), _sized(8, "app01", 900, 8, status=58),
    ]
    vms = [{"vm": "db01", "vcenterKey": "vc1", "diskUsedGB": 610.25, "diskProvGB": 1024.0}]
    st = analysis.size_stats(analysis._leaf_jobs(jobs), vms)
    assert (st["clients"], st["totalGB"]) == (3, 1630.0)
    assert [(r["client"], r["sizeGB"], r["sizeBasis"]) for r in st["bySize"]] == [("db01", 520.0, "full"), ("fs01", 300.0, "job"), ("app01", 100.0, "full")]
    assert [(r["client"], r["totalGB"], r["jobs"]) for r in st["byTotal"]] == [("db01", 1080.0, 4), ("fs01", 450.0, 2), ("app01", 100.0, 1)]
    db = st["bySize"][0]
    assert (db["vm"], db["vmDiskUsedGB"], db["vmDiskProvGB"]) == ("db01", 610.2, 1024.0)
    assert (db["largestJob"]["gb"], db["largestJob"]["schedule"], db["largestJob"]["jobId"]) == (520.0, "Full", 2)
    assert st["bySize"][1]["vm"] is None
    assert st["top10SharePct"] == 100.0


def test_size_stats_in_summary_and_capped():
    jobs = [_sized(i, f"srv{i:02d}", i, 5) for i in range(1, 61)]   # 60 clients of 1 … 60 GB
    rep = analysis.analyze(jobs, [], [], [], None, analysis.BackupThresholds(), NOW, days=7)
    st = rep["sizeStats"]
    assert st["clients"] == 60 and len(st["bySize"]) == analysis.SIZE_TOP_MAX == 50
    assert st["bySize"][0]["client"] == "srv60" and st["bySize"][-1]["client"] == "srv11"
    # top 10 = 51 … 60 GB = 555 of 1 830 GB
    assert st["totalGB"] == 1830.0 and st["top10SharePct"] == 30.3


def test_size_stats_rows_get_ip_from_matching_vm():
    from app.backup import service
    rep = {"sizeStats": {"bySize": [{"client": "db01", "clientKey": "db01"}, {"client": "x", "clientKey": "x"}], "byTotal": []}}
    service._client_ips(rep, [{"vm": "db01", "ipAddress": "10.0.0.5"}])
    assert [r["ip"] for r in rep["sizeStats"]["bySize"]] == ["10.0.0.5", None]


def test_size_tables_in_pdf_html_and_excel_sheet():
    import io
    from openpyxl import load_workbook
    from app import excel_backup, report_backup
    from app.backup.brief import backup_brief
    jobs = [_sized(1, "db01", 520, 20), _sized(2, "db01", 30, 10, "DIFFERENTIAL_INCREMENTAL"),
            _sized(3, "fs01", 1536, 30, "DIFFERENTIAL_INCREMENTAL"), _sized(4, "app01", 100, 12)]
    rep = analysis.analyze(jobs, [], [], [], None, analysis.BackupThresholds(), NOW, days=7)
    html = report_backup.render_backup_technical_html(backup_brief(rep, None), rep, None, "Tất cả", appendix=False)
    assert "Máy chủ dung lượng lớn nhất &amp; backup nhiều nhất" in html
    sec = html[html.index("Máy chủ dung lượng lớn nhất &amp; backup nhiều nhất"):html.index("Policy backup")]
    assert sec.index("fs01") < sec.index("db01") < sec.index("app01")          # 1,5 TB > 520 GB > 100 GB
    # one unit per column (no GB next to TB): 1 536 GB = 1.536,0 under "Dung lượng (GB)"; fs01 has no Full: flagged
    assert "Dung lượng (GB)" in sec and "<b>1.536,0</b>" in sec and "<b>520,0</b>" in sec and "Job lớn nhất" in sec
    assert "Đọc báo cáo này" in html and "Tiêu chí đánh giá" not in html       # B-04: the criteria moved into "Đọc báo cáo này"
    wb = load_workbook(io.BytesIO(excel_backup.build_backup_xlsx(rep, [], [], "Tất cả")))
    ws = wb["Dung lượng"]
    vals = [[c.value for c in r] for r in ws.iter_rows()]
    head = next(i for i, r in enumerate(vals) if r[:5] == ["#", "Client", "IP", "VM (vCenter)", "Dung lượng (GB)"])
    # each ranking carries the other one's figure (size table: data backed up in the period; backup table: server size)
    assert [(r[1], r[4], r[5], r[6]) for r in vals[head + 1:head + 4]] == [("fs01", 1536.0, 1536.0, "Job lớn nhất"), ("db01", 520.0, 550.0, "Full"),
                                                                          ("app01", 100.0, 100.0, "Full")]
    head2 = next(i for i, r in enumerate(vals) if r[:5] == ["#", "Client", "IP", "VM (vCenter)", "Đã backup (GB)"])
    assert [(r[1], r[4], r[5], r[6]) for r in vals[head2 + 1:head2 + 4]] == [("fs01", 1536.0, 1536.0, 1), ("db01", 550.0, 520.0, 2), ("app01", 100.0, 100.0, 1)]
    assert ws._charts, "top-10 chart"


def test_verdict_counts_the_worst_findings_and_names_their_areas():
    """Conclusion first, shared by the page and the PDF: worst severity only, areas in order, none when nothing to do."""
    from app.backup.analysis import verdict
    f = [{"severity": "critical", "area": "Client", "title": "a: chưa backup được"}, {"severity": "critical", "area": "Storage", "title": "Disk pool p1 đã đầy"},
         {"severity": "critical", "area": "Độ phủ VM", "title": "2 VM"}, {"severity": "warning", "area": "Job", "title": "Một phần"}]
    assert verdict(f, "crit") == "Disk pool p1 đã đầy; còn 2 nhóm vấn đề khác cần xử lý ngay."
    assert verdict(f[3:], "warn") == "Một phần."
    # 16 clients with one advice = one group; failures of the storage group are the pool already named, not counted again
    from app.backup import status_codes as sc
    many = [{"severity": "critical", "area": "Storage", "title": "Pool đầy", "action": "dọn"},
            *[{"severity": "critical", "area": "Client", "title": f"a{i}", "action": sc.GROUP_ACTION["storage"]} for i in range(16)],
            *[{"severity": "critical", "area": "Client", "title": f"b{i}", "action": "kiểm DNS"} for i in range(3)]]
    assert verdict(many, "crit") == "Pool đầy; còn 1 nhóm vấn đề khác cần xử lý ngay."
    assert verdict(f, "ok") is None and verdict([], "crit") is None


def test_first_saturday_calendar_is_monthly_not_weekly():
    """NetBackup Calendar 'recurringDaysOfWeek 1:7' = first Saturday of the month: one expected Full a month (07/11/2026),
    not every Saturday, and an RPO of about a month."""
    import datetime as dt
    from app.backup import client as nbu, schedule as sc
    monthly = nbu.parse_schedule({"scheduleName": "full-monthly", "backupType": "Full Backup", "scheduleType": "Calendar",
                                  "includeDates": {"recurringDaysOfWeek": ["1:7"]},
                                  "startWindow": [{"dayOfWeek": 7, "startSeconds": 22 * 3600, "durationSeconds": 6 * 3600}]}, "1 years")
    rule = sc.derive_rule({"name": "P-MONTHLY", "active": True, "schedules": [monthly]})
    nov = [dt.date(2026, 11, 1) + dt.timedelta(days=i) for i in range(30)]
    assert [d for d in nov if sc.expected_type(rule, d)] == [dt.date(2026, 11, 7)]
    assert rule["fullDays"] == [] and sc.rule_rpo_hours(rule, 60) == 31 * 24 + 6 + 1


def test_demo_clients_match_vms_before_first_vcenter_sync(monkeypatch):
    """The first poll syncs NetBackup beside vCenter: with no stored inventory yet the demo still names its VMware
    clients after the demo VMs (it used made-up app-vm-NNN names, so VM backup coverage read 0 %)."""
    from types import SimpleNamespace
    from app.backup import collector
    from app.config import VCenterConfig
    from app.vcenter import demo_generator as vc_demo
    monkeypatch.setattr(collector.data_access, "get_latest_combined", lambda db, include_import=True: ([], [], {}))
    cfg = VCenterConfig("demo-vc", "Demo", "demo-vc", 443, "", "", False, demo=True)
    names = collector._known_vm_names(None, SimpleNamespace(vcenters=lambda: [cfg]))
    assert names == [v["vm"] for v in vc_demo.collect_inventory(cfg)[1]] and len(names) > 50
    assert collector._known_vm_names(None, None) == []          # DR catalog path: no settings, no fallback


def test_report_pdf_reads_inventory_thresholds_and_scope_once_per_view():
    """B-C17: the router reuses what `build_summary_inputs` read (inventory, thresholds, scope rules) for the DR report and the brief.
    The inventory is read twice (backup inputs + system members) instead of four times; queries of one request on the demo data: executive
    29 -> 25, technical 28 -> 24 (before / after)."""
    from unittest import mock
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from app import data_access
    from app.backup import service as backup_service
    from app.database import engine, ensure_schema
    from app.main import app
    ensure_schema()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        assert c.post("/api/backup/servers/nbu-test/sync").json()["ok"]
        def run(view, days):
            n = []
            listener = lambda *_a: n.append(1)                                                 # noqa: E731
            with mock.patch.object(data_access, "get_latest_combined", wraps=data_access.get_latest_combined) as inv, \
                    mock.patch.object(backup_service, "thresholds", wraps=backup_service.thresholds) as th, \
                    mock.patch.object(backup_service, "scope_rules", wraps=backup_service.scope_rules) as sc:
                event.listen(engine, "before_cursor_execute", listener)
                try:
                    r = c.get(f"/api/backup/report/pdf?days={days}&view={view}")
                finally:
                    event.remove(engine, "before_cursor_execute", listener)
            assert r.status_code == 200 and r.content[:4] == b"%PDF"
            assert (inv.call_count, th.call_count, sc.call_count) == (2, 1, 1), (view, inv.call_count, th.call_count, sc.call_count)
            return len(n)

        # No fixed ceiling (each new report section had to bump it): the invariant is "reads once" above, and the query count
        # must not grow with the data — 30 days hold several times the jobs / clients of 7 days (an N+1 adds one query per client,
        # ~190 here). The margin of 10 covers time-based caches (settings / data_sources, vm_ip, jobs: 60 s) that expire between the
        # calls on a slow CI runner — each one re-reads once — and sections that only appear with certain data (CI saw +5).
        for view in ("executive", "technical"):
            run(view, 7)                                  # warm the per-request caches (run cache, vm_ip) so both counts start equal
            assert run(view, 30) - run(view, 7) <= 10, view


def test_default_grace_is_120_minutes_after_window_end():
    """Late = finished after window end + 120 min by default (owner decision 08/12/2026)."""
    from app.backup import schedule as bs
    from app.backup.analysis import BackupThresholds
    assert BackupThresholds().schedule_grace_minutes == 120
    jobs = [_sjob(1, "a", 0, _vn_utc(2026, 11, 2, 21), _vn_utc(2026, 11, 3, 5, 30), policy="P1"),    # 04:00 + 90 min → ok
            _sjob(2, "a", 0, _vn_utc(2026, 11, 3, 21), _vn_utc(2026, 11, 4, 6, 30), policy="P1")]    # 04:00 + 150 min → late
    pols = [{"name": "P1", "active": True, "schedules": [{"name": "F", "type": "FULL", "kind": "Calendar", "calendarDays": [4],
                                                          "windows": [{"day": 4, "startMin": 1200, "durationMin": 480}]}]}]
    res = bs.evaluate([], jobs, pols, _vn_utc(2026, 11, 4, 11), days=2, auto=True, mode="fixed")
    nights = res["rules"][0]["nights"]
    assert [c["status"] for c in nights] == ["ok", "late"] and nights[1]["lateMinutes"] == 150
    assert round(bs.rule_rpo_hours(res["rules"][0], 120)) == 34


def test_night_label_shows_both_dates():
    from app.backup.schedule import night_label
    assert night_label("2026-12-04") == "T6 04→05/12"
    assert night_label("2026-11-30") == "T2 30/11→01/12"
    assert night_label("2026-12-31", "<br/>") == "T5<br/>31/12→01/01"


def test_full_window_shown_when_netbackup_gives_full_nights_another_window():
    from app.backup.schedule import derive_rule, window_label
    # incr-daily opens 00:00 Mon-Fri and Sun (nights T7..T5 minus T6); full-weekly opens Friday 22:00 for 4 h
    incr = [{"day": d, "startMin": 0, "durationMin": 239} for d in (0, 1, 2, 3, 4, 6)]
    pol = {"name": "1CDK-BO-DB", "active": True, "schedules": [
        {"name": "incr-daily", "type": "INCR", "frequencySec": 86400, "windows": incr},
        {"name": "full-weekly", "type": "FULL", "frequencySec": 7 * 86400, "windows": [{"day": 4, "startMin": 22 * 60, "durationMin": 240}]}]}
    r = derive_rule(pol, 12)
    assert r["fullDays"] == [4]
    assert window_label(r) == "Full 22:00 → 02:00 · Incr 00:00 → 03:59"
    assert window_label({**r, "windows": {}}) == "00:00 → 03:59"


def _nbu_jobs_server(total, cap, meta):
    """Fake /admin/jobs sorted -jobId (ids total..1) that IGNORES page[offset] (cursor releases) and honours 'jobId lt N'."""
    import re as _re
    calls = []

    def get(self, path, params=None, headers=None):
        f = (params or {}).get("filter", "")
        calls.append(f)
        m = _re.search(r"jobId lt (\d+)", f)
        top = int(m.group(1)) - 1 if m else total
        data = [{"id": str(i), "attributes": {"jobId": i, "jobType": "BACKUP"}} for i in range(top, max(0, top - cap), -1)]
        return {"data": data, "meta": {"pagination": meta(data)}}
    return get, calls


def test_job_pages_follow_the_server_page_size(monkeypatch):
    """NetBackup caps page[limit] (50 < 100): pages of 50 are full pages, the read goes on until a short one."""
    from app.backup import client as nbu_client
    from app.sources import NetBackupConfig
    get, calls = _nbu_jobs_server(130, 50, lambda d: {"limit": 50})
    monkeypatch.setattr(nbu_client.NetBackupClient, "get", get)
    c = nbu_client.NetBackupClient(NetBackupConfig("n", "n", "nbu.invalid", 1556, "key", "", "", "unixpwd", "", False, "8.0"))
    ids = [j["jobId"] for j in c.fetch_jobs(dt.datetime(2026, 12, 1))]
    assert ids == list(range(130, 0, -1)) and len(calls) == 3
    assert calls[1].endswith("and jobId lt 81") and calls[2].endswith("and jobId lt 31")


def test_manual_sync_rereads_a_week():
    """Hourly polls re-read 48 h; the manual 'Đồng bộ ngay' (deep) re-reads 7 days so a job an earlier poll missed comes back."""
    from app.backup import collector
    from app.config import get_settings
    from app.database import SessionLocal, ensure_schema
    from app.models import BackupJob, BackupSyncRun
    ensure_schema()
    key, now = "nbu-deep-test", dt.datetime(2026, 12, 8, 3, 0)
    cfg = type("C", (), {"key": key})()
    db = SessionLocal()
    try:
        db.add(BackupSyncRun(nbu_key=key, source="live", status="ok", started_at=now - dt.timedelta(hours=1),
                             finished_at=now - dt.timedelta(hours=1), jobs_fetched=10))
        db.add(BackupJob(nbu_key=key, job_id=1, start_time=now - dt.timedelta(days=1), status=0))
        db.commit()
        assert collector._since(db, cfg, get_settings(), now) == now - dt.timedelta(hours=49)
        assert collector._since(db, cfg, get_settings(), now, deep=True) == now - dt.timedelta(days=7)
    finally:
        db.query(BackupJob).filter_by(nbu_key=key).delete()
        db.query(BackupSyncRun).filter_by(nbu_key=key).delete()
        db.commit()
        db.close()


def test_probe_job_reads_one_job_and_says_whether_ico_has_it(monkeypatch):
    """GET /admin/jobs/{id} + the sync filter narrowed to that id — both GET only."""
    from app.backup import client as nbu_client
    from app.sources import NetBackupConfig
    calls = []

    def get(self, path, params=None, headers=None):
        calls.append((path, (params or {}).get("filter")))
        if path == "/admin/jobs/445551":
            return {"data": {"id": "445551", "attributes": {"jobId": 445551, "jobType": "BACKUP", "policyName": "1CDK-BO-DB.hsc.com.vn",
                                                           "startTime": "2026-12-04T15:00:05.000Z", "state": "DONE", "status": 0}}}
        if "jobId eq" in (params or {}).get("filter", ""):
            return {"data": []}                              # the list with the sync's time filter does not return it
        return {"data": [{"id": 1}], "meta": {"pagination": {"limit": 100, "offset": 0}}}
    monkeypatch.setattr(nbu_client.NetBackupClient, "get", get)
    c = nbu_client.NetBackupClient(NetBackupConfig("n", "n", "nbu.invalid", 1556, "key", "", "", "unixpwd", "", False, "8.0"))
    r = c.probe_job(445551, dt.datetime(2026, 12, 1, 3, 0))
    assert r["direct"]["policyName"] == "1CDK-BO-DB.hsc.com.vn" and r["inSyncFilter"] is False and r["directError"] is None
    assert calls[1] == ("/admin/jobs", "startTime ge 2026-12-01T03:00:00.000Z and jobId eq 445551")
    assert r["firstPage"] == {"items": 1, "pagination": {"limit": 100, "offset": 0}}


def test_job_pages_continue_whatever_next_and_count_say(monkeypatch):
    """HSC NetBackup: next = a cursor ("448345"), page[offset] ignored. Paging by 'jobId lt' reads all 250 jobs;
    before, the first 100 came back 300 times and only they were stored."""
    from app.backup import client as nbu_client
    from app.sources import NetBackupConfig
    get, calls = _nbu_jobs_server(250, 100, lambda d: {"next": str(d[-1]["attributes"]["jobId"]) if d else None, "limit": 100})
    monkeypatch.setattr(nbu_client.NetBackupClient, "get", get)
    c = nbu_client.NetBackupClient(NetBackupConfig("n", "n", "nbu.invalid", 1556, "key", "", "", "unixpwd", "", False, "8.0"))
    jobs = c.fetch_jobs(dt.datetime(2026, 12, 1))
    assert len({j["jobId"] for j in jobs}) == len(jobs) == 250 and c.pages_read["/admin/jobs"] == 3 and not c.truncated


def test_repeated_page_stops_with_a_warning(monkeypatch):
    """A server answering the same page whatever we ask: stop after one useless call, never 300."""
    from app.backup import client as nbu_client
    from app.sources import NetBackupConfig
    page = {"data": [{"id": str(i), "attributes": {"jobId": i}} for i in range(100)], "meta": {"pagination": {"limit": 100}}}
    monkeypatch.setattr(nbu_client.NetBackupClient, "get", lambda self, path, params=None, headers=None: page)
    c = nbu_client.NetBackupClient(NetBackupConfig("n", "n", "nbu.invalid", 1556, "key", "", "", "unixpwd", "", False, "8.0"))
    assert len(list(c.paginate("/catalog/images", {}))) == 100
    assert c.pages_read["/catalog/images"] == 2 and c.truncated == ["/catalog/images"]

def test_policy_partial_count_and_scope_tree_counted_vms():
    jobs = [_job(1, "a", 0, 5), _job(2, "b", 1, 5), _job(3, "c", 1, 6)]
    policies = [{"nbuKey": "n1", "name": "P1", "policyType": "Standard", "active": True, "clients": [], "schedules": []}]
    row = analysis.analyze(jobs, policies, [], [], [], analysis.BackupThresholds(), NOW, days=7)["policies"][0]
    assert (row["jobs"], row["partial"], row["successRate"]) == (3, 2, 100.0)      # partial counts as success here


def test_scope_tree_counts_the_vms_coverage_counts(monkeypatch):
    from app import data_access
    from app.database import SessionLocal, ensure_schema
    from app.routers.backup import _scope_tree
    vm = lambda name, on: {"vm": name, "isPoweredOn": on, "vcenterKey": "vc1", "cluster": "C1", "host": "h1"}  # noqa: E731
    monkeypatch.setattr(data_access, "get_latest_combined",
                        lambda db, **kw: ([], [vm("app01", True), vm("app02", True), vm("off01", False), vm("vCLS-1", True)], {}))
    ensure_schema()
    db = SessionLocal()
    host = _scope_tree(db)[0]["clusters"][0]["hosts"][0]
    db.close()
    assert (host["vms"], host["vmsOn"], host["vmsCounted"]) == (4, 3, 2)      # powered off and vCLS are not counted


def test_coverage_rows_carry_the_vm_system_and_diagnose_says_the_first_day():
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from app.backup.service import coverage_owners
    from app.database import SessionLocal, ensure_schema
    from app.main import app
    from app.owners.models import System
    ensure_schema()
    db = SessionLocal()
    row = System(code="SYS-COV-T", name="Coverage test", name_norm="coverage test", owner_email="a@b.vn", status="active")
    db.add(row)
    db.flush()
    rep = {"coverage": {"unprotectedVms": [{"vcenterKey": "vc1", "vm": "app01"}], "failingVms": [{"vcenterKey": "vc1", "vm": "other"}]}}
    coverage_owners(db, rep, SimpleNamespace(members={row.id: [{"vcenterKey": "vc1", "vm": "app01"}]}))
    assert rep["coverage"]["unprotectedVms"][0]["system"] == {"id": row.id, "code": "SYS-COV-T", "name": "Coverage test", "ownerEmail": "a@b.vn"}
    assert rep["coverage"]["failingVms"][0]["system"] is None
    db.rollback()
    db.close()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Admin12345!"}).status_code == 200
        assert c.post("/api/backup/servers/nbu-test/sync").json()["ok"]
        assert c.get("/api/backup/diagnose").json()["firstDay"]


def test_excluded_vms_name_the_word_and_who_added_it():
    from types import SimpleNamespace
    from app.backup.service import _excluded_vms
    from app.database import SessionLocal, ensure_schema
    from app.models import AuditLog
    ensure_schema()
    db = SessionLocal()
    for user, was, new in (("lan", "", "tmp"), ("minh", "tmp", "tmp,lab")):      # "tmp" stays lan's after minh's edit
        db.add(AuditLog(username=user, action="backup.thresholds", detail=json.dumps({"coverage_exclude": [was, new]})))
        db.flush()
    vms = [{"vm": n, "ipAddress": "10.0.0.1", "vcenterKey": "vc1", "isPoweredOn": True} for n in ("lab-01", "tmp-02", "app01")]
    rows = _excluded_vms(db, SimpleNamespace(th=SimpleNamespace(coverage_exclude="tmp,lab"), vms=vms, scope=None))
    assert [(r["vm"], r["word"], r["by"], r["ip"]) for r in rows] == [("lab-01", "lab", "minh", "10.0.0.1"), ("tmp-02", "tmp", "lan", "10.0.0.1")]
    db.rollback()
    db.close()
