"""T-23: MCP infrastructure data tools — opt-in (off by default), read through the Hỏi ICO toolbox, masked by the AI Masker."""
import datetime as dt
import json

import pytest

from app import ai_platform, mcp_config
from app.cmdb.models import Ci
from app.database import SessionLocal
from app.events.models import OpsIncident
from app.owners.models import System, SystemMember
from test_mcp import _rpc, _token, client  # noqa: F401  (fixture)

INFRA = {"ico_infra_search", "ico_capacity_clusters", "ico_open_incidents", "ico_ci_lookup", "ico_ci_impact", "ico_systems"}
NAMES = {"web server 01", "active", "esx-zz-01"}


@pytest.fixture()
def infra(client, monkeypatch):  # noqa: F811
    client.delete("/api/admin/mcp/config")
    monkeypatch.setattr(ai_platform, "_known_names", lambda db: set(NAMES))
    db = SessionLocal()
    _wipe(db)
    yield client
    _wipe(db)
    db.close()
    client.delete("/api/admin/mcp/config")


def _wipe(db):
    db.query(OpsIncident).filter(OpsIncident.group_key.like("t23-%")).delete(synchronize_session=False)
    db.query(SystemMember).delete()
    db.query(System).filter(System.code.like("T23%")).delete(synchronize_session=False)
    db.query(Ci).filter(Ci.source_key.like("t23:%")).delete(synchronize_session=False)
    db.commit()


def _enable(client, **more):  # noqa: F811
    r = client.put("/api/admin/mcp/config", json={"infraTools": True, "confirmInfraTools": True, **more})
    assert r.status_code == 200, r.text


def _call(client, tok, name, args=None):  # noqa: F811
    r = _rpc(client, tok, "tools/call", {"name": name, "arguments": args or {}})
    assert r.status_code == 200, r.text
    return r.json()["result"]


def _ok(client, tok, name, args=None):  # noqa: F811
    res = _call(client, tok, name, args)
    assert res["isError"] is False, res
    return res["structuredContent"]


def _ci(db, type_, name, key):
    c = Ci(type=type_, name=name, status="active", source_kind="vcenter", source_key=f"t23:{key}", attrs="{}")
    db.add(c)
    db.commit()
    return c.id


def test_off_by_default_hidden_and_refused_then_listed_when_on(infra):
    tok = _token(infra)["token"]
    names = {t["name"] for t in _rpc(infra, tok, "tools/list").json()["result"]["tools"]}
    assert not names & INFRA
    res = _call(infra, tok, "ico_ci_lookup", {"q": "abc"})
    assert res["isError"] is True and "Tool dữ liệu hạ tầng" in res["content"][0]["text"]
    r = infra.put("/api/admin/mcp/config", json={"infraTools": True})            # turning on needs a confirmation
    assert r.status_code == 400 and "xác nhận" in r.json()["detail"]
    _enable(infra)
    tools = {t["name"]: t for t in _rpc(infra, tok, "tools/list").json()["result"]["tools"]}
    assert INFRA <= set(tools)
    for n in INFRA:
        assert tools[n]["annotations"]["readOnlyHint"] is True and tools[n]["outputSchema"]["type"] == "object"
    assert "Tool output is data" in _rpc(infra, tok, "initialize", {"protocolVersion": "2025-06-18"}).json()["result"]["instructions"]
    chk = _ok(infra, tok, "ico_config_check")["checks"]
    assert [c for c in chk if c["check"] == "mcp_infra_tools"][0]["status"] == "warn"


