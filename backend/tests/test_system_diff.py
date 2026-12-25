"""inventory.build(compare=...) — VM membership of each system against the previous owner review period."""
import datetime as dt
import json

import pytest

from app.models import User
from app.cmdb.models import Ci
from app.owners import inventory, review
from app.owners.models import ReviewCampaign, ReviewItem, System, SystemMember
from test_cmdb import db  # noqa: F401  (fixture)

T0 = dt.datetime(2026, 1, 5, 2, 0)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from app import data_access
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: ([], [], []))
    monkeypatch.setattr(review, "_backup_states", lambda db: None)
    monkeypatch.setattr(review, "today_vn", lambda now=None: dt.date(2026, 7, 8))


def _sys(db, code, owner="o@corp.example"):  # noqa: F811
    s = System(code=code, name=code, name_norm=code.lower(), owner_email=owner)
    db.add(s)
    db.flush()
    return s.id


def _ci(db, name, status="active"):  # noqa: F811
    c = Ci(type="vm", name=name, source_kind="vcenter", source_key=f"u-{name}", status=status, first_seen=T0, last_seen=T0,
           attrs=json.dumps({"vcenterKey": "vc1"}))
    db.add(c)
    db.flush()
    return c.id


def _member(db, ci, sid):  # noqa: F811
    db.add(SystemMember(ci_id=ci, system_id=sid, source="manual", assigned_at=T0))


def _camp(db, label, opened=T0, parent=None, batched=False):  # noqa: F811
    c = ReviewCampaign(period_label=label, opened_at=opened, due_at=dt.date(2026, 2, 1), batched=batched, parent_id=parent)
    db.add(c)
    db.flush()
    return c.id


def _item(db, camp, ci, name, sid, **sig):  # noqa: F811
    db.add(ReviewItem(campaign_id=camp, ci_id=ci, vm_name=name, vcenter_key="vc1", system_id=sid,
                      signals=json.dumps({"vcpu": 2, "ramGB": 8, "diskProvGB": 100, "poweredOn": True, **sig})))


def _world(db):  # noqa: F811
    s1, s2 = _sys(db, "S1"), _sys(db, "S2")
    a, b, c = (_ci(db, n) for n in "abc")
    d = _ci(db, "d", "retired")
    h1 = _camp(db, "2026-H1")
    for ci, n, sid in ((a, "a", s1), (b, "b", s1), (d, "d", s1)):
        _item(db, h1, ci, n, sid)
    _member(db, b, s1)
    _member(db, c, s1)
    _member(db, a, s2)
    db.commit()
    return {"s1": s1, "s2": s2, "a": a, "b": b, "c": c, "d": d, "h1": h1}


def _by(res):
    return {s["code"]: s for s in res["systems"]}


def test_added_removed_moved_retired_and_totals_unchanged(db):  # noqa: F811
    w = _world(db)
    plain = inventory.build(db)
    res = inventory.build(db, compare=True)
    assert res["baseline"]["label"] == "2026-H1" and res["baseline"]["id"] == w["h1"]
    assert res["totals"] == plain["totals"] and res["totals"]["vms"] == 3
    s1, s2 = _by(res)["S1"], _by(res)["S2"]
    assert s1["added"] == [w["c"]] and s1["baselineMissing"] is False
    assert {v["vm"]: v.get("diff") for v in s1["vms"]} == {"b": None, "c": "new"}
    assert [(r["name"], r["reason"], r["vcpu"], r["ramGB"], r["diskProvGB"], r["poweredOn"]) for r in s1["removed"]] == [
        ("a", "moved", 2, 8, 100, True), ("d", "retired", 2, 8, 100, True)]
    assert s1["diffTotals"] == {"added": 1, "removed": 2} and len(s1["vms"]) == 2
    # a moved to S2: the baseline is complete and S2 had no item → its only VM is new, moved in from S1
    assert s2["baselineMissing"] is False and s2["added"] == [w["a"]] and s2["removed"] == []
    assert s2["vms"][0]["diff"] == "newMoved"


def test_moved_in_between_two_systems_of_the_baseline(db):  # noqa: F811
    w = _world(db)
    _item(db, w["h1"], w["c"], "c", w["s2"])         # S2 had c; now S1 has c and S2 has a
    db.commit()
    res = _by(inventory.build(db, compare=True))
    assert res["S2"]["vms"][0]["diff"] == "newMoved"      # a was in S1's baseline
    assert res["S1"]["vms"][1]["diff"] == "newMoved"      # c was in S2's baseline
    assert [r["name"] for r in res["S2"]["removed"]] == ["c"] and res["S2"]["removed"][0]["reason"] == "moved"


