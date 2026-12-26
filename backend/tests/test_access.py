"""PQ: role × feature-area matrix. What each role may open and change, what a denied reader gets back (403 for a page,
None for a block of a composite payload), the matrix editor, Entra app roles, and that nobody gains rights by upgrading."""
import datetime as dt
import json

import pytest
from fastapi.routing import APIRoute

from app import access, api_catalog, exports
from app.access.models import RolePermission
from app.cmdb.models import Ci
from app.access.routes import CARD_AREA, SOURCE_AREA, TAG_AREA, area_of
from app.database import SessionLocal, get_db
from app.main import app as fastapi_app
from app.models import AuditLog, LicenseEntitlement, ReportArchive, User
from test_auth_entra import _error, _finish, _start, entra  # noqa: F401  (fixture)
from test_entities import HOSTS, VMS
from test_owner_access import owners  # noqa: F401  (fixture)
from test_spend_opex import _login, _user, admin, app_  # noqa: F401  (fixtures)

ROLES = list(access.ROLES)
ROUTES = [r for r in fastapi_app.routes if isinstance(r, APIRoute)]


def test_every_route_is_walked_and_closes_its_db_session_before_the_response_is_sent():
    """ROUTES is what the permission tests loop over: an upgrade that nests routers would leave it almost empty. Without
    scope="function" FastAPI keeps the session (and its pooled connection) until a slow client has read the whole file."""
    assert len(ROUTES) > 700

    def deps(d):
        for x in d.dependencies:
            yield x
            yield from deps(x)
    assert not {r.path for r in ROUTES for d in deps(r.dependant) if d.call is get_db and d.scope != "function"}


def _account(name, role, spend="none", **kw):
    _user(name, spend)
    s = SessionLocal()
    u = s.query(User).filter_by(username=name).one()
    u.app_role, u.app_role_source, u.owner_admin, u.access_scope = role, "ui", kw.get("owner_admin", False), "full"
    s.commit()
    s.close()


@pytest.fixture()
def by_role(app_):  # noqa: F811
    s = SessionLocal()
    s.query(RolePermission).delete()
    s.commit()
    s.close()
    for r in ROLES:
        _account(f"pq-{r}", r)
    _user("pq-old", "none")                                # as after the upgrade: nobody has picked a role yet
    yield lambda name: _login(app_, f"pq-{name}")
    s = SessionLocal()
    s.query(RolePermission).delete()
    s.query(User).filter(User.username.like("pq-%")).delete(synchronize_session=False)
    s.commit()
    s.close()


@pytest.fixture()
def inventory(monkeypatch):
    from app import data_access
    from app.services import entities
    entities._cache.clear()
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, VMS, []))
    yield
    entities._cache.clear()


# ---------------------------------------------------------------- the matrix itself
def test_default_matrix_is_the_one_the_owner_approved():
    got = {a: "".join(access.DEFAULTS[r][a][0] for r in ("operator", "engineer", "auditor", "finance")) for a in access.AREAS}
    assert got == {"home": "eevv", "capacity": "evvn", "backup": "evvn", "incidents": "eevn", "change": "evvn", "simulate": "eevn",
                   "demand": "evvv", "license": "evvv", "inventory": "evvn", "dcim": "evvv", "owners": "evvv", "security": "evvn",
                   "audit": "nnvn", "iso": "vvvn"}


def test_every_route_and_block_is_classified():
    tags = {(r.tags or [""])[0] for r in ROUTES if r.path.startswith("/api/")}
    assert tags - set(TAG_AREA) == set()                   # an unknown tag is closed to everyone but admins: classify it on purpose
    known = {*access.AREAS, "settings", access.ALWAYS}
    for a in [*(area_of(r) for r in ROUTES), *SOURCE_AREA.values(), *CARD_AREA.values()]:
        assert set([a] if isinstance(a, str) else a) <= known, a
    from app import inbox
    assert {n for n, _, _ in inbox.PROVIDERS} - set(SOURCE_AREA) == set()


def test_exports_need_the_same_area_as_their_route():
    routes = {(m, r.path): area_of(r) for r in ROUTES for m in r.methods}
    for e in exports.EXPORTS:
        route = routes.get((e["method"], e["path"]))
        if route is not None and route != access.ALWAYS:
            assert e["area"] == route, e["id"]