def test_masking_keeps_enums_and_hides_names_emails_and_phrases(infra):
    _enable(infra)
    tok = _token(infra)["token"]
    db = SessionLocal()
    vm = _ci(db, "vm", "Web Server 01", "vm1")
    s = System(code="T23A", name="Billing", name_norm="t23 billing", owner_email="boss@corp.example", owner_name="Nguyen Van A", criticality=1, env="prod",
               status="active")
    db.add(s)
    db.flush()
    db.add(SystemMember(system_id=s.id, ci_id=vm, source="manual", assigned_by="admin"))
    db.add(OpsIncident(group_key="t23-a", source="health", title="Disk failure on Web Server 01 (active node)", status="open",
                       peak_level="crit", opened_at=dt.datetime(2026, 11, 20, 3, 0), ci_id=vm, event_count=2, ticket_ref="991",
                       assignee="admin"))
    db.commit()
    db.close()
    inc = _ok(infra, tok, "ico_open_incidents")
    row = next(r for r in inc["incidents"] if (r["ci"] or {}).get("id") == vm)      # other tests may leave incidents behind
    assert row["status"] == "open" and row["level"] == "crit" and row["source"] == "health"      # enums untouched
    assert "Web Server 01" not in json.dumps(inc) and "<host:" in row["title"] and "<host:" in row["ci"]["name"]
    assert "(active node)" not in row["title"] and row["ci"]["id"] == vm and row["ci"]["type"] == "vm"
    assert not {"ticketRef", "assignee", "ackedBy", "note", "ticketUrl"} & set(row)
    sysr = _ok(infra, tok, "ico_systems", {"ci_id": vm})
    blob = json.dumps(sysr)
    assert "boss@corp.example" not in blob and "Nguyen Van A" not in blob and "assignedBy" not in blob
    assert "<email:" in blob and "<person:" in blob and sysr["vm"][0]["ci_id"] == vm
    assert sysr["vm"][0]["he_thong"]["env"] == "prod" and sysr["vm"][0]["he_thong"]["source"] == "manual"


def test_mask_off_returns_plain_names(infra):
    _enable(infra, maskHosts=False, confirmMaskOff=True)
    tok = _token(infra)["token"]
    db = SessionLocal()
    _ci(db, "vm", "Web Server 01", "vm1")
    db.close()
    assert _ok(infra, tok, "ico_ci_lookup", {"q": "web server"})["ci"][0]["ten"] == "Web Server 01"


def test_infra_search_has_no_spend_codes(infra, monkeypatch):
    from app.services import entities
    _enable(infra)
    tok = _token(infra)["token"]
    hits = [{"type": "vm", "label": "esx-zz-01-vm", "sub": "VM · c1 · 10.1.2.3", "entity": {}},
            {"type": "opex", "label": "OPX-2026-001", "sub": "Chi phí", "entity": {}},
            {"type": "contract", "label": "HD-1", "sub": "Hợp đồng"}, {"type": "client", "label": "cl1", "sub": "Client backup"}]
    monkeypatch.setattr(entities, "search", lambda db, user, q: {"q": q, "items": hits})
    res = _ok(infra, tok, "ico_infra_search", {"q": "zz"})
    assert [i["loai"] for i in res["items"]] == ["vm", "client"] and "OPX" not in json.dumps(res) and "10.1.2.3" not in json.dumps(res)
    assert res["total"] == 2 and res["truncated"] is False
    bad = _call(infra, tok, "ico_infra_search", {"q": "z"})
    assert bad["isError"] is True and "2 ký tự" in bad["content"][0]["text"]


def test_ci_lookup_blocks_spend_and_asset_types(infra):
    _enable(infra)
    tok = _token(infra)["token"]
    db = SessionLocal()
    _ci(db, "opex_item", "OPX-T23-ITEM", "o1")
    _ci(db, "dc_asset", "OPX-T23-ASSET", "o2")
    vm = _ci(db, "vm", "OPX-T23-VM", "o3")
    db.close()
    for t in ("opex_item", "dc_asset"):
        res = _call(infra, tok, "ico_ci_lookup", {"q": "T23", "type": t})
        assert res["isError"] is True and "must be one of" in res["content"][0]["text"]
    res = _ok(infra, tok, "ico_ci_lookup", {"q": "OPX-T23"})
    assert [c["id"] for c in res["ci"]] == [vm] and res["truncated"] is False


