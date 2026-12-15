"""R5: vLCM compliance client — path allow-list, read-only call log, per-cluster results, parser shapes, demo cases."""
from types import SimpleNamespace as NS

import pytest

from app.config import VCenterConfig
from app.storage import StorageError
from app.vcenter import appliance, demo_generator as demo, vlcm

CPL = "/api/esx/settings/clusters/{}/software/compliance"


@pytest.mark.parametrize("path", [vlcm.CLUSTERS, CPL.format("domain-c8"), CPL.format("domain-c1234")])
def test_check_accepts(path):
    assert vlcm.check(path)


@pytest.mark.parametrize("path", [
    "/api/esx/settings/clusters/domain-c8/software?action=scan", "/api/esx/settings/clusters/domain-c8/software?action=check",
    "/api/esx/settings/clusters/domain-c8/software?action=apply", "/api/esx/settings/clusters/domain-c8/software?action=stage",
    "/api/esx/settings/clusters/domain-c8/software", "/api/esx/settings/clusters/domain-c8/software/drafts",
    CPL.format("domain-c8\n"), CPL.format("domain-c8/x"), CPL.format("domain-c%38"), CPL.format("domain-c٣"),
    CPL.format("domain-c8") + "?", vlcm.CLUSTERS + "?x=1", CPL.format("")])
def test_check_rejects(path):
    assert not vlcm.check(path)


class Fake:
    """Stands in for JsonClient: records every request, answers from a table path -> payload | Exception."""
    log, table = [], {}

    def __init__(self, *a, **k):
        self.headers = {}

    def request(self, method, path, params=None, headers=None, body=None):
        Fake.log.append((method, path))
        return ("tok", {})

    def get(self, path, params=None):
        Fake.log.append(("GET", path))
        r = Fake.table[path]
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def fake(monkeypatch):
    Fake.log, Fake.table = [], {}
    monkeypatch.setattr(appliance, "JsonClient", Fake)
    return Fake


CFG = NS(host="vc", port=443, verify_ssl=False, ca_pem="", timeout=5, username="u", password="p")


def _clusters(fake, ids, **results):
    fake.table[vlcm.CLUSTERS] = [{"cluster": c, "name": f"n-{c}"} for c in ids]
    for c in ids:
        fake.table[CPL.format(c)] = results.get(c.replace("-", "_"), {"hosts": {}, "host_info": {}})


def _err(code):
    return StorageError("x", status=code)


def test_read_only_get_and_session(fake):
    _clusters(fake, ["domain-c8", "domain-c9"], domain_c8=_err(404), domain_c9=_err(503))
    r = vlcm.read(CFG)
    assert r["status"] == "ok" and [c["result"] for c in r["clusters"]] == ["noResult", "error"]
    methods = [m for m, _ in fake.log]
    assert methods[0] == "POST" and methods[-1] == "DELETE" and set(methods[1:-1]) == {"GET"}
    assert fake.log[0][1] == fake.log[-1][1] == "/api/session"


def test_all_denied_is_no_permission_one_denied_is_ok(fake):
    _clusters(fake, ["domain-c8", "domain-c9"], domain_c8=_err(403), domain_c9=_err(403))
    assert vlcm.read(CFG)["status"] == "noPermission"
    _clusters(fake, ["domain-c8", "domain-c9"], domain_c8=_err(403))
    r = vlcm.read(CFG)
    assert r["status"] == "ok" and [c["result"] for c in r["clusters"]] == ["denied", "ok"]


def test_list_denied_and_budget_cut(fake):
    fake.table[vlcm.CLUSTERS] = _err(403)
    assert vlcm.read(CFG)["status"] == "noPermission"
    _clusters(fake, ["domain-c8"])
    r = vlcm.read(CFG, budget=0)
    assert r["status"] == "ok" and r["clusters"][0]["result"] == "cut"
    assert ("GET", CPL.format("domain-c8")) not in fake.log


def test_bad_ids_skipped_and_order(fake):
    _clusters(fake, ["domain-c1", "domain-c2", "domain-c3", "../x", "domain-c9\n"])
    r = vlcm.read(CFG, prefer=["domain-c3", "domain-c1"])
    assert [c["moid"] for c in r["clusters"]] == ["domain-c2", "domain-c3", "domain-c1"] and r["skipped"] == 2
    assert not any("../" in p or "\n" in p for _, p in fake.log)


def test_unexpected_error_never_raises_and_closes_session(fake):
    _clusters(fake, ["domain-c8"], domain_c8=ValueError("boom"))
    r = vlcm.read(CFG)
    assert r["status"] == "error" and r["error"] == "ValueError" and r["clusters"] == []
    assert fake.log[-1] == ("DELETE", "/api/session")