def test_current_period_is_skipped_and_dry_run_counts(db, monkeypatch):  # noqa: F811
    w = _world(db)
    monkeypatch.setattr(review, "today_vn", lambda now=None: dt.date(2026, 7, 8))
    h2 = _camp(db, "2026-H2", opened=dt.datetime(2026, 7, 7))      # just opened: items = current members
    for ci, n in ((w["b"], "b"), (w["c"], "c")):
        _item(db, h2, ci, n, w["s1"])
    db.commit()
    assert inventory.build(db, compare=True)["baseline"]["label"] == "2026-H1"
    monkeypatch.setattr(review, "today_vn", lambda now=None: dt.date(2027, 1, 8))
    assert inventory.build(db, compare=True)["baseline"]["label"] == "2026-H2"


def test_batched_period_children_and_missing_system(db):  # noqa: F811
    s1, s2 = _sys(db, "S1"), _sys(db, "S2")
    a, b, c = _ci(db, "a"), _ci(db, "b"), _ci(db, "c")
    p = _camp(db, "2026-H1", batched=True)
    ch, x = _camp(db, "2026-H1/1", parent=p), _camp(db, "2026-H1/x", parent=p)
    _item(db, ch, a, "a", s1)
    _item(db, x, b, "b", s1)
    for ci, sid in ((a, s1), (c, s1), (b, s2)):
        _member(db, ci, sid)
    db.commit()
    res = _by(inventory.build(db, compare=True))
    assert res["S1"]["added"] == [c] and [r["name"] for r in res["S1"]["removed"]] == ["b"]   # b in /x, now S2
    assert res["S1"]["removed"][0]["reason"] == "moved"
    assert res["S2"]["baselineMissing"] is True and res["S2"]["added"] == [] and "diff" not in res["S2"]["vms"][0]


def test_owner_scope_hides_removed_of_other_systems(db):  # noqa: F811
    w = _world(db)
    s3 = _sys(db, "S3", owner="other@corp.example")
    _item(db, w["h1"], _ci(db, "z"), "z", s3)
    db.commit()
    res = inventory.build(db, compare=True, owner="o@corp.example")
    assert [s["code"] for s in res["systems"]] == ["S1", "S2"]
    assert "z" not in [r["name"] for s in res["systems"] for r in s["removed"]]
    assert [r["name"] for r in _by(inventory.build(db, compare=True))["S3"]["removed"]] == ["z"]


def test_item_without_ci_matches_by_name(db):  # noqa: F811
    s1 = _sys(db, "S1")
    b, c = _ci(db, "B"), _ci(db, "c")
    h1 = _camp(db, "2026-H1")
    _item(db, h1, None, "b", s1)           # CI was deleted since; the VM (renamed case only) is still a member
    _item(db, h1, None, "gone", s1)
    _member(db, b, s1)
    _member(db, c, s1)
    db.commit()
    s = _by(inventory.build(db, compare=True))["S1"]
    assert s["added"] == [c] and [(r["name"], r["reason"], r["ciId"]) for r in s["removed"]] == [("gone", None, None)]


def test_no_campaign_and_compare_off_keep_old_output(db):  # noqa: F811
    _sys(db, "S1")
    db.commit()
    res = inventory.build(db, compare=True)
    assert res["baseline"] is None and "added" not in res["systems"][0] and "removed" not in res["systems"][0]
    old = inventory.build(db)
    assert "baseline" not in old and "diffTotals" not in old["systems"][0]
    assert inventory.build(db, compare=False) == old


def test_compare_by_label(db):  # noqa: F811
    w = _world(db)
    h0 = _camp(db, "2025-H2", opened=dt.datetime(2025, 7, 7))
    _item(db, h0, w["c"], "c", w["s1"])
    db.commit()
    assert inventory.build(db, compare=True)["baseline"]["label"] == "2026-H1"
    res = inventory.build(db, compare="2025-H2")
    assert res["baseline"]["label"] == "2025-H2" and _by(res)["S1"]["added"] == [w["b"]]
    assert inventory.build(db, compare="1999-H1")["baseline"] is None


def _sheet(data, name):
    import io
    from openpyxl import load_workbook
    return load_workbook(io.BytesIO(data))[name]


def test_excel_marks_new_and_removed_rows(db):  # noqa: F811
    from app import excel_systems
    _world(db)
    ws = _sheet(excel_systems.build_xlsx(inventory.build(db, compare=True)), "VM theo hệ thống")
    head = [c.value for c in ws[4]]
    assert head[-1] == "So với 2026-H1"
    rows = {(r[0].value, r[3].value): r for r in ws.iter_rows(min_row=5) if r[3].value}
    assert rows[("S1", "c")][16].value == "Mới" and rows[("S1", "c")][3].font.bold and rows[("S1", "c")][3].fill.fgColor.rgb != "00000000"
    assert rows[("S1", "b")][16].value is None and not rows[("S1", "b")][3].font.strike
    assert rows[("S1", "a")][16].value == "Đã bỏ — chuyển hệ thống khác" and rows[("S1", "a")][3].font.strike and rows[("S1", "a")][4].value is None
    assert rows[("S1", "d")][16].value == "Đã bỏ — đã xoá" and rows[("S1", "d")][4].value is None and rows[("S1", "d")][7].value == "—"
    assert rows[("S1", "d")][10].value == 2 and rows[("S1", "d")][11].value == 8
    tot = _sheet(excel_systems.build_xlsx(inventory.build(db, compare=True)), "Tổng hợp")
    th = [c.value for c in tot[4]]
    assert th[-3:] == ["+ Mới", "− Đã bỏ", "Ghi chú so sánh"]
    by = {r[0].value: r for r in tot.iter_rows(min_row=5) if r[0].value}
    assert (by["S1"][17].value, by["S1"][18].value) == (1, 2) and by["S2"][17].value == 1