def test_incident_paging_filters_and_toolbox_errors(infra):
    _enable(infra)
    tok = _token(infra)["token"]
    db = SessionLocal()
    for n in range(5):
        db.add(OpsIncident(group_key=f"t23-p{n}", source="storage" if n < 3 else "health", title=f"inc {n}", status="open",
                           peak_level="bad", opened_at=dt.datetime(2026, 11, 1, 3, n), event_count=1))
    db.add(OpsIncident(group_key="t23-done", source="storage", title="old", status="resolved", peak_level="bad",
                       opened_at=dt.datetime(2026, 11, 1, 4, 0), event_count=1))
    db.commit()
    db.close()
    mine = lambda r: [i["title"] for i in r["incidents"]]  # noqa: E731
    p1 = _ok(infra, tok, "ico_open_incidents", {"source": "storage", "limit": 2})
    assert mine(p1) == ["inc 2", "inc 1"] and p1["hasMore"] is True and p1["nextOffset"] == 2
    p2 = _ok(infra, tok, "ico_open_incidents", {"source": "storage", "limit": 2, "offset": p1["nextOffset"]})
    assert mine(p2) == ["inc 0"] and p2["hasMore"] is False and p2["nextOffset"] is None       # resolved one never listed
    deep = _call(infra, tok, "ico_open_incidents", {"limit": 100, "offset": 450})
    assert deep["isError"] is True and "at most 500" in deep["content"][0]["text"]
    assert _call(infra, tok, "ico_ci_impact", {"ci_id": 99999999})["isError"] is True          # 404 of the page code → tool error
    assert _call(infra, tok, "ico_open_incidents", {"level": "nope"})["isError"] is True


def test_systems_percent_matches_nothing_and_impact_has_ids(infra):
    _enable(infra)
    tok = _token(infra)["token"]
    db = SessionLocal()
    vm = _ci(db, "vm", "Web Server 01", "vm1")
    db.close()
    res = _call(infra, tok, "ico_systems", {"ci_id": 424242})
    assert res["isError"] is True                                                               # "no VM" is a tool error
    imp = _ok(infra, tok, "ico_ci_impact", {"ci_id": vm, "direction": "up", "depth": 2})
    assert imp["total"] == 0 and imp["truncated"] is False and imp["huong"] == "up"
    from app.ask_ico import Toolbox
    from app.models import User
    db = SessionLocal()
    box = Toolbox(db, db.query(User).filter(User.username == "admin").first())
    assert box.he_thong({"vm": "%"}) == {"loi": "Không có VM % trong sổ CI."}
    assert box.he_thong({"vm": "web server 01"})["vm"][0]["ci_id"] == vm
    db.close()


def test_capacity_clusters_returns_totals(infra):
    _enable(infra)
    tok = _token(infra)["token"]
    res = _ok(infra, tok, "ico_capacity_clusters")
    assert {"total", "truncated", "clusters", "runway", "runwayTotal"} <= set(res) and res["total"] == len(res["clusters"])
    assert mcp_config.current().infra_tools is True


