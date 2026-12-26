"""Điểm hỏng đơn of a system (owners/spof.py): what other checks found, what was accepted, and what nobody could check."""
import datetime as dt
import json

import pytest

from app.baseline.models import CfgException, CfgFactState, CfgRule
from app.cmdb.models import Ci, CiLink
from app.correlation import engine
from app.correlation.models import IpBinding, XcheckFinding
from app.events.models import OpsEventOpen
from app.models import AppSetting, DatastoreState, HostHealthState, HostPathState
from app.owners import profile, spof
from app.owners.models import System, SystemMember
from app.timeutil import iso_z, to_iso_utc
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

NOW = dt.datetime.utcnow().replace(microsecond=0)
OLD = NOW - dt.timedelta(hours=30)
LABEL = {c: label for c, label, _a in spof.CHECKS}
NAA = "naa.600000000000001"


class World:
    def __init__(self, db):  # noqa: F811
        self.db, self.n = db, 0
        self.srv, self.srv2 = self.ci("physical_server", "SRV1"), self.ci("physical_server", "SRV2")
        self.h1, self.h2 = self.ci("hypervisor_host", "esx1"), self.ci("hypervisor_host", "esx2")
        self.link(self.h1, self.srv, "runs_on"), self.link(self.h2, self.srv2, "runs_on")
        self.ds = [self.ci("datastore", f"DS-{k}", key=f"vc1:ds-{k}") for k in (1, 2)]
        db.add_all([DatastoreState(vcenter_key="vc1", ds_key=f"ds-{k}", name=f"DS-{k}", host_count=2, vm_count=3, captured_at=NOW,
                                   backing=json.dumps({"naa": [NAA[:-1] + str(k)]}), hosts=json.dumps({"on": ["esx1", "esx2"], "off": {}})) for k in (1, 2)])
        db.add_all([HostPathState(vcenter_key="vc1", host=h, luns="{}", captured_at=NOW, tried_at=NOW) for h in ("esx1", "esx2")])
        db.add_all([HostHealthState(vcenter_key="vc1", host=h) for h in ("esx1", "esx2", "esx3")])
        self.cluster = CfgFactState(vcenter_key="vc1", scope="cluster", entity="c1", cluster="c1", captured_at=NOW,
                                    facts=json.dumps({"ha": True, "admissionControl": False, "rules": []}))
        db.add(self.cluster)
        spof.save_paused(db, set(), NOW)
        engine.save_config(db, {"X09": {"on": True}, "X10": {"on": True}})

    def ci(self, typ, name, key=None, **attrs):
        self.n += 1
        c = Ci(type=typ, name=name, source_kind="vcenter", source_key=key or f"{typ}:{name}:{self.n}", attrs=json.dumps(attrs), first_seen=NOW, last_seen=NOW, status="active")
        self.db.add(c)
        self.db.flush()
        return c.id

    def link(self, a, b, rel):
        self.db.add(CiLink(from_ci=a, to_ci=b, relation=rel, source="vcenter", confidence="strong", attrs="{}"))

    def system(self, code, crit=1):
        s = System(code=code, name=code, name_norm=code.lower(), criticality=crit, env="prod", status="active")
        self.db.add(s)
        self.db.flush()
        return s

    def vm(self, s, name, host=None, ds=0, on=True, facts=None, **attrs):
        v = self.ci("vm", name, **{"powerOn": on, "vcenterKey": "vc1", "cluster": "c1", **attrs})
        self.db.add(SystemMember(ci_id=v, system_id=s.id, source="manual"))
        self.link(v, host or self.h1, "hosted_on")
        if ds is not None:
            self.link(v, self.ds[ds], "stored_on")
        self.db.add(IpBinding(ip=f"10.0.0.{v}", scope="default", ci_id=v, role="guest", source="virtualization", source_key="vc1", ref=name, first_seen=NOW, last_seen=NOW))
        self.db.add(CfgFactState(vcenter_key="vc1", scope="vm", entity=name, cluster="c1", captured_at=NOW, facts=json.dumps(facts or {"stuck": []})))
        return v

    def finding(self, rule, subject, ci=None, title="t", level="warn", **kw):
        self.n += 1
        self.db.add(XcheckFinding(code=f"{rule}-{self.n:05d}", rule=rule, subject_kind="ci", subject=subject, ci_id=ci, level=level, title=title, detail="[]",
                                  **{"state": "open", "first_seen": NOW, "last_seen": NOW, **kw}))

    def facts(self, **kw):
        self.cluster.facts = json.dumps({**json.loads(self.cluster.facts), **kw})

    def get(self, s, user=None):
        self.db.commit()
        return profile.build(self.db, s.id, False, user)["spof"]


