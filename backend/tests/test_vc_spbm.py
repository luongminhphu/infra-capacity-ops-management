"""SPBM read (R4): whitelist stub, session wiring, read() against a fake PBM. No network."""
import datetime as dt
import socket
from http.client import HTTPException
from types import SimpleNamespace as NS

import pytest
from pyVmomi import SoapStubAdapter, VmomiSupport, pbm, vim, vmodl

from app.vcenter import spbm


def _stub():
    return spbm._ReadOnlyPbmStub(host="vc", port=443, path="/pbm/sdk", version="pbm.version.version11",
                                 requestContext={"vcSessionCookie": "SID123"}, sessionId="SID123", poolSize=1)


def _boom(monkeypatch):
    def no(*a, **k):
        raise AssertionError("must not reach the wire")
    monkeypatch.setattr(SoapStubAdapter, "SerializeRequest", no)
    monkeypatch.setattr(SoapStubAdapter, "GetConnection", no)


def test_forbidden_calls_never_serialize(monkeypatch):
    _boom(monkeypatch)
    st = _stub()
    cm, pm = pbm.compliance.ComplianceManager("ComplianceManager", st), pbm.profile.ProfileManager("ProfileManager", st)
    ref = [pbm.ServerObjectRef(objectType="virtualMachine", key="vm-1")]
    for call in (lambda: cm.PbmCheckCompliance(entities=ref), lambda: cm.PbmCheckRollupCompliance(entity=ref),
                 lambda: cm.PbmFetchComplianceResult(entities=ref), lambda: pm.PbmDelete(profileId=[pbm.profile.ProfileId(uniqueId="p")]),
                 lambda: pm.PbmCreate(createSpec=pbm.profile.CapabilityBasedProfileCreateSpec()),
                 lambda: pbm.ServiceInstance("ServiceInstance", st).content):    # property read = Fetch
        with pytest.raises(PermissionError):
            call()


def test_allowed_pairs_reach_super(monkeypatch):
    seen = []
    monkeypatch.setattr(SoapStubAdapter, "InvokeMethod", lambda self, mo, info, args, outer=None: seen.append(info.wsdlName))
    st = _stub()
    pbm.ServiceInstance("ServiceInstance", st).PbmRetrieveServiceContent()
    ref0 = pbm.ServerObjectRef(objectType="virtualMachine", key="vm-1")
    cm = pbm.compliance.ComplianceManager("ComplianceManager", st)
    cm.PbmQueryByRollupComplianceStatus(status="nonCompliant")
    cm.PbmFetchRollupComplianceResult(entity=[ref0])
    pm = pbm.profile.ProfileManager("ProfileManager", st)
    pm.PbmQueryProfile(resourceType=pbm.profile.ResourceType(resourceType="STORAGE"), profileCategory="REQUIREMENT")
    pm.PbmRetrieveContent(profileIds=[pbm.profile.ProfileId(uniqueId="p")])
    assert len(seen) == 5 and {w for w in seen} == {w for _, w in spbm.ALLOWED}


def test_open_carries_session_in_header_not_thread_local():
    si = NS(_stub=NS(GetSessionId=lambda: "SID123", host="vc.local:443", schemeArgs={"context": None}))
    st = spbm._open(si, 120)
    assert st.schemeArgs["timeout"] == 20 and st.path == "/pbm/sdk"
    req = st.SerializeRequest(pbm.ServiceInstance("ServiceInstance", st), pbm.ServiceInstance.RetrieveContent.info, {})
    req = req.decode() if isinstance(req, bytes) else req
    assert "<vcSessionCookie" in req and "SID123" in req
    assert not VmomiSupport.GetRequestContext()
    with pytest.raises(RuntimeError):
        spbm._open(NS(_stub=NS(GetSessionId=lambda: "", host="vc:443", schemeArgs={})), 20)


class Fake:
    def __init__(self, status_refs, results=None, fetch_err=None):
        self.refs, self.results, self.fetch_err, self.fetches = status_refs, results or {}, fetch_err, []
        self.pm = self.cm = self
        self.stub = NS(DropConnections=lambda: setattr(self, "dropped", True))

    def PbmQueryByRollupComplianceStatus(self, status):
        return self.refs.get(status, [])

    def PbmQueryProfile(self, **k):
        return ["p1"]

    def PbmRetrieveContent(self, profileIds):
        return [NS(profileId=NS(uniqueId="p1"), name="Gold" + "x" * 100)]

    def PbmFetchRollupComplianceResult(self, entity):
        self.fetches.append([e.key for e in entity])
        if self.fetch_err and (len(entity) > 1 or entity[0].key == self.bad):
            raise self.fetch_err
        t = dt.datetime(2026, 12, 10, 3, 0, tzinfo=dt.timezone.utc)
        return [NS(entity=e, oldestCheckTime=t, result=[NS(profile=NS(uniqueId="p1")), NS(profile=NS(uniqueId="p1"))])
                for e in entity]


def ref(key, t="virtualMachine"):
    return pbm.ServerObjectRef(objectType=t, key=key)