def _writes(role):
    """Changing routes the role may call, those that check nothing but the area ("Xem") left out."""
    u = User(username="x", access_scope="full", app_role=role)
    out = set()
    for r in ROUTES:
        if api_catalog.access_of(r) == "operate" and access.can_open(u, area_of(r), "edit"):
            out |= {f"{m} {r.path}" for m in r.methods}
    return out


def test_upgrade_gives_an_existing_account_exactly_what_it_could_change_before():
    before = {"PUT /api/import-mappings", "POST /api/inbox/ack", "POST /api/inbox/assign", "POST /api/incidents/bulk/ack",
              "POST /api/incidents/{iid}/{action}", "POST /api/incidents/{iid}/security", "POST /api/sizing/scenarios", "DELETE /api/sizing/scenarios/{sid}",
              "PUT /api/sizing/scenarios/{sid}"}
    assert _writes(None) == _writes("engineer") == before
    assert _writes("auditor") == _writes("finance") == set()
    assert before < _writes("operator")


def test_view_only_roles_reach_no_other_changing_route():
    """Every non-GET route that asks only for "Xem" must be a calculation, an export or the reader's own data."""
    reads = {*(f"/api/ai/{x}" for x in ("home-brief", "ask", "backup-analysis", "column-mapping", "os-classify", "vm-changes")),
             *(f"/api/bom/{x}" for x in ("export", "parse", "summary")), *(f"/api/sizing/{x}" for x in ("ai-narrative", "calc", "export", "import", "pdf")),
             "/api/export/xlsx", "/api/me/prefs", "/api/usage/nav", "/api/dr/simulate",
             "/api/licensing/whatif", "/api/rollout/preview", "/api/assets/dc/aged-mail", "/api/assets/dc/aged-mail/preview", "/api/assets/dc/list.xlsx",
             "/api/assets/dc/inventory-form.pdf", "/api/assets/dc/inventory-form.xlsx", "/api/import-mappings/lookup",
             "/api/backup/diagnose/{diag_id}/ai", "/api/incidents/{iid}/assist/ai",
             "/api/report-archive/{archive_id}",           # own copies only (checked in the route)
             "/api/correlation/findings/{code}",           # owner admin / Chi phí editor (checked in service.decide)
             "/api/agenda/mute"}                           # right of the object's own source (checked in the route)
    rest = [r.path for r in ROUTES if r.methods - {"GET", "HEAD"} and api_catalog.access_of(r) == "user"
            and r.path not in reads and not r.path.startswith(("/api/auth/", "/api/ai/ask/"))]
    assert rest == []
    # "Thao tác" on ALWAYS would let everybody write, on "settings" nobody but administrators
    assert [r.path for r in ROUTES if api_catalog.access_of(r) == "operate" and area_of(r) in (access.ALWAYS, "settings")] == []


# ---------------------------------------------------------------- real calls
PAGES = {"capacity": "/api/compliance/findings", "backup": "/api/dr", "incidents": "/api/incidents", "change": "/api/changes",
         "simulate": "/api/sizing/scenarios", "demand": "/api/itsm/requests", "license": "/api/licensing/entitlements", "inventory": "/api/ci",
         "dcim": "/api/racks", "owners": "/api/systems", "security": "/api/baseline", "home": "/api/inbox", "audit": "/api/vcaccess", "settings": "/api/admin/users"}


@pytest.mark.parametrize("role", [*ROLES, "old"])
def test_pages_open_or_refuse_by_role(by_role, role):
    c = by_role(role)
    me = c.get("/api/auth/me").json()
    assert me["role"] == ("engineer" if role == "old" else role)
    for area, path in PAGES.items():
        r = c.get(path)
        assert r.status_code in (200, 403)
        assert (r.status_code == 200) == (me["areas"][area] != "none"), (role, path, r.status_code, r.text[:200])


def test_auditor_reads_audit_pages_but_confirms_nothing(by_role):
    c = by_role("auditor")
    assert c.get("/api/vcaccess").status_code == 200
    assert c.get("/api/evidence/iso27001.pdf?period=bad").status_code in (400, 422)      # past the right check
    assert by_role("engineer").get("/api/evidence/iso27001.pdf?period=bad").status_code == 403
    assert c.post("/api/vcaccess/confirm", json={}).status_code == 403


