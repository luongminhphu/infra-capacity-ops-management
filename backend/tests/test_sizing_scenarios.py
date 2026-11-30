"""Saved Sizing scenarios: private / shared visibility (IDOR), rights, optimistic lock, validated data (stored XSS)."""
import copy

from app.database import SessionLocal
from app.models import AuditLog, SizingScenario

from test_spend_opex import _login, _user, admin, app_  # noqa: F401  (fixtures)

BODY = {"name": "Dự án A", "shared": False, "data": {
    "vms": [{"id": "x1", "name": "WEB", "qty": 2, "vcpu": 4, "ramGB": 16, "diskGB": 100, "note": "", "evil": 1}],
    "params": {}, "profiles": [{"id": "p1", "name": "R760", "sockets": 2, "coresPerSocket": 16, "ramGB": 512}],
    "doc": {"customerName": "Khách <b>1</b>"}, "report": {"pick": "", "hosts": 0}}}
U = "/api/sizing/scenarios"


def _users(app_):
    for n in ("sza", "szb"):
        _user(n, "none")
    db = SessionLocal()
    db.query(SizingScenario).delete()
    db.commit()
    db.close()
    return _login(app_, "sza"), _login(app_, "szb")


def test_private_then_shared_visibility_and_rights(app_, admin):
    a, b = _users(app_)
    sid = a.post(U, json=BODY).json()["id"]
    assert b.get(U).json()["items"] == []
    assert [b.get(f"{U}/{sid}").status_code, b.put(f"{U}/{sid}", json={"rowVersion": 1}).status_code, b.delete(f"{U}/{sid}").status_code] == [404] * 3
    assert [x["id"] for x in admin.get(U).json()["items"]] == [sid]                   # admin sees the private one
    a.put(f"{U}/{sid}", json={"rowVersion": 1, "shared": True})
    row = b.get(U).json()["items"][0]
    assert (row["id"], row["mine"], row["owner"], row["vmCount"]) == (sid, False, "sza", 1) and "data" not in row
    assert b.get(f"{U}/{sid}").status_code == 200
    assert b.put(f"{U}/{sid}", json={"rowVersion": 2, "name": "x"}).status_code == 403
    assert b.delete(f"{U}/{sid}").status_code == 403
    r = admin.put(f"{U}/{sid}", json={"rowVersion": 2, "name": "Admin sửa"}).json()
    assert (r["owner"], r["updatedBy"], r["rowVersion"]) == ("sza", "admin", 3)
    assert a.delete(f"{U}/{sid}").status_code == 200
    acts = {x.action for x in SessionLocal().query(AuditLog).filter(AuditLog.action.like("sizing_scenario.%"))}
    assert acts == {"sizing_scenario.create", "sizing_scenario.update", "sizing_scenario.delete"}


def test_row_version_conflict_and_owner_not_from_body(app_):
    a, _ = _users(app_)
    sid = a.post(U, json={**BODY, "owner": "someone"}).json()["id"]
    assert a.put(f"{U}/{sid}", json={"rowVersion": 5, "name": "n"}).status_code == 409
    r = a.put(f"{U}/{sid}", json={"rowVersion": 1, "name": "n2", "owner": "szb"}).json()
    assert (r["owner"], r["name"], r["rowVersion"]) == ("sza", "n2", 2)


def test_data_is_rebuilt_from_models(app_):
    a, _ = _users(app_)
    body = copy.deepcopy(BODY)
    body["name"] = "<script>alert(1)</script>"
    body["data"]["vms"][0]["id"] = '"><img src=x>'
    body["data"]["report"]["logoOverride"] = "javascript:1"
    d = a.get(f"{U}/{a.post(U, json=body).json()['id']}").json()
    assert d["name"] == "<script>alert(1)</script>"
    assert set(d["data"]["vms"][0]) == {"name", "qty", "vcpu", "ramGB", "diskGB", "note"}
    assert "logoOverride" not in d["data"]["report"] and d["data"]["doc"]["customerName"] == "Khách <b>1</b>"


def test_limits(app_):
    a, _ = _users(app_)
    big = copy.deepcopy(BODY)
    big["data"]["report"]["hiddenFindings"] = ["x" * 1000] * 60
    big["data"]["report"]["note"] = "n" * 2000
    big["data"]["doc"]["outOfScope"] = "o" * 4000
    big["data"]["vms"] = [{"name": "v" * 255, "note": "n" * 1000}] * 4000
    r = a.post(U, json=big)
    assert r.status_code == 413 and "tối đa 1 MB" in r.json()["detail"]
    many = copy.deepcopy(BODY)
    many["data"]["vms"] = [{"name": "v"}] * 5001
    assert a.post(U, json=many).status_code == 422
    for k in ("vms", "params", "profiles"):
        miss = copy.deepcopy(BODY)
        del miss["data"][k]
        assert a.post(U, json=miss).status_code == 422


def test_long_imported_note_still_calculates(app_):  # noqa: F811
    c, _ = _users(app_)
    r = c.post("/api/sizing/calc", json={"vms": [{"name": "x" * 400, "qty": 1, "vcpu": 4, "ramGB": 16, "diskGB": 50, "note": "n" * 1500}],
                                         "profiles": [{"name": "2x16C", "sockets": 2, "coresPerSocket": 16, "ramGB": 512}]})
    assert r.status_code == 200


def test_saved_scenario_keeps_inputs_only_so_the_reasoning_is_recomputed_on_open(app_):
    a, _ = _users(app_)
    body = copy.deepcopy(BODY)
    body["data"]["report"] = {"pick": "2x16x512", "hosts": 7}
    sid = a.post(U, json=body).json()["id"]
    data = a.get(f"{U}/{sid}").json()["data"]
    assert set(data) == {"vms", "params", "profiles", "doc", "report"} and data["report"]["pick"] == "2x16x512" and data["report"]["hosts"] == 7
