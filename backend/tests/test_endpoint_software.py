"""Sophos XDR Data Lake read of licensed software: allow() whitelist, classify / parse, per-tenant replace, daily cadence
by attempt, XDR failures isolated from the endpoint sync."""
import datetime as dt
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.endpoint import EndpointConfig, EndpointError, collector, demo_generator, sophos
from app.endpoint.models import EpEndpoint, EpSoftware, EpSourceState

REGION = "https://api-eu02.central.sophos.com"
RUNS = REGION + "/xdr-query/v1/queries/runs"
NOW = dt.datetime(2026, 11, 28, 8, 0)


def cfg(demo=False):
    return EndpointConfig(key="sophos1", name="Sophos", username="cid", password="x" * 20, demo=demo)


def test_allow_only_token_and_exact_xdr_run_path():
    assert sophos.allow("POST", sophos.TOKEN_URL) and sophos.allow("POST", RUNS)
    for method, url in [("POST", REGION + "/live-discover/v1/queries/runs"), ("POST", RUNS + "/x/cancel"),
                        ("POST", "https://api-eu02.central.sophos.com.evil.com/xdr-query/v1/queries/runs"),
                        ("POST", "http://api-eu02.central.sophos.com/xdr-query/v1/queries/runs"),
                        ("POST", sophos.GLOBAL_URL + "/xdr-query/v1/queries/runs"), ("POST", RUNS + "?a=1"),
                        ("PUT", RUNS), ("DELETE", RUNS)]:
        assert not sophos.allow(method, url), (method, url)


@pytest.mark.parametrize("name,product", [
    ("Microsoft SQL Server 2019 (64-bit)", "sql_server"), ("Microsoft SQL Server 2012 R2", "sql_server"),
    ("microsoft sql server 2016 r2 (32-bit)", "sql_server"), ("Microsoft SQL Server 2022", "sql_server"),
    ("SQL Server Management Studio", None), ("Microsoft SQL Server Management Studio - 18.9", None),
    ("Microsoft ODBC Driver 17 for SQL Server", None), ("Microsoft SQL Server 2019 LocalDB", None),
    ("Microsoft SQL Server 2019 Express (64-bit)", None), ("Microsoft SQL Server 2019 Setup (English)", None),
    ("Microsoft OLE DB Driver for SQL Server", None), ("Microsoft SQL Server 2019 Native Client", None),
    ("Microsoft Office Professional Plus 2019 - en-us", "office"), ("Microsoft 365 - en-us", "office"),
    ("Microsoft Office Standard 2016", "office"), ("Microsoft Office LTSC Professional Plus 2021", "office"),
    ("Microsoft Visio - en-us", "visio"), ("LibreOffice 7.6", None), ("Microsoft Project Server 2019", None),
    ("Microsoft Office Access database engine 2016 (English)", None), ("Microsoft Office 2010 Primary Interop Assemblies", None),
    ("Microsoft Office File Validation Add-In", None), ("Microsoft Office Compatibility Pack for the 2007 Office system", None),
    ("Microsoft Office Proof (English) 2016", None), ("Microsoft Office Shared MUI (English) 2016", None),
    ("Microsoft Office OSM MUI (English) 2016", None), ("Microsoft Office Live Meeting 2007", None),
    ("Microsoft Office Web Apps Server 2013", None), ("Microsoft Visio Viewer 2016", None), ("Microsoft Project MUI (English) 2016", None), ("Microsoft 365 Apps for enterprise - en-us", "office"),
    ("Microsoft Office Language Pack 2016 - vi-vn", None), ("Microsoft Office Click-to-Run Extensibility Component", None),
    ("Microsoft Office Proofing Tools 2016", None), ("Microsoft Visio Professional 2019", "visio"),
    ("Microsoft Project Standard 2016", "project"), ("Project Viewer", None), ("Google Chrome", None)])
def test_classify_program(name, product):
    assert sophos.classify_program(name) == product


