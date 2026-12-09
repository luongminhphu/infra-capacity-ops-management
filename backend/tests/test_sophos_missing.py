"""D14: the matrix Sophos column, the Bảo vệ endpoint KPIs and rule P01 report the same VMs as "missing Sophos"."""
import datetime as dt
import json

import pytest

from app.cmdb.models import Ci
from app.correlation import engine, index, rules
from app.database import Base, SessionLocal, engine as db_engine
from app.endpoint import service
from app.models import AppSetting
from app.std_agents import compliance
from app.std_agents.models import StdAgentExemption

NOW = dt.datetime(2026, 12, 8, 9, 0, 0)
OLD = NOW - dt.timedelta(days=60)


@pytest.fixture()
def db(monkeypatch):
    Base.metadata.create_all(db_engine)
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: {a["code"]: {"configured": a["code"] == "sophos", "ok": True}
                                                                           for a in compliance.AGENTS})
    s = SessionLocal()
    wipe = lambda: [s.query(m).delete() for m in (StdAgentExemption, Ci)] + [s.query(AppSetting).filter(AppSetting.key == "xcheck.rule.P01").delete(), s.commit()]  # noqa: E731
    wipe()
    yield s
    wipe()
    s.close()


def _ci(db, name, sophos_days=None, first_seen=OLD, **attrs):
    a = {"powerOn": True, "vcenterKey": "vc1", "os": "Windows Server 2019", **attrs}
    if sophos_days is not None:
        a["agents"] = {"sophos": {"source": "s", "status": "online", "lastCheckin": (NOW - dt.timedelta(days=sophos_days)).isoformat()}}
    ci = Ci(type="vm", name=name, source_kind="vcenter", source_key=name, first_seen=first_seen, last_seen=NOW, attrs=json.dumps(a))
    db.add(ci)
    db.flush()
    return ci.id


def _seed(db):
    ids = {n: _ci(db, n, d) for n, d in (("s1", 0), ("s2", 1), ("s3", 2), ("s4", 10), ("s5", None), ("s6", None))}
    ids["app"] = _ci(db, "app", agentScope="Appliance / HĐH ngoài phạm vi")
    ids["new"] = _ci(db, "new", first_seen=NOW - dt.timedelta(days=3))
    db.commit()
    return ids


def _three(db):
    """(matrix Sophos missing names, KPI vmsMissing + vmsProtected, P01 CI ids)."""
    rows = compliance.build(db, None, NOW)["rows"]
    by_id = {r["ciId"]: r["name"] for r in rows}
    m = {r["name"] for r in rows if r["cells"]["sophos"]["state"] == "missing"}
    k = service.report(db, None, NOW)
    c = index.Ctx(now=NOW)
    c.configured = {"endpoint": ["s"]}
    engine.prepare(db, c)
    c.cis = {i: {"name": n} for i, n in by_id.items()}
    p01 = {f.ci_id for f in rules.RULES["P01"].fn(c, engine.config(db)["P01"])}
    return m, k["kpi"], {by_id[i] for i in p01}, {x["vm"]["name"] for x in k["missing"]}


def test_same_missing_vms_in_matrix_endpoint_page_and_p01(db):
    _seed(db)
    m, kpi, p01, page = _three(db)
    assert m == p01 == page == {"s5", "s6"}                              # appliance n/a, 3-day-old VM n/a, s4 stale (not missing)
    assert (kpi["vmsMissing"], kpi["vmsProtected"], kpi["vmsServers"], kpi["coveragePct"]) == (2, 4, 6, 66.7)


def test_exemption_removes_the_vm_everywhere(db):
    ids = _seed(db)
    db.add(StdAgentExemption(ci_id=ids["s5"], agent="sophos", reason="isolated", created_by="admin"))
    db.commit()
    m, kpi, p01, page = _three(db)
    assert m == p01 == page == {"s6"} and kpi["vmsMissing"] == 1


def test_p01_days_parameter_drives_both_places(db):
    _seed(db)
    db.add(AppSetting(key="xcheck.rule.P01", value=json.dumps({"on": True, "days": 1})))
    db.commit()
    m, kpi, p01, page = _three(db)
    assert m == p01 == page == {"s5", "s6", "new"} and kpi["vmsMissing"] == 3       # 3-day-old VM is no longer "new"


def test_source_down_is_unknown_not_hundred_percent(db, monkeypatch):
    _seed(db)
    from app.correlation.models import XcheckFinding
    for n in ("s5", "s6"):
        ci = db.query(Ci).filter(Ci.name == n).one()
        db.add(XcheckFinding(code=f"P01-{n}", rule="P01", state="open", level="bad", title=f"VM {n} thiếu Sophos", ci_id=ci.id,
                             first_seen=NOW, last_seen=NOW, subject_kind="ci", subject=str(ci.id)))
    db.commit()
    monkeypatch.setattr(compliance, "agent_sources", lambda _db, _now, _st=None: {a["code"]: {"configured": a["code"] == "sophos", "ok": a["code"] != "sophos"}
                                                                           for a in compliance.AGENTS})
    comp = compliance.build(db, None, NOW)
    sp = next(x for x in comp["stats"] if x["code"] == "sophos")
    assert sp["sourceOk"] is False and sp["pct"] is None and sp["level"] is None
    assert comp["total"]["pct"] is None and "Chưa xác định Sophos" in comp["conclusion"]
    k = service.report(db, None, NOW)
    assert k["kpi"]["coveragePct"] is None and k["kpi"]["vmsMissing"] == 2 and len(k["missing"]) == 2
    assert "không đồng bộ được" in k["note"]
    db.query(XcheckFinding).filter(XcheckFinding.rule == "P01").delete()
    db.commit()