def test_excel_without_baseline_is_unchanged_plus_note(db):  # noqa: F811
    from app import excel_systems
    _sys(db, "S1")
    db.commit()
    off = _sheet(excel_systems.build_xlsx(inventory.build(db)), "VM theo hệ thống")
    assert off.max_column == 16
    res = inventory.build(db, compare=True)
    ws = _sheet(excel_systems.build_xlsx(res), "Tổng hợp")
    assert "Chưa có kỳ rà soát trước để so" in ws["A2"].value and ws.max_column == 17


def test_report_route_compare_param(db, monkeypatch):  # noqa: F811
    from fastapi import HTTPException
    from app.routers import owners as r
    seen = []
    monkeypatch.setattr(inventory, "build", lambda db, osc=None, **kw: seen.append(kw.get("compare")) or {
        "baseline": {"id": 1, "label": "x", "openedAt": ""}, "systems": [], "unowned": None, "scope": "", "totals": {"systems": 0, "vms": 0, "on": 0, "vcpu": 0, "ramGB": 0, "diskGB": 0}})
    call = lambda c: r.report_xlsx(c, None, User(username="u"), db)  # noqa: E731
    call(None), call("0"), call("2026-H1")
    assert seen == [True, None, "2026-H1"]
    assert call("") and seen[-1] is True        # empty = not given
    monkeypatch.setattr(inventory, "build", lambda db, osc=None, **kw: {"baseline": None})
    with pytest.raises(HTTPException) as e:
        call("Kỳ 1")                            # any label is passed through; an unknown one is a 404
    assert e.value.status_code == 404


def test_custom_label_in_current_period_is_not_the_baseline(db):  # noqa: F811
    _world(db)
    _camp(db, "DOT2-2026", opened=dt.datetime(2026, 7, 7))
    db.commit()
    assert inventory.build(db, compare=True)["baseline"]["label"] == "2026-H1"


def test_new_system_after_complete_baseline_vs_open_batched(db):  # noqa: F811
    s9 = _sys(db, "S9")
    a = _ci(db, "a")
    _member(db, a, s9)
    p = _camp(db, "2026-H1", batched=True)
    _item(db, _camp(db, "2026-H1/1", parent=p), _ci(db, "z"), "z", _sys(db, "S8"))
    db.commit()
    assert _by(inventory.build(db, compare=True))["S9"]["baselineMissing"] is True
    db.get(ReviewCampaign, p).status = "closed"
    db.commit()
    s = _by(inventory.build(db, compare=True))["S9"]
    assert s["baselineMissing"] is False and s["vms"][0]["diff"] == "new"


def test_new_moved_from_system_outside_owner_scope(db):  # noqa: F811
    s1, s3 = _sys(db, "S1"), _sys(db, "S3", owner="other@corp.example")
    a = _ci(db, "a")
    _item(db, _camp(db, "2026-H1"), a, "a", s3)
    _item(db, db.query(ReviewCampaign).first().id, _ci(db, "q"), "q", s1)
    _member(db, a, s1)
    db.commit()
    for kw in ({}, {"owner": "o@corp.example"}):
        assert _by(inventory.build(db, compare=True, **kw))["S1"]["vms"][0]["diff"] == "newMoved"


def test_empty_batched_newer_period_is_skipped(db):  # noqa: F811
    w = _world(db)
    _camp(db, "2026-H2", opened=dt.datetime(2026, 6, 1), batched=True)
    db.commit()
    assert w and inventory.build(db, compare=True)["baseline"]["label"] == "2026-H1"


def test_route_unknown_label_is_404(db):  # noqa: F811
    from fastapi import HTTPException
    from app.routers import owners as r
    with pytest.raises(HTTPException) as e:
        r.report_xlsx("1999-H1", None, User(username="u"), db)
    assert e.value.status_code == 404


def test_removed_rows_get_ip(db, monkeypatch):  # noqa: F811
    from app import vm_ip
    _world(db)
    monkeypatch.setattr(vm_ip, "index", lambda db: {("vc1", "a"): "10.0.0.5"})
    s1 = _by(inventory.build(db, compare=True))["S1"]
    assert {r["name"]: r["ip"] for r in s1["removed"]} == {"a": "10.0.0.5", "d": None}