def run(monkeypatch, fake, vms, **kw):
    monkeypatch.setattr(spbm, "_open", lambda si, t: fake.stub)
    monkeypatch.setattr(pbm, "ServiceInstance",
                        lambda *a: NS(PbmRetrieveServiceContent=lambda: NS(profileManager=fake, complianceManager=fake)))
    return spbm.read(None, NS(about=NS(instanceUuid="U")), {m: None for m in vms}, **kw)


def test_read_facts_and_precedence(monkeypatch):
    f = Fake({"nonCompliant": [ref("vm-7"), ref("vm-9:2000", "virtualDiskId"), ref("vm-404")],
              "outOfDate": [ref("vm-7"), ref("vm-8")]})
    r = run(monkeypatch, f, ["vm-7", "vm-8", "vm-9"])
    assert (r["status"], len(r["facts"]), r["cut"]) == ("ok", 3, 0) and f.dropped
    assert r["facts"]["vm-7"]["policyCompliance"] == "nonCompliant" and r["facts"]["vm-8"]["policyCompliance"] == "outOfDate"
    assert r["facts"]["vm-9"]["policyCompliance"] == "nonCompliant"
    v = r["facts"]["vm-7"]
    assert v["storagePolicies"] == ["Gold" + "x" * 76] and v["policyCheckedAt"].startswith("2026-12-10T03:00") and v["policyReadAt"]


def test_batches_halving_cut_and_errors(monkeypatch):
    ids = [f"vm-{i:03d}" for i in range(250)]
    f = Fake({"nonCompliant": [ref(i) for i in ids]})
    run(monkeypatch, f, ids)
    assert [len(x) for x in f.fetches] == [100, 100, 50]
    f = Fake({"nonCompliant": [ref(i) for i in ids[:4]]}, fetch_err=ValueError("x")); f.bad = "vm-001"
    r = run(monkeypatch, f, ids)
    assert len(f.fetches) == 3 and r["facts"]["vm-000"]["policyCompliance"] == "nonCompliant" and "storagePolicies" not in r["facts"]["vm-000"]
    r = run(monkeypatch, Fake({"nonCompliant": [ref("vm-1")]}), ["vm-1"], budget=0)
    assert r["cut"] == 1 and len(r["facts"]) == 1


def test_read_swallows_failures(monkeypatch):
    f = Fake({"nonCompliant": [ref("vm-1")]}, fetch_err=vim.fault.NoPermission()); f.bad = "vm-1"
    r = run(monkeypatch, f, ["vm-1"])
    assert r["status"] == "noPermission" and r["facts"] == {}
    f = Fake({"nonCompliant": [ref("vm-1")]}, fetch_err=socket.timeout("t")); f.bad = "vm-1"
    r = run(monkeypatch, f, ["vm-1"])
    assert r["status"] == "error" and r["facts"] == {}


def test_allowed_name_on_wrong_object_is_refused(monkeypatch):
    _boom(monkeypatch)
    with pytest.raises(PermissionError):
        vim.ServiceInstance("ServiceInstance", _stub()).RetrieveContent()


def test_open_keeps_tls_context_and_ipv6_host():
    ctx = object()
    st = spbm._open(NS(_stub=NS(GetSessionId=lambda: "S", host="[fe80::1]:8443", schemeArgs={"context": ctx})), 20)
    assert st.schemeArgs["context"] is ctx and st.host == "[fe80::1]:8443"


def test_denied_only_for_real_permission_faults():
    assert spbm._denied(vim.fault.NoPermission()) and spbm._denied(HTTPException("403 Forbidden"))
    assert not spbm._denied(vmodl.fault.InvalidArgument(msg="Entity vm-1403 not found"))
    assert not spbm._denied(vim.fault.NotAuthenticated()) and not spbm._denied(HTTPException("503 Service Unavailable"))


def test_service_down_stops_without_halving(monkeypatch):
    f = Fake({"nonCompliant": [ref(f"vm-{i}") for i in range(4)]}, fetch_err=HTTPException("503 Service Unavailable")); f.bad = "vm-0"
    r = run(monkeypatch, f, [f"vm-{i}" for i in range(4)])
    assert r["status"] == "error" and len(f.fetches) == 1


def test_demo_spbm_only_on_vmware():
    from app.vcenter import demo_generator
    from app.vcenter.client import VCenterConfig
    hosts, vms = demo_generator.collect_inventory(VCenterConfig("vc1", "A", "demo", 443, "u", "p", False, demo=True))
    c1, c2, c3 = (demo_generator.collect_config(hosts, vms, s) for s in ("ok", "noPermission", None))
    assert c1["spbm"] == {"status": "ok", "cut": 0} and any("policyCompliance" in v["facts"] for v in c1["vms"])
    assert c2["spbm"]["status"] == "noPermission" and not any("policyCompliance" in v["facts"] for v in c2["vms"])
    assert "spbm" not in c3 and not any("policyCompliance" in v["facts"] for v in c3["vms"])