def test_parser_accepts_each_column_spelling():
    for row in ({"meta_endpoint_id": "e1", "meta_hostname": "SQL01"}, {"endpoint_id": "e1", "hostname": "SQL01"},
                {"ep_id": "e1", "meta_hostname": "SQL01"}):
        p = sophos.parse_program({**row, "name": "Microsoft SQL Server 2019 (64-bit)", "version": "15.0", "publisher": "Microsoft"})
        assert p == {"endpointId": "e1", "hostname": "SQL01", "name": "Microsoft SQL Server 2019 (64-bit)", "version": "15.0",
                     "publisher": "Microsoft", "product": "sql_server"}
        assert sophos.parse_reported(row)["product"] == "_reported"
    assert sophos.parse_program({"name": "Microsoft SQL Server 2019 (64-bit)"}) is None          # no endpoint id
    assert sophos.parse_program({"meta_endpoint_id": "e1", "name": "Notepad++"}) is None


def test_xdr_flow_polls_then_reads_pages(monkeypatch):
    c = sophos.Client(cfg())
    posted, state = [], iter([{"status": "pending"}, {"status": "finished", "result": "succeeded"}])
    sleeps = []
    c.sleep = sleeps.append

    def post(method, url, params=None, headers=None, body=None):
        posted.append((method, url, headers, body))
        return {"id": "run1", "status": "pending"}, {}

    def get(url, params=None, headers=None):
        if url.endswith("/results"):
            return {"items": [{"meta_endpoint_id": "e1", "name": "Microsoft Visio Standard 2019"}]}
        return next(state)
    monkeypatch.setattr(c.http, "request", post)
    monkeypatch.setattr(c, "get", get)
    rows = c._xdr("t1", REGION, "SELECT 1", deadline=1e18)
    assert rows[0]["name"] == "Microsoft Visio Standard 2019" and sleeps == [sophos.XDR_POLL_SECONDS] * 2
    assert posted[0][1] == RUNS and posted[0][2] == {"X-Tenant-ID": "t1"} and posted[0][3]["adHocQuery"] == {"template": "SELECT 1"}


def test_xdr_poll_past_deadline_and_failed_result(monkeypatch):
    c = sophos.Client(cfg())
    monkeypatch.setattr(c.http, "request", lambda *a, **k: ({"id": "r"}, {}))
    monkeypatch.setattr(c, "get", lambda *a, **k: {"status": "pending"})
    c.sleep = lambda s: None
    with pytest.raises(EndpointError, match="quá thời gian"):
        c._xdr("t", REGION, "q", deadline=time.monotonic() + 0.05)
    monkeypatch.setattr(c, "get", lambda *a, **k: {"status": "finished", "result": "failed"})
    with pytest.raises(EndpointError, match="không thành công"):
        c._xdr("t", REGION, "q", deadline=1e18)


def _http_error(code, body=b""):
    import io
    import urllib.error
    return urllib.error.HTTPError("https://x", code, "m", {}, io.BytesIO(body))


def _raise_from(msg, cause):
    """What JsonClient._error hands over: the error with the HTTP body already read into `detail`."""
    try:
        raise EndpointError(msg) from cause
    except EndpointError as e:
        e.detail = cause.read(4096).decode("utf-8", "replace") if hasattr(cause, "read") else None
        return e


def test_xdr_post_errors_and_sophos_message(monkeypatch):
    c = sophos.Client(cfg())

    def post_err(code, body=b""):
        def f(*a, **k):
            raise _raise_from("x (%d)" % code, _http_error(code, body))
        return f
    monkeypatch.setattr(c.http, "request", post_err(403))
    with pytest.raises(EndpointError) as e:
        c._xdr("t", REGION, "q", deadline=1e18)
    assert str(e.value) == sophos.XDR_FORBIDDEN_NOTE
    monkeypatch.setattr(c.http, "request", post_err(400, b'{"error": "badTemplate", "message": "' + b"x" * 500 + b'"}'))
    with pytest.raises(EndpointError) as e:
        c._xdr("t", REGION, "q", deadline=1e18)
    assert "badTemplate" in str(e.value) and len(str(e.value)) < 400
    monkeypatch.setattr(c.http, "request", lambda *a, **k: ({"id": "r"}, {}))
    monkeypatch.setattr(c, "get", lambda *a, **k: {"status": "finished", "result": "failed", "message": "syntax error near x"})
    with pytest.raises(EndpointError, match="failed.*syntax error near x"):
        c._xdr("t", REGION, "q", deadline=1e18)