def test_parse_cluster_shapes():
    ok = {"status": "COMPLIANT", "current": {"version": "8.0.3-0.0.1"}, "target": {"version": "8.0.3-0.0.1"}}
    host = {"status": "NON_COMPLIANT", "impact": "REBOOT_REQUIRED", "scan_time": "2026-12-14T10:00:00.000Z", "commit": "c1",
            "base_image": ok, "add_on": {"status": "COMPLIANT", "current": {"name": "Dell", "version": "1"}, "target": {"name": "Dell", "version": "2"}},
            "hardware_support": [{"key": "a", "value": {"status": "COMPLIANT", "current": {"version": "1"}}},
                                 {"key": "b", "value": {"status": "NON_COMPLIANT", "current": {"version": "1"}, "target": {"version": "2"}}}],
            "components": [{"key": "c1", "value": {"status": "INCOMPATIBLE"}}, {"key": "c2", "value": {"status": "COMPLIANT"}}],
            "solutions": {"s": {"status": "NON_COMPLIANT"}}}
    p = {"scan_time": "2026-12-14T09:00:00+07:00", "hosts": [{"key": "host-1", "value": host}, {"key": "host-2", "value": ok},
                                                         {"key": "host-3", "value": {"status": "COMPLIANT"}}],
         "host_info": {"host-1": {"name": "esx1"}, "host-3": {"name": "esx3"}, "host-4": {"name": "esx4"}, "host-5": {}},
         "unavailable_hosts": ["host-4", "host-5", "host-1"]}
    rows = {r["host"]: r for r in vlcm.parse_cluster(p)}
    assert set(rows) == {"esx1", "esx3", "esx4"}              # host-2 has no name, host-5 has no name
    a = rows["esx1"]
    assert (a["hspStatus"], a["hspCur"], a["hspTgt"]) == ("NON_COMPLIANT", "1", "2")    # first HSM that has a target
    assert (a["addonCur"], a["addonTgt"], a["compBad"], a["commit"]) == ("Dell 1", "Dell 2", 1, "c1")
    assert a["scanTime"] == "2026-12-14T10:00:00Z" and a["baseCur"] == "8.0.3-0.0.1"
    assert rows["esx3"]["scanTime"] == "2026-12-14T02:00:00Z" and rows["esx3"]["hspTgt"] is None
    assert rows["esx4"]["status"] == "UNAVAILABLE" and rows["esx4"]["baseCur"] is None and rows["esx4"]["scanTime"] == "2026-12-14T02:00:00Z"


def test_demo_cases():
    cfg = VCenterConfig("vc1", "vc1", "vc1", 443, "", "", False, demo=True)
    r = demo.collect_vlcm(cfg)
    hosts_inv, _ = demo.collect_inventory(cfg)
    assert r["status"] == "ok" and [c["result"] for c in r["clusters"]] == ["ok", "noResult", "ok"]
    h = r["clusters"][0]["hosts"]
    build = next(x["esxiBuild"] for x in hosts_inv if x["host"] == h[0]["host"])
    assert h[0]["baseStatus"] == "NON_COMPLIANT" and build in h[0]["baseCur"] and h[0]["baseTgt"] != h[0]["baseCur"]
    assert (h[1]["hspCur"], h[1]["hspTgt"]) == ("DEL.802.0.0-1.0", "DEL.803.0.0-1.1")
    assert h[2]["status"] == "INCOMPATIBLE" and [x["status"] for x in h].count("UNAVAILABLE") == 1
    assert all(x["status"] == "COMPLIANT" for x in h[3:-1]) and h[-1]["status"] == "UNAVAILABLE" and all(x["status"] == "COMPLIANT" for x in r["clusters"][2]["hosts"])
    r2 = demo.collect_vlcm(VCenterConfig("vc2", "vc2", "vc2", 443, "", "", False, demo=True))
    assert r2["status"] == "noPermission" and {c["result"] for c in r2["clusters"]} == {"denied"}


def test_get_refuses_before_sending(fake):
    with pytest.raises(StorageError):
        vlcm._get(fake(), "/api/esx/settings/clusters/domain-c8/software?action=scan")
    assert fake.log == []


def test_session_allow_only_session_writes():
    assert appliance.allow("POST", "/api/session") and appliance.allow("DELETE", "/api/session")
    for m, p in (("POST", "/api/esx/settings/clusters/domain-c8/software?action=scan"), ("PUT", "/api/session"), ("PATCH", "/api/session")):
        assert not appliance.allow(m, p)


def test_odd_payload_and_no_answer(fake, monkeypatch):
    # one cluster with an unparsable payload is an error for that cluster only; a timeout (no HTTP status) stops the round
    _clusters(fake, ["domain-c1", "domain-c2", "domain-c3", "domain-c4"],
              domain_c1={"hosts": {"host-1": {"status": "COMPLIANT"}}, "host_info": "broken", "scan_time": 1734250000},
              domain_c2=["not", "a", "dict"], domain_c3=_err(None))
    real = vlcm.parse_cluster
    monkeypatch.setattr(vlcm, "parse_cluster", lambda p: real(p) if isinstance(p, dict) else 1 / 0)   # a parser bug on c2 only
    r = vlcm.read(CFG)
    assert r["status"] == "ok" and [c["result"] for c in r["clusters"]] == ["ok", "error", "error", "cut"]
    assert r["clusters"][0]["hosts"] == []                       # host without a name in host_info is dropped, int scan_time ignored
    assert ("GET", CPL.format("domain-c4")) not in fake.log