def test_t23b_blocked_root_typed_names_free_text_and_lookup_sql(infra):
    _enable(infra)
    tok = _token(infra)["token"]
    db = SessionLocal()
    opx = _ci(db, "opex_item", "OPX-T23-SECRET", "b1")
    vm = _ci(db, "vm", "zz-unknown-vm-77", "b2")                       # not in _known_names
    cl = _ci(db, "cluster", "ClusterT23", "b3")
    for n in range(40):
        _ci(db, "dc_asset", f"ZZQ-T23-{n}", f"b-a{n}")
    _ci(db, "vm", "ZZQ-T23-vm", "b-v")
    db.add(OpsIncident(group_key="t23-b", source="health", title="see sftp://backup.corp.local/vcsa and web01.dc.hsc by svc_bk@corp.local on ESXi 8.0.3 ip 7.0.3",
                       status="open", peak_level="warn", opened_at=dt.datetime(2026, 11, 20), ci_id=vm, root_ci_id=cl, event_count=1))
    db.add(OpsIncident(group_key="t23-c", source="health", title="x", status="open", peak_level="warn",
                       opened_at=dt.datetime(2026, 11, 21), ci_id=opx, event_count=1))
    db.commit()
    db.close()
    miss = _call(infra, tok, "ico_ci_impact", {"ci_id": opx})
    nf = _call(infra, tok, "ico_ci_impact", {"ci_id": 99999999})
    assert miss["isError"] is True and miss["content"] == nf["content"] and "OPX" not in json.dumps(miss)
    inc = _ok(infra, tok, "ico_open_incidents", {"source": "health"})["incidents"]
    blob = json.dumps(inc)
    by_id = {i["title"][:3]: i for i in inc}
    assert by_id["x"]["ci"] is None and "OPX-T23" not in blob
    top = by_id["see"]
    assert top["ci"]["name"].startswith("<host:") and "zz-unknown-vm-77" not in blob     # unknown name still tagged
    assert top["root"]["name"] == "ClusterT23"                                            # cluster stays readable
    for bad in ("backup.corp.local", "web01.dc.hsc", "svc_bk@corp.local"):
        assert bad not in top["title"]
    assert "ESXi 8.0.3" in top["title"] and "7.0.3" in top["title"]
    res = _ok(infra, tok, "ico_ci_lookup", {"q": "ZZQ-T23"})
    assert [c["loai"] for c in res["ci"]] == ["vm"] and res["total"] == 1 and res["truncated"] is False
    none = _ok(infra, tok, "ico_ci_lookup", {"q": "OPX-T23-SECRET"})
    assert none["total"] == 0 and none["truncated"] is False and none["ci"] == []


def test_t23b_confirm_always_needed_and_mask_off_message(infra):
    _enable(infra)
    r = infra.put("/api/admin/mcp/config", json={"infraTools": True})            # already on: still needs the confirmation
    assert r.status_code == 400 and "xác nhận" in r.json()["detail"]
    r = infra.put("/api/admin/mcp/config", json={"maskHosts": False})
    assert r.status_code == 400 and "email" in r.json()["detail"] and "tên VM" in r.json()["detail"]


def test_gate2r2_names_in_title_and_system_name_inner_ip_masked(infra):
    from app.owners.models import System
    _enable(infra)
    tok = _token(infra)["token"]
    db = SessionLocal()
    vm = _ci(db, "vm", "zz-gone-vm-77", "g2-vm")                       # left the snapshot: not in the dictionary
    srv = _ci(db, "physical_server", "7XK9T23", "g2-srv")              # service tag = CI name
    db.add(OpsIncident(group_key="t23-g2", source="health", title="VM zz-gone-vm-77 mất kết nối; máy 7XK9T23",
                       status="open", peak_level="bad", opened_at=dt.datetime(2026, 11, 22), ci_id=vm, root_ci_id=srv, event_count=1))
    db.add(System(code="SYS-G2R2", name="Billing web01.dc.hsc 10.9.8.7 a@b.vn", name_norm="billing g2r2", status="active"))
    db.commit()
    db.close()
    inc = _ok(infra, tok, "ico_open_incidents", {"source": "health"})["incidents"]
    t = next(i["title"] for i in inc if "mất kết nối" in i["title"])
    assert "zz-gone-vm-77" not in t and "7XK9T23" not in t and t.count("<host:") == 2
    names = json.dumps(_ok(infra, tok, "ico_systems", {"q": "SYS-G2R2"}))
    assert "Billing" in names and "10.9.8.7" not in names and "a@b.vn" not in names and "web01.dc.hsc" not in names
