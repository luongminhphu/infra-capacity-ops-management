from datetime import datetime, timedelta

from app.licensing import vsphere as v

NOW = datetime(2026, 12, 14)


def lic(kid="esx.a:AAAAA", total=64, used=48, exp=None, ev=False, unit="core", ed="esx.enterprisePlus"):
    return {"keyId": kid, "keyTail": kid[-5:], "name": "n", "editionKey": ed, "costUnit": unit,
            "total": total, "used": used, "expiresAt": exp, "eval": ev}


def iso(days):
    return (NOW + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_linked_mode_one_row():
    k = v.merge_keys({"a": [lic()], "b": [lic()]})
    assert len(k) == 1 and k[0]["used"] == 48 and k[0]["linked"] and k[0]["vcenters"] == ["a", "b"]


def test_not_linked_sums_used_and_crit():
    k = v.merge_keys({"a": [lic(used=40)], "b": [lic(used=30)]})[0]
    assert k["used"] == 70 and k["total"] == 64 and "2 nhóm" in k["note"]
    assert v.key_level(k, 0, NOW)[0] == "crit"
    # a + b linked (100, 60) next to standalone c (100, 30): 90 used, not 150
    k = v.merge_keys({"a": [lic(total=100, used=60)], "b": [lic(total=100, used=60)], "c": [lic(total=100, used=30)]})[0]
    assert k["used"] == 90 and v.key_level(k, 0, NOW)[0] == "ok"


def test_levels():
    assert v.key_level({"total": 0, "used": 4, "eval": True}, 0, NOW)[0] == "ok"
    assert v.key_level({"total": 0, "used": 4, "eval": True}, 2, NOW)[0] == "bad"
    assert v.key_level({"total": 8, "used": 1, "expiresAt": iso(20)}, 0, NOW)[0] == "bad"
    assert v.key_level({"total": 8, "used": 1, "expiresAt": iso(60)}, 0, NOW)[0] == "warn"
    assert v.key_level({"total": 8, "used": 1, "expiresAt": iso(-1)}, 0, NOW)[0] == "crit"
    assert v.key_level({"total": 8, "used": 0, "expiresAt": iso(-1)}, 0, NOW)[0] == "warn"   # leftover, not in use
    assert v.merge_keys({"a": [lic(total=0)]})[0]["free"] is None


def test_unlicensed_hosts():
    hosts = [{"vcenterKey": "a", "host": h, "cluster": "c", "connected": True} for h in ("h1", "h2", "h3")]
    hosts += [{"vcenterKey": "b", "host": "x", "cluster": "c", "connected": True},
              {"vcenterKey": "c", "host": "y", "cluster": "c", "connected": True}]
    lics = {"a": [lic(), lic("eval:eval", 0, 1, ev=True, ed="eval")], "b": [lic()], "c": []}
    asg = {"a": [{"entityId": "1", "entityName": "h1", "kind": "host", "keyId": "esx.a:AAAAA"},
                 {"entityId": "2", "entityName": "h2", "kind": "host", "keyId": "eval:eval"}],
           "b": [{"entityId": "9", "entityName": "vc", "kind": "vcenter", "keyId": "esx.a:AAAAA"}]}
    r = v.unlicensed_hosts(lics, asg, hosts, {"a", "b"})
    assert {(h["host"], h["reason"]) for h in r["hosts"]} == {("h2", "Đang dùng thử"), ("h3", "Chưa gán license")}
    assert r["noHostAssignments"] == ["b"] and r["unread"] == ["c"]


def test_reconcile():
    keys = v.merge_keys({"a": [lic(total=128, unit="core"), lic("esx.b:BBBBB", 10, 1, unit="cpuPackage"),
                               lic("esx.d:DDDDD", 6, 1, unit="cpuPackage:16core"), lic("esx.c:CCCCC", 5, 1, unit="vm"), lic("eval:0", 0, 1, ev=True, ed="esx.eval")]})
    r = v.reconcile(keys, {"core": 96, "cpuPackage": None})
    assert r["core"]["diff"] == 32 and r["core"]["level"] == "warn"
    assert r["cpuPackage"]["vcenterUnits"] == 16 and r["cpuPackage"]["level"] is None
    assert r["notCompared"] == ["esx.c:CCCCC"]
    assert v.reconcile(keys, {"core": 128, "cpuPackage": 16})["core"]["level"] == "ok"
    assert v.reconcile(keys, {"core": 96}, complete=False)["core"]["level"] is None
    # a vCenter in scope not read yet: no "Lệch" against the declared 512
    r = v.report({"vc1": []}, {}, [], set(), {"core": 512, "cpuPackage": None}, NOW)
    assert r["reconcile"]["core"]["level"] is None and r["level"] == "ok"


def test_idle_and_report():
    lics = {"a": [lic(used=0), lic("esx.b:BBBBB", 8, 0, exp=iso(-1)), lic("eval:0", 0, 0, ev=True, ed="eval")]}
    assert [k["keyId"] for k in v.idle_keys(v.merge_keys(lics))] == ["esx.a:AAAAA", "esx.b:BBBBB"]
    r = v.report(lics, {}, [], {"a"}, {"core": None, "cpuPackage": None}, NOW)
    assert r["level"] == "warn" and [k["keyId"] for k in r["idle"]] == ["esx.a:AAAAA", "esx.b:BBBBB"]


def test_host_count_per_vcenter_same_moid():
    lics = {"a": [lic(used=2)], "b": [lic(used=2)]}
    asg = {vc: [{"entityId": "host-21", "entityName": f"{vc}1", "kind": "host", "keyId": "esx.a:AAAAA"},
                {"entityId": "host-22", "entityName": f"{vc}2", "kind": "host", "keyId": "esx.a:AAAAA"}] for vc in ("a", "b")}
    assert v.report(lics, asg, [], {"a", "b"}, {}, NOW)["keys"][0]["hostCount"] == 4


def test_assignment_key_not_in_list_is_not_licensed():
    """A host whose assignment key is eval-shaped or missing from the key list is not counted as licensed (Gate 2 v2 F1)."""
    hosts = [{"vcenterKey": "a", "host": h, "cluster": "c", "connected": True} for h in ("h1", "h2", "h3")]
    lics = {"a": [lic(), lic("eval:eval", 0, 1, ev=True, ed="eval")]}
    asg = {"a": [{"entityId": "1", "entityName": "h1", "kind": "host", "keyId": "esx.a:AAAAA"},
                 {"entityId": "2", "entityName": "h2", "kind": "host", "keyId": ":eval"},
                 {"entityId": "3", "entityName": "h3", "kind": "host", "keyId": "esx.z:ZZZZZ"}]}
    r = v.unlicensed_hosts(lics, asg, hosts, {"a"})
    assert {(h["host"], h["reason"]) for h in r["hosts"]} == {("h2", "Đang dùng thử"), ("h3", "License không có trong danh sách key")}