def test_view_only_is_refused_when_it_changes_data(by_role):
    body = {"name": "RACK-PQ", "uHeight": 42}
    assert by_role("auditor").post("/api/racks", json=body).status_code == 403
    assert by_role("auditor").post("/api/dr/drills/1/restore").status_code == 403
    assert "chỉ được xem" in by_role("engineer").post("/api/racks", json=body).json()["detail"]
    ok = by_role("operator").post("/api/racks", json=body)
    assert ok.status_code == 200, ok.text
    assert by_role("operator").delete(f"/api/racks/{ok.json()['id']}").status_code == 200
    for role in ROLES:                                     # touches live systems / configuration: administrators only
        c = by_role(role)
        assert c.post("/api/sources/sync-all").status_code == 403
        assert c.put("/api/admin/roles", json={"cells": {}}).status_code == 403


def test_owner_admin_flag_still_manages_systems_and_windows(by_role):
    _account("pq-flag", "engineer", owner_admin=True)
    _account("pq-flagfin", "finance", owner_admin=True)
    for name in ("flag", "flagfin"):
        c = by_role(name)
        assert c.get("/api/auth/me").json()["areas"]["owners"] == "edit"
        assert c.post("/api/maintenance", json={}).status_code == 422          # past the right check, body refused
    assert by_role("engineer").post("/api/maintenance", json={}).status_code == 403


def test_receive_into_a_capex_project_needs_the_spend_editor(by_role):
    body = {"common": {}, "rows": [], "dryRun": True, "capexCode": "CPX-X"}
    r = by_role("operator").post("/api/assets/dc/receive", json=body)
    assert r.status_code == 403 and "Capex" in r.json()["detail"]
    _account("pq-both", "operator", spend="editor")
    assert by_role("both").post("/api/assets/dc/receive", json=body).status_code == 404       # past the check: no such project


# ---------------------------------------------------------------- composite payloads: no trace of a closed area
def test_vm_and_host_cards_leave_out_closed_areas(by_role, inventory, admin):  # noqa: F811
    url = "/api/entities/vm?name=sql-prod-01&vcenter=vc1"
    assert by_role("finance").get(url).status_code == 403                      # neither inventory nor capacity
    full = by_role("engineer").get(url).json()
    assert full["backup"] is not None and full["findings"] is not None
    admin.put("/api/admin/roles", json={"cells": {"auditor": {"capacity": "none", "backup": "none", "security": "none", "owners": "none"}}})
    d = by_role("auditor").get(url).json()
    assert d["config"]["ipAddress"] == "10.1.2.3"                              # the inventory part stays
    for block, area in CARD_AREA.items():
        if area in ("capacity", "backup", "security", "owners"):
            assert d.get(block) is None, block
    h = by_role("auditor").get("/api/entities/host?name=esx01.corp.local&vcenter=vc1").json()
    assert h["capacity"] is None and h["hardware"]["model"] == "PowerEdge R750"


def test_search_returns_only_what_the_role_can_open(by_role, inventory, owners):  # noqa: F811
    q = lambda role, text: {i["type"] for i in by_role(role).get(f"/api/search?q={text}").json()["items"]}  # noqa: E731
    assert "host" in q("engineer", "esx01") and "vm" in q("engineer", "sql-prod")
    assert q("finance", "esx01") == set() and q("finance", "sql-prod") == set()
    assert "system" in q("finance", "SYS-9001")
    from app.ask_ico import Toolbox
    s = SessionLocal()
    box = Toolbox(s, s.query(User).filter_by(username="pq-finance").one())
    assert "loi" in box.run("thong_tin_vm", {"ten": "sql-prod-01"}) and "loi" in box.run("backup_client", {"ten": "sql"})
    s.close()


def test_inbox_items_follow_the_area_of_their_source():
    from app import inbox
    u = lambda role, **kw: User(username="x", access_scope="full", app_role=role, spend_role="none", **kw)  # noqa: E731
    seen = lambda role: {src for src in SOURCE_AREA if inbox.visible(inbox.item(src, "bad", "k", "t"), u(role), {})}  # noqa: E731
    assert seen("engineer") == set(SOURCE_AREA) - {"storage_blob", "database"}
    assert seen("finance") == {"hardware", "asset", "system", "review", "reclaim", "license", "spend"}
    assert not inbox.visible(inbox.item("brand_new_source", "bad", "k", "t"), u("engineer"), {})        # unlisted = closed
    assert not inbox.visible(inbox.item("system", "bad", "k", "t", feature="backup"), u("finance"), {})