def test_xdr_404_on_status_is_not_no_xdr(monkeypatch):
    c = sophos.Client(cfg())
    monkeypatch.setattr(c.http, "request", lambda *a, **k: ({"id": "r"}, {}))

    def gone(*a, **k):
        raise _raise_from("Không có API (404)", _http_error(404))
    monkeypatch.setattr(c, "get", gone)
    with pytest.raises(EndpointError) as e:
        c._xdr("t", REGION, "q", deadline=1e18)
    assert str(e.value) == sophos.XDR_GONE_NOTE


def test_xdr_deadline_before_post_and_pages_and_page_cap(monkeypatch):
    c = sophos.Client(cfg())
    called = []
    monkeypatch.setattr(c.http, "request", lambda *a, **k: called.append(1) or ({"id": "r"}, {}))
    with pytest.raises(EndpointError, match="Hết thời gian"):
        c._xdr("t", REGION, "q", deadline=0)
    assert not called
    with pytest.raises(EndpointError, match="Hết thời gian"):
        c._pages("u", "t", {}, strict=True, deadline=0)
    monkeypatch.setattr(c, "get", lambda *a, **k: {"items": [{}], "pages": {"nextKey": "k"}})
    monkeypatch.setattr(sophos, "MAX_PAGES", 3)
    with pytest.raises(EndpointError, match="quá nhiều trang"):
        c._pages("u", "t", {}, strict=True)
    assert len(c._pages("u", "t", {})) == 3                                  # endpoint list keeps the old behaviour


def test_sql_is_prefix_only_and_region_fullmatch():
    assert "'%" not in sophos.XDR_SQL_PROGRAMS and "LIKE 'Microsoft Office%'" in sophos.XDR_SQL_PROGRAMS
    assert sophos.region_ok(REGION) and not sophos.region_ok(REGION + "\n")


def test_collect_software_reads_stalest_tenant_first(monkeypatch):
    order = []

    class FakeClient:
        def __init__(self, c):
            pass

        def login(self):
            pass

        def tenants(self):
            return [("new", REGION), ("never", REGION), ("old", REGION)]

        def software(self, tid, region, deadline):
            order.append(tid)
            return []
    monkeypatch.setattr(sophos, "Client", FakeClient)
    sophos.collect_software(cfg(), ages={"new": NOW, "old": NOW - dt.timedelta(days=3)})
    assert order == ["never", "old", "new"]


def test_force_skips_the_daily_wait(db, monkeypatch):
    c = cfg()
    collector.store(db, c, {"tenants": 1, "endpoints": []}, NOW)
    db.commit()
    calls = []
    monkeypatch.setattr(collector, "read_software", lambda cf, ages=None: calls.append(1) or {"tenants": {}, "errors": []})
    collector._sync_software(db, c, NOW)
    assert collector._sync_software(db, c, NOW + dt.timedelta(hours=1)) is None
    collector._sync_software(db, c, NOW + dt.timedelta(hours=1), force=True)
    assert len(calls) == 2 and db.query(EpSourceState).one().software_at == NOW + dt.timedelta(hours=1)


def test_collect_software_isolates_a_failing_tenant(monkeypatch):
    class FakeClient:
        def __init__(self, c):
            pass

        def login(self):
            pass

        def tenants(self):
            return [("good", REGION), ("noxdr", REGION), ("boom", REGION)]

        def software(self, tid, region, deadline):
            if tid == "noxdr":
                raise EndpointError(sophos.XDR_FORBIDDEN_NOTE)
            if tid == "boom":
                raise KeyError("x")
            return [{"endpointId": "e1", "product": "_reported"}]
    monkeypatch.setattr(sophos, "Client", FakeClient)
    out = sophos.collect_software(cfg())
    assert list(out["tenants"]) == ["good"]
    assert out["errors"] == [sophos.XDR_FORBIDDEN_NOTE, "Lỗi đọc Sophos XDR: KeyError"]


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'sw.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def row(eid, product="sql_server", name="Microsoft SQL Server 2019 (64-bit)"):
    return {"endpointId": eid, "hostname": eid.upper(), "name": None if product == "_reported" else name, "version": "15",
            "publisher": "Microsoft", "product": product}