@pytest.fixture
def w(db):  # noqa: F811
    return World(db)


def _why(got):
    return {x["label"]: x["why"] for x in got["unchecked"]}


def _checks(rows):
    return [(x["check"], x["stop"]) for x in rows]


def test_all_checked_and_nothing_found(w):
    s = w.system("SYS-0001")
    w.vm(s, "a1"), w.vm(s, "a2", host=w.h2, ds=1)
    got = w.get(s)
    assert got["items"] == got["accepted"] == got["unchecked"] == []
    assert got["clear"] == list(LABEL.values())                  # admission control off is not HA off


def test_findings_of_this_system_only(w):
    a, b = w.system("SYS-0001"), w.system("SYS-0002")
    a1, a2 = w.vm(a, "a1"), w.vm(a, "a2")
    w.vm(a, "a-off", on=False)
    w.vm(b, "b1"), w.vm(b, "b2"), w.vm(b, "b3", host=w.h2)
    w.finding("X02", f"SYS-0001|{w.srv}", w.srv, "A dồn")
    w.finding("X02", f"SYS-0002|{w.srv}", w.srv, "B dồn")
    w.finding("X04", f"SYS-0002|{w.ds[0]}", w.ds[0], "B một datastore", "bad")
    w.finding("X11", "SYS-0001", a1, "A tắt HA", "info")
    w.finding("X01", "SRV1", w.srv, "SRV1 đang chạy VM của SYS-0001, SYS-0002", "crit")
    got = w.get(a)
    assert _checks(got["items"]) == [("X02", True), ("X11", False)]
    assert [v["name"] for v in got["items"][0]["vms"]] == ["a1", "a2"] and got["items"][0]["vms"][1]["ip"] == f"10.0.0.{a2}"
    assert _checks(w.get(b)["items"]) == [("X04", True), ("X02", False)]             # 2 of 3 VMs on that server: a part
    w.db.add(OpsEventOpen(source="xcheck", event_key="k", ci_id=w.srv, level="crit", title="X01 · SRV1 đang chạy VM của SYS-0002", opened_at=NOW))
    p = profile.build(w.db, a.id, False)
    assert p["facets"][0]["top"] == ["Phát hiện đối soát trên hạ tầng dùng chung"] and p["level"] == "crit"
    assert [(f["rule"], f["title"]) for f in p["findings"]] == [("X01", None), ("X02", "A dồn")]      # an owner never reads another system's name
    assert "SYS-0002" not in json.dumps(p, ensure_ascii=False) and "B dồn" not in json.dumps(p, ensure_ascii=False)


def test_level_and_facets_do_not_move(w):
    s = w.system("SYS-0001")
    v = w.vm(s, "a1")
    w.link(v, w.ci("backup_client", "a1"), "protected_by")
    w.finding("X05", "SYS-0001", v, "một VM")
    w.db.commit()
    p = profile.build(w.db, s.id, False)
    assert (p["level"], p["facets"], _checks(p["spof"]["items"])) == ("ok", [], [("X05", True)])