def test_system_profile_and_timeline_hide_closed_areas(by_role, owners):  # noqa: F811
    from app.events.models import OpsEvent
    s = SessionLocal()
    now = dt.datetime.utcnow()
    for src in ("backup", "hardware"):
        s.add(OpsEvent(ci_id=owners["acc-a1"], source=src, event_key=f"pq-{src}", level="bad", title=src, transition="open", at=now))
    s.commit()
    try:
        p = by_role("finance").get(f"/api/systems/{owners['A']}/profile").json()
        assert p["counts"]["vms"] == 2 and [p["counts"][k] for k in ("noBackup", "sophos", "incidents", "findings")] == [None] * 4
        assert all(v["backup"] is None for v in p["vms"])
        assert by_role("engineer").get(f"/api/systems/{owners['A']}/profile").json()["counts"]["noBackup"] == 2
        from app.events.service import ci_timeline
        see = lambda role: {e["source"] for e in ci_timeline(s, owners["acc-a1"], s.query(User).filter_by(username=f"pq-{role}").one())}  # noqa: E731
        assert see("engineer") == {"backup", "hardware"} and see("finance") == {"hardware"}
    finally:
        s.query(OpsEvent).filter(OpsEvent.event_key.like("pq-%")).delete(synchronize_session=False)
        s.commit()
        s.close()


def test_owner_portal_shows_a_full_account_all_systems_only_with_the_owners_area(by_role, owners, admin):  # noqa: F811
    assert len(by_role("finance").get("/api/owner/systems").json()["items"]) == 3
    admin.put("/api/admin/roles", json={"cells": {"finance": {"owners": "none"}}})
    c = by_role("finance")
    assert c.get("/api/owner/systems").json()["items"] == []
    assert c.get(f"/api/owner/systems/{owners['A']}/profile").status_code == 404
    assert c.get("/api/systems").status_code == 403


def test_registry_hides_facts_of_closed_areas(by_role, owners, admin):  # noqa: F811
    s = SessionLocal()
    vm = s.get(Ci, owners["acc-a1"])
    vm.attrs = json.dumps({**json.loads(vm.attrs), "sophos": {"health": "bad"}, "agents": {"hsoc": {}}, "zabbix": {"level": "crit"}})
    phys = Ci(type="opex_item", name="PQ-OPEX", source_kind="opex", source_key="pq-opex", status="active", attrs="{}")
    s.add(phys)
    s.commit()
    pid = phys.id
    try:
        url = f"/api/ci/{owners['acc-a1']}"
        assert {"sophos", "agents", "zabbix"} <= set(by_role("auditor").get(url).json()["attrs"])
        admin.put("/api/admin/roles", json={"cells": {"auditor": {"security": "none"}, "engineer": {"inventory": "none"}}})
        c = by_role("auditor")
        for attrs in (c.get(url).json()["attrs"], next(i for i in c.get("/api/ci?type=vm").json()["items"] if i["name"] == "acc-a1")["attrs"]):
            assert attrs["vcpu"] == 2 and "zabbix" in attrs and not {"sophos", "agents"} & set(attrs)
        _account("pq-cap", "engineer", spend="viewer")                  # capacity without Kiểm kê: VM card yes, the rest of the registry no
        assert by_role("cap").get(url).status_code == 200 and by_role("cap").get(f"/api/ci/{pid}").status_code == 403
    finally:
        s.delete(s.get(Ci, pid))
        s.commit()
        s.close()


def test_source_status_lists_only_sources_of_open_areas():
    from app import source_status
    from app.access.routes import FAMILY_AREA
    assert set(FAMILY_AREA) == set(source_status.FAMILIES)
    items = [{"family": f} for f in FAMILY_AREA]
    u = User(username="x", access_scope="full", app_role="finance")
    assert {i["family"] for i in source_status.visible(items, u)} == {"virtualization", "hardware", "itsm", "monitoring"}
    u.app_role = "engineer"
    assert source_status.visible(items, u) == items


def test_xcheck_decision_needs_inventory_edit_or_owner_admin(by_role):
    from app.correlation.models import XcheckFinding
    s = SessionLocal()
    s.add(XcheckFinding(code="PQ-1", rule="S04", level="warn", title="t", subject_kind="serial", subject="S1", state="open", first_seen=dt.datetime.utcnow(), last_seen=dt.datetime.utcnow()))
    s.commit()
    try:
        _account("pq-flag", "engineer", owner_admin=True)
        go = lambda who, act: by_role(who).post("/api/correlation/findings/PQ-1", json={"action": act}).status_code  # noqa: E731
        assert [go("engineer", "resolve"), go("auditor", "resolve"), go("operator", "resolve"), go("flag", "reopen")] == [403, 403, 200, 200]
    finally:
        s.query(XcheckFinding).filter_by(code="PQ-1").delete()
        s.commit()
        s.close()