def test_sync_replaces_per_tenant_and_keeps_old_rows_of_a_failed_tenant(db, monkeypatch):
    c = cfg()
    collector.store(db, c, {"tenants": 1, "endpoints": []}, NOW)
    db.add_all([EpSoftware(source_key="sophos1", tenant_id="t1", endpoint_id="old1", product="office", captured_at=NOW),
                EpSoftware(source_key="sophos1", tenant_id="t2", endpoint_id="old2", product="office", captured_at=NOW)])
    db.commit()
    monkeypatch.setattr(collector, "read_software", lambda cf, ages=None: {"tenants": {"t1": [row("e1"), row("e1", "_reported")]},
                                                                "errors": [sophos.XDR_FORBIDDEN_NOTE]})
    assert collector._sync_software(db, c, NOW) == sophos.XDR_FORBIDDEN_NOTE
    assert sorted((r.tenant_id, r.endpoint_id, r.product) for r in db.query(EpSoftware)) == [
        ("t1", "e1", "_reported"), ("t1", "e1", "sql_server"), ("t2", "old2", "office")]
    st = db.query(EpSourceState).one()
    assert st.software_at == NOW and st.software_note == sophos.XDR_FORBIDDEN_NOTE
    monkeypatch.setattr(collector, "read_software", lambda cf, ages=None: {"tenants": {"t1": [row("e9")]}, "errors": []})
    assert collector._sync_software(db, c, NOW + dt.timedelta(days=1)) == 1
    assert db.query(EpSourceState).one().software_note is None
    assert [r.endpoint_id for r in db.query(EpSoftware).filter_by(tenant_id="t1")] == ["e9"]


def test_cadence_follows_the_attempt_even_after_a_failure(db, monkeypatch):
    c = cfg()
    collector.store(db, c, {"tenants": 1, "endpoints": []}, NOW)
    db.commit()
    calls = []

    def boom(cf, ages=None):
        calls.append(1)
        raise EndpointError("down")
    monkeypatch.setattr(collector, "read_software", boom)
    with pytest.raises(EndpointError):
        collector._sync_software(db, c, NOW)
    db.rollback()
    assert db.query(EpSourceState).one().software_at == NOW                  # stamped before the call
    assert collector._sync_software(db, c, NOW + dt.timedelta(hours=23)) is None and len(calls) == 1
    with pytest.raises(EndpointError):
        collector._sync_software(db, c, NOW + dt.timedelta(hours=25))
    assert len(calls) == 2


def test_xdr_exception_never_breaks_the_endpoint_sync(db, monkeypatch):
    c = cfg()
    monkeypatch.setattr(collector, "read", lambda cf, since: {"tenants": 1, "alerts": [], "endpoints": [
        {"endpointId": "e1", "hostname": "app01", "health": "good", "ips": [], "macs": []}]})

    def boom(cf, ages=None):
        raise RuntimeError("token=secret-token-value")
    monkeypatch.setattr(collector, "read_software", boom)
    out = collector.sync_endpoint(db, c)
    assert out["ok"] and out["endpoints"] == 1 and out["software"] == "Lỗi đọc Sophos XDR: RuntimeError"
    assert "secret-token-value" not in out["software"]
    st = db.query(EpSourceState).one()
    assert st.last_error is None and st.software_note == "Lỗi đọc Sophos XDR: RuntimeError"
    assert db.query(EpEndpoint).count() == 1


def test_demo_software_cases():
    eps = demo_generator.collect(cfg(True), vms=[{"vm": f"sql-{i:02d}", "isPoweredOn": True, "guestHostname": f"SQL-{i:02d}",
                                                  "guestId": "windows2019srv_64Guest", "nics": []} for i in range(8)])["endpoints"]
    assert [e["osPlatform"] for e in eps if e["type"] == "computer"] == ["windows", "windows", "macOS"]
    rows = demo_generator.software(cfg(True), eps)["tenants"]["demo-tenant"]
    prods = [(r["product"], r["name"]) for r in rows if r["product"] != "_reported"]
    assert prods.count(("sql_server", "Microsoft SQL Server 2019 (64-bit)")) == 3
    assert ("sql_server", "Microsoft SQL Server 2017 (64-bit)") in prods and sum(p == "office" for p, _ in prods) == 2
    assert all("Management Studio" not in (n or "") and "Express" not in (n or "") for _, n in prods)       # negative cases dropped
    reported = {r["endpointId"] for r in rows if r["product"] == "_reported"}
    assert len(reported) == len([e for e in eps if e["osPlatform"] == "windows"]) - 1 and "ep-legacy-0001" not in reported