def test_accepted_is_listed_apart(w):
    s = w.system("SYS-0001")
    v = w.vm(s, "a1")
    w.finding("X05", "SYS-0001", v, state="ignored", ignored_reason="đã duyệt", ignored_until=NOW + dt.timedelta(days=30))
    w.facts(ha=False)
    w.db.add(CfgException(rule="cluster_ha", scope="cluster", vcenter_key="vc1", entity="c1", reason="lab", until=dt.date.today() + dt.timedelta(days=9)))
    got = w.get(s)
    assert got["items"] == [] and [(x["check"], x["accepted"]["reason"]) for x in got["accepted"]] == [("X05", "đã duyệt"), ("ha", None)]     # the owner portal: HA is of a shared cluster
    assert not {LABEL["X05"], LABEL["ha"]} & set(got["clear"])
    got = spof.for_system(w.db, s, profile.build(w.db, s.id, False)["vms"], {}, {}, lambda a: True)
    assert [x["accepted"]["reason"] for x in got["accepted"]] == ["đã duyệt", "lab"]
    w.db.query(XcheckFinding).update({"ignored_until": NOW - dt.timedelta(days=1)})
    [x] = w.get(s)["items"]
    assert (x["check"], x["state"]) == ("X05", "ignored")                                    # the acceptance has run out


def test_ha_off_and_one_host_datastore(w):
    s = w.system("SYS-0001")
    w.vm(s, "a1"), w.vm(s, "a2", ds=1)
    w.facts(ha=False)
    w.db.query(DatastoreState).filter_by(ds_key="ds-2").update({"host_count": 1})
    got = w.get(s)
    assert _checks(got["items"]) == [("local", False), ("ha", False)]
    assert [[v["name"] for v in x["vms"]] for x in got["items"]] == [["a2"], ["a1", "a2"]] and got["items"][0]["datastore"] == "DS-2"
    w.db.add(CfgRule(rule="cluster_ha", enabled=False, level="bad"))
    got = w.get(s)
    assert _checks(got["items"]) == [("local", False)] and _why(got) == {LABEL["ha"]: "quy tắc Lệch cấu hình đang tắt"}


def test_broken_apart_rule_needs_two_of_our_vms_on_one_host(w):
    a, b = w.system("SYS-0001"), w.system("SYS-0002")
    w.vm(a, "a1"), w.vm(a, "a2", host=w.h2), w.vm(b, "b1"), w.vm(b, "b2")
    w.facts(rules=[{"key": 7, "name": "tach", "kind": "apart", "on": True, "vms": ["a1", "a2", "b1", "b2"], "hosts": [], "where": {"esx1": ["a1", "b1", "b2"]}}])
    w.finding("X08", "vc1|c1|7", None, level="info")
    assert w.get(a)["items"] == []
    [x] = w.get(b)["items"]
    assert x["check"] == "X08" and [v["name"] for v in x["vms"]] == ["b1", "b2"] and "a1" not in x["title"]


def test_paths_of_this_systems_luns_only(w):
    a, b = w.system("SYS-0001"), w.system("SYS-0002")
    w.vm(a, "a1", ds=0), w.vm(b, "b1", ds=1)
    ago = iso_z(NOW - dt.timedelta(hours=1))
    from app.storage import paths
    w.db.query(HostPathState).filter_by(host="esx1").update({"luns": json.dumps({paths.lun_key(NAA): {"up": 1, "total": 4, "dead": 3, "since": ago, "low": ago}})})
    w.finding("X10", "vc1:esx1|lost", w.h1, level="bad")
    w.finding("X10", "vc1:esx1|degraded", w.h1)
    w.finding("X09", "vc1:esx2|ds-1", w.h2, "esx2 chưa mount DS-1")
    got = w.get(a)
    assert _checks(got["items"]) == [("X10", False), ("X09", False)] and "1/4 đường" in got["items"][0]["title"]
    assert w.get(b)["items"] == []