# ---------------------------------------------------------------- money (D9) and saved reports
def test_costs_need_the_spend_role(by_role):
    s = SessionLocal()
    s.add(LicenseEntitlement(product="pq-prod", metric="core", quantity=10, unit_price_minor=5_000_000, currency="VND"))
    s.commit()
    _account("pq-paid", "engineer", spend="viewer")
    try:
        row = lambda who: next(e for e in by_role(who).get("/api/licensing/entitlements").json()["items"] if e["product"] == "pq-prod")  # noqa: E731
        assert row("paid")["unitPriceMinor"] == 5_000_000 and not row("paid").get("priceHidden")
        for role in ("engineer", "auditor", "finance"):    # finance without a Chi phí role is no exception
            assert (row(role)["unitPrice"], row(role)["unitPriceMinor"], row(role)["priceHidden"]) == (None, None, True)
        assert row("operator")["unitPriceMinor"] == 5_000_000                  # "Thao tác" on License types the prices in
        assert by_role("paid").get("/api/showback").json()["basis"]
        assert by_role("operator").get("/api/showback").json().get("basis") is None
    finally:
        s.query(LicenseEntitlement).filter_by(product="pq-prod").delete()
        s.commit()
        s.close()


def test_saved_reports_follow_the_matrix(by_role):
    s = SessionLocal()
    rows = {}
    for key, kind, scope, eid, name in (("cap", "capacity", "general", "capacity-pdf", "ICO_Capacity_a.pdf"), ("old", "capacity", "general", None, "ICO_Capacity_b.pdf"),
                                         ("audit", "compliance", "admin", "evidence-pdf", "ICO_ISO_c.pdf"), ("both", "owners", "general", "systems-vm-pdf", "ICO_R_d.pdf"),
                                         ("gone", "owners", "general", "no-such-export", "ICO_R_e.pdf")):
        r = ReportArchive(kind=kind, scope=scope, export_id=eid, title=key, filename=name, size_bytes=4, sha256="0" * 64, content=b"%PDF", created_by="someone")
        s.add(r)
        s.flush()
        rows[key] = r.id
    s.commit()
    try:
        got = {}
        for role in ROLES:
            c = by_role(role)
            ids = {i["id"] for i in c.get("/api/report-archive").json()["items"]}
            got[role] = {k for k, i in rows.items() if i in ids}
            for k, i in rows.items():                      # the list and the file agree
                assert (c.get(f"/api/report-archive/{i}/file").status_code == 200) == (k in got[role]), (role, k)
        assert got == {"operator": {"cap", "old", "both"}, "engineer": {"cap", "old", "both"},
                       "auditor": set(rows) - {"gone"}, "finance": set()}
    finally:
        s.query(ReportArchive).filter(ReportArchive.id.in_(rows.values())).delete(synchronize_session=False)
        s.commit()
        s.close()


# ---------------------------------------------------------------- editing the matrix, giving a role
def test_matrix_edit_applies_at_once_and_is_audited(by_role, admin):  # noqa: F811
    c = by_role("engineer")
    assert c.get("/api/racks").status_code == 200
    page = admin.get("/api/admin/roles").json()
    assert page["cells"] == page["defaults"] == access.DEFAULTS
    r = admin.put("/api/admin/roles", json={"cells": {"engineer": {"dcim": "none", "backup": "edit"}}, "expect": page["cells"]})
    assert r.status_code == 200 and r.json()["cells"]["engineer"]["dcim"] == "none"
    assert c.get("/api/racks").status_code == 403          # the session that was already open
    assert c.get("/api/auth/me").json()["areas"]["backup"] == "edit"
    stale = admin.put("/api/admin/roles", json={"cells": {}, "expect": page["cells"]})
    assert stale.status_code == 409 and admin.get("/api/admin/roles").json()["cells"]["engineer"]["dcim"] == "none"
    s = SessionLocal()
    log = s.query(AuditLog).filter_by(action="auth.roles.matrix").order_by(AuditLog.id.desc()).first()
    assert json.loads(log.detail)["changed"] == {"engineer.backup": ["view", "edit"], "engineer.dcim": ["view", "none"]}
    assert s.query(RolePermission).count() == 2            # only what differs from the defaults
    s.close()
    assert admin.put("/api/admin/roles", json={"cells": {}}).json()["cells"] == access.DEFAULTS


@pytest.mark.parametrize("cells", [{"admin": {"dcim": "none"}}, {"engineer": {"settings": "edit"}}, {"engineer": {"home": "none"}},
                                   {"auditor": {"audit": "edit"}}, {"engineer": {"dcim": "all"}}, [], {"engineer": "edit"}, None])
def test_matrix_refuses_locked_or_unknown_cells(by_role, admin, cells):  # noqa: F811
    assert admin.put("/api/admin/roles", json={"cells": cells}).status_code == 422
    assert admin.get("/api/admin/roles").json()["cells"] == access.DEFAULTS


def test_give_a_role(by_role, admin):  # noqa: F811
    s = SessionLocal()
    uid = {u.username: u.id for u in s.query(User)}
    url = lambda name: f"/api/admin/users/{uid[name]}/app-role"  # noqa: E731
    assert by_role("operator").put(url("pq-old"), json={"role": "operator"}).status_code == 403
    assert admin.put(url("pq-old"), json={"role": "finance"}).status_code == 200
    assert by_role("old").get("/api/ci").status_code == 403
    assert admin.put(url("pq-old"), json={"role": "admin"}).status_code == 422
    assert admin.put(url("admin"), json={"role": "finance"}).status_code == 409
    s.query(User).filter_by(username="pq-old").update({"app_role_source": "entra"})
    s.commit()
    s.close()
    assert admin.put(url("pq-old"), json={"role": "engineer"}).status_code == 409


# ---------------------------------------------------------------- Entra app roles
LISTS = {"operator": ["ICO.Ops"], "engineer": [], "auditor": ["ICO.Audit"], "finance": ["ICO.Fin"]}


@pytest.mark.parametrize("role, source, token, want", [
    ("engineer", None, ["ICO.Ops"], ("operator", "entra")),
    ("engineer", None, ["ICO.Fin", "ICO.Ops"], ("operator", "entra")),          # several: first of the list
    ("operator", "entra", [], ("finance", None)),                               # withdrawn: never wider than before
    ("auditor", "ui", [], ("auditor", "ui")),                                   # set in ICO: kept
    ("auditor", "ui", ["ICO.Fin"], ("finance", "entra")),
    ("engineer", None, ["Other"], ("engineer", None)),
])
def test_entra_role(role, source, token, want):
    u = User(username="x", app_role=role, app_role_source=source)
    access.apply_entra_role(u, LISTS, token)
    assert (u.app_role, u.app_role_source) == want


def test_entra_role_counts_as_allowed_in(app_, entra, monkeypatch):  # noqa: F811
    from fastapi.testclient import TestClient
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "entra_allowed_roles", "ICO.Users")
    monkeypatch.setattr(get_settings(), "entra_auditor_roles", "ICO.Audit")
    c = TestClient(app_)
    entra.claims["roles"] = ["ICO.Audit"]
    r = _finish(c, _start(c, entra))
    assert "login_error" not in r.headers["location"], _error(r)
    assert c.get("/api/auth/me").json()["role"] == "auditor"
    entra.claims["roles"] = ["Nobody"]
    assert _error(_finish(TestClient(app_), _start(c, entra)))


def test_inbox_opens_for_a_role_without_owners(by_role):
    s = SessionLocal()
    s.add(RolePermission(role="finance", area="owners", level="none"))
    s.commit()
    try:
        r = by_role("finance").get("/api/inbox")
        assert r.status_code == 200 and "system" not in r.json()["sources"]
    finally:
        s.query(RolePermission).delete()
        s.commit()
        s.close()


def test_systems_report_leaves_out_backup_without_the_right(by_role, monkeypatch):
    from app.owners import inventory
    seen = []
    real = inventory.build
    monkeypatch.setattr(inventory, "build", lambda *a, **k: seen.append(real(*a, **k)) or seen[-1])
    for role in ("finance", "engineer"):
        for path in ("/api/systems/report.pdf", "/api/systems/report.xlsx"):
            assert by_role(role).get(path).status_code == 200
    assert [d["backupHidden"] for d in seen] == [True, True, False, False]
    for d in seen[:2]:
        assert not any(v["backup"] for x in d["systems"] for v in x["vms"]) and d["totals"]["unprotected"] == d["totals"]["failing"] == 0