def test_what_could_not_be_checked_says_why(w):
    s = w.system("SYS-0001", crit=3)
    w.vm(s, "a1"), w.vm(s, "a2", host=w.h2, ds=1)
    engine.save_config(w.db, {"X10": {"on": False}})
    spof.save_paused(w.db, {"X04", "S01"}, NOW)
    got = w.get(s)
    why = _why(got)
    assert got["skipped"] == [LABEL["X05"], LABEL["X02"], LABEL["X11"]]
    assert why[LABEL["X10"]] == "quy tắc đang tắt" and why[LABEL["X04"]].startswith("chưa chạy")
    assert got["clear"] == [LABEL["local"], LABEL["ha"], LABEL["X08"], LABEL["X09"]]
    spof.save_paused(w.db, set(), OLD)
    assert _why(w.get(s))[LABEL["X04"]] == "chưa có lượt đối soát nào trong 24 giờ qua"


def test_an_old_finding_says_when_it_was_seen(w):
    s = w.system("SYS-0001")
    w.vm(s, "a1"), w.vm(s, "a2")
    w.finding("X04", f"SYS-0001|{w.ds[0]}", w.ds[0], last_seen=OLD)
    assert w.get(s)["items"][0]["seenAt"] is None
    spof.save_paused(w.db, {"X04"}, NOW)
    got = w.get(s)
    assert got["items"][0]["seenAt"] == to_iso_utc(OLD) and LABEL["X04"] in _why(got)


def test_rules_that_skip_what_they_do_not_see_are_not_clear(w):
    s = w.system("SYS-0001")
    host = w.ci("hypervisor_host", "esx3")                       # no usable serial: no physical server
    w.vm(s, "a1", host=host, ds=None)
    w.db.query(CfgFactState).filter_by(scope="vm").update({"captured_at": OLD})
    w.cluster.captured_at = OLD
    why = _why(w.get(s))
    assert set(why) == set(LABEL.values()) - {LABEL["X05"]}
    assert "máy chủ" in why[LABEL["X02"]] and "datastore" in why[LABEL["X04"]] and "c1" in why[LABEL["ha"]] and "1 VM" in why[LABEL["X11"]]


def test_host_out_of_service_is_not_clear(w):
    s = w.system("SYS-0001")
    w.vm(s, "a1"), w.vm(s, "a2", host=w.h2, ds=1)
    w.db.query(HostHealthState).filter_by(host="esx2").update({"maintenance": True})
    w.facts(rules=[{"key": 7, "name": "tach", "kind": "apart", "on": True, "vms": ["a1", "a2"], "hosts": [], "broken": None}])
    assert set(_why(w.get(s))) == {LABEL["X08"], LABEL["X09"], LABEL["X10"]}


def test_other_platform(w, monkeypatch):
    monkeypatch.setattr("app.sources.platform_of", lambda k: "proxmox")
    s = w.system("SYS-0001")
    w.vm(s, "a1"), w.vm(s, "a2", ds=1, host=w.h2)
    why = _why(w.get(s))
    assert {k for k, v in why.items() if v == spof.OTHER_PLATFORM} == {LABEL["ha"], LABEL["X08"], LABEL["X11"]}


def test_roles_and_no_vm_on(w, monkeypatch):
    s = w.system("SYS-0001")
    w.vm(s, "a1", on=False)
    assert w.get(s) is None
    w.vm(s, "a2")
    monkeypatch.setattr("app.access.can_open", lambda user, area: area == "security")
    got = w.get(s, user=object())
    assert (got["clear"], got["unchecked"]) == ([LABEL["ha"]], [])
    monkeypatch.setattr("app.access.can_open", lambda user, area: False)
    assert w.get(s, user=object()) is None


def test_engine_keeps_the_paused_rules(db, monkeypatch):  # noqa: F811
    from app.correlation import index, rules
    monkeypatch.setattr(engine, "evaluate", lambda c, cfg: ({}, set(rules.RULES) - {"X09", "X10"}, {"X09", "X10"}))
    monkeypatch.setattr(index, "build", lambda d, now: (index.Ctx(now=NOW), {}))
    engine.run(db, NOW)
    v = db.get(AppSetting, spof.PAUSED_KEY).value
    assert v == f"{NOW.isoformat()}|{','.join(spof.RULES)}" and len(v) < 255
