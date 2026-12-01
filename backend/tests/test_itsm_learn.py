"""ITSM learning foundation (L-01): grid(), header detection without the dictionary, unknown labels with data, label map by template."""
import hashlib
import json

import pytest
from sqlalchemy import func

from app.database import SessionLocal
from app.itsm import process
from app.itsm import learn
from app.itsm.models import ItsmLabelEvidence, ItsmLabelMap, ItsmLabelProposal, ItsmRequest, ItsmRequestLine
from app.itsm.parse import grid, parse_html
from test_spend_opex import admin, app_, editor  # noqa: F401,F811  (fixtures)

TWO_TIER = """<table><tr><th colspan="2">Cấu hình</th><th rowspan="2">Tên VM</th></tr><tr><th>vCPU</th><th>RAM (TB)</th></tr>
<tr><td>4</td><td>0,5</td><td>a-01</td></tr></table>"""
ALL_UNKNOWN = """<table><tr><th>Máy</th><th>Xử lý</th><th>Nhớ</th><th>Lưu trữ</th></tr><tr><td>a</td><td>4</td><td>32</td><td>32</td></tr></table>"""
UNKNOWN_DATA = """<table><tr><th>Tên VM</th><th>vCPU</th><th>RAM</th><th>Dung tích</th></tr><tr><td>b-01</td><td>4</td><td>8</td><td>100</td></tr></table>"""
ODD = """<table><tr><th>Máy chủ ảo</th><th>Số nhân</th><th>RAM</th></tr><tr><td>x-01</td><td>4</td><td>16</td></tr></table>"""


def test_grid_two_tier_header_with_units():
    [t] = grid("<table><tr><th>Nhóm</th><th>Nhóm</th><th>Tên VM</th></tr>"
               "<tr><th>vCPU</th><th>RAM (TB)</th><th>Tên VM</th></tr><tr><td>4</td><td>0,5</td><td>a-01</td></tr></table>")
    assert t["orientation"] == "horizontal"
    assert t["head"] == ["vCPU", "RAM (TB)", "Tên VM"] and t["group"] == ["Nhóm", "Nhóm", ""]
    assert t["units"] == [None, "TB", None] and t["fields"] == ["vcpu", "ram_gb", "vm_name"]
    assert t["rows"] == [["4", "0,5", "a-01"]]
    assert parse_html("<table><tr><th>Nhóm</th><th>Nhóm</th><th>Tên VM</th></tr><tr><th>vCPU</th><th>RAM (TB)</th><th>Tên VM</th></tr>"
                      "<tr><td>4</td><td>0,5</td><td>a-01</td></tr></table>")["lines"][0]["ram_gb"] == 512


def test_grid_orientations():
    [v] = grid("<table><tr><td>vCPU</td><td>8</td></tr><tr><td>RAM</td><td>32</td></tr></table>")
    assert v["orientation"] == "vertical" and v["head"] == [] and v["fields"] == ["vcpu", "ram_gb"]
    [a] = grid("<table><tr><th>Thông số</th><th>As-is</th><th>To-be</th></tr><tr><td>vCPU</td><td>8</td><td>16</td></tr></table>")
    assert a["orientation"] == "asis" and a["fields"] == ["vcpu"] and a["rows"] == [["vCPU", "8", "16"]]


def test_header_of_unknown_labels_is_found_without_the_dictionary():
    [t] = grid(ALL_UNKNOWN)
    assert t["orientation"] == "horizontal" and t["head"] == ["Máy", "Xử lý", "Nhớ", "Lưu trữ"] and t["fields"] == [None] * 4
    r = parse_html(ALL_UNKNOWN)
    assert r["unknownLabels"] == ["Máy", "Xử lý", "Nhớ", "Lưu trữ"] and r["lines"] == [] and r["unknownData"] is True


def test_unknown_label_with_data_caps_confidence():
    r = parse_html(UNKNOWN_DATA)
    assert r["unknownLabels"] == ["Dung tích"] and r["unknownData"] is True
    assert r["lines"][0]["vcpu"] == 4 and r["confidence"] == 0.69       # would be 0.8 (vCPU + RAM, no disk column) without the cap
    assert parse_html(UNKNOWN_DATA, {"dung tich": "disk_gb"})["confidence"] == 1.0
    ok = parse_html("<table><tr><th>Tên VM</th><th>vCPU</th><th>RAM</th><th>Ghi chú</th></tr><tr><td>c</td><td>4</td><td>8</td><td>tạm</td></tr></table>")
    assert ok["unknownData"] is False


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()
    for m in (ItsmLabelEvidence, ItsmLabelProposal, ItsmRequestLine, ItsmRequest, ItsmLabelMap):
        s.query(m).delete()
    s.commit()
    yield s
    for m in (ItsmLabelEvidence, ItsmLabelProposal, ItsmRequestLine, ItsmRequest, ItsmLabelMap):
        s.query(m).delete()
    s.commit()
    s.close()


def _req(db, n, body, template="T1"):
    r = ItsmRequest(source_key="sdp-t", req_id=str(n), template=template, subject=f"Y {n}", description=body)
    db.add(r)
    db.commit()
    return r


def test_labels_template_beats_global_and_proposed_is_not_applied(db):
    db.add_all([ItsmLabelMap(label_norm="so nhan", field="vcpu"),                                    # global (defaults: approved / manual / '')
                ItsmLabelMap(label_norm="so nhan", field="ram_gb", template="T1"),                   # same label, other template: allowed
                ItsmLabelMap(label_norm="may chu ao", field="vm_name", template="T1", status="proposed", source="learned", evidence=3)])
    db.commit()
    assert process.labels(db, "T1") == {"so nhan": "ram_gb"}
    assert process.labels(db, "T2") == {"so nhan": "vcpu"} and process.labels(db) == {"so nhan": "vcpu"}
    r = _req(db, 1, ODD, "T2")
    process.process(db, allow_ai=False)
    db.expire_all()
    assert r.parse_status == "parsed"                                          # vCPU + RAM read (0.8); proposed "Máy chủ ảo" not applied
    assert json.loads(r.unknown_labels) == ["Máy chủ ảo"]
    assert db.query(ItsmRequestLine).filter_by(request_id=r.id).one().vcpu == 4        # global "so nhan" → vcpu for T2


def test_review_stores_hash_and_api_labels_audit(db, admin):
    r = _req(db, 2, ODD)
    process.process(db, allow_ai=False)
    admin.post(f"/api/itsm/requests/{r.id}/review", json={"action": "approve", "lines": [{"vm_name": "x-01", "vcpu": 4, "ram_gb": 16}]})
    db.expire_all()
    assert db.get(ItsmRequest, r.id).reviewed_hash == hashlib.sha256(ODD.encode()).hexdigest()
    out = admin.post("/api/itsm/labels", json={"label": "Số nhân", "field": "vcpu", "template": "T1"}).json()
    assert out["template"] == "T1" and out["label"] == "so nhan"
    assert admin.post("/api/itsm/labels", json={"label": "Số nhân", "field": "ram_gb"}).status_code == 200      # global, same label
    ids = [x["id"] for x in admin.get("/api/itsm/labels").json()["custom"]]
    assert len(ids) == 2 and admin.delete(f"/api/itsm/labels/{ids[0]}").json()["ok"]
    from app.models import AuditLog
    acts = [a.action for a in db.query(AuditLog).filter(AuditLog.action.like("itsm.label.%"))]
    assert sorted(acts) == ["itsm.label.add", "itsm.label.add", "itsm.label.delete"]


# ---------------------------------------------------------------- L-02: evidence, proposals, decisions
def _body(head, rows):
    return ("<table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>")


STORAGE = ["Tên VM", "vCPU", "RAM", "Dung lượng lưu trữ"]


def _ev(head, rows, reviewed):
    html = _body(head, rows)
    return learn.evidence(grid(html), reviewed, parse_html(html)["lines"])


def _lines(*disks, vcpu=4, ram=8):
    return [{"vm_name": f"v-{i}", "vcpu": vcpu, "ram_gb": ram, "disk_gb": d} for i, d in enumerate(disks)]


def test_evidence_rules():
    rows = [["v-0", "4", "8", "100"], ["v-1", "4", "8", "200"]]
    assert _ev(STORAGE, rows, _lines(100, 200)) == [("dung luong luu tru", "disk_gb", True)]
    # 32 sits in the known RAM column and in the unknown one: the reader already has ram right → nothing to learn
    assert _ev(["Tên VM", "vCPU", "RAM", "Lạ"], [["a", "4", "32", "32"], ["b", "4", "16", "16"]],
              [{"vm_name": "a", "vcpu": 4, "ram_gb": 32}, {"vm_name": "b", "vcpu": 4, "ram_gb": 16}]) == []
    # a column of "1": same value on every row proves nothing
    assert _ev(["Tên VM", "RAM", "Hệ số"], [["a", "8", "1"], ["b", "8", "1"]], [{"vm_name": "a", "ram_gb": 8, "vcpu": 1}, {"vm_name": "b", "ram_gb": 8, "vcpu": 1}]) == []
    assert _ev(STORAGE, rows, _lines(100, 200, 300)) == []                    # the person added a row: rows no longer line up
    assert _ev(STORAGE, rows, _lines(100, 250)) == [("dung luong luu tru", "disk_gb", False)]      # one row differs: counter-evidence
    # disks already read (OS disk) + the person's total: the unknown column is an additional disk
    got = _ev(["Tên VM", "vCPU", "RAM", "Disk OS", "Ổ lạ"], [["a", "4", "8", "50", "100"], ["b", "4", "8", "50", "200"]],
              [{"vm_name": "a", "vcpu": 4, "ram_gb": 8, "disk_gb": 150}, {"vm_name": "b", "vcpu": 4, "ram_gb": 8, "disk_gb": 250}])
    assert got == [("o la", "disk_extra", True)]


def _review(admin, db, n, rows, disks, head=STORAGE, template="T1"):
    r = _req(db, n, _body(head, rows), template)
    process.process(db, allow_ai=False)
    assert admin.post(f"/api/itsm/requests/{r.id}/review", json={"action": "approve", "lines": _lines(*disks)}).status_code == 200
    return r


def _three(admin, db, start=1):
    return [_review(admin, db, start + i, [["v-0", "4", "8", str(100 + i)], ["v-1", "4", "8", str(200 + i)]], [100 + i, 200 + i])
            for i in range(3)]


def test_three_requests_make_one_learned_proposal_and_review_again_does_not_add_up(admin, db):
    reqs = _three(admin, db)
    learn.refresh(db)                                          # the sync round does this, not /review
    [p] = db.query(ItsmLabelProposal).all()
    assert (p.label_norm, p.field, p.reason, p.score, p.requests, p.status) == ("dung luong luu tru", "disk_gb", "learned", 3.0, 3, "pending")
    assert [e["values"] for e in json.loads(p.examples)] == [["100", "200"], ["101", "201"], ["102", "202"]]
    got = admin.get("/api/itsm/label-proposals").json()["proposals"]
    assert len(got) == 1 and got[0]["label"] == "Dung lượng lưu trữ" and got[0]["requests"] == 3
    admin.post(f"/api/itsm/requests/{reqs[0].id}/review", json={"action": "approve", "lines": _lines(100, 200)})     # same request again
    learn.refresh(db)
    assert db.query(ItsmLabelEvidence).count() == 3 and db.query(ItsmLabelProposal).one().score == 3.0
    db.expire_all()


def test_one_counter_evidence_blocks_the_proposal(admin, db):
    _review(admin, db, 9, [["v-0", "4", "8", "100"], ["v-1", "4", "8", "200"]], [100, 999])       # the person typed another value
    _three(admin, db, 10)
    assert db.query(ItsmLabelProposal).filter_by(reason="learned").count() == 0


def test_two_requests_are_not_enough(admin, db):
    _three(admin, db)
    db.query(ItsmLabelEvidence).filter_by(request_id=db.query(ItsmRequest.id).first()[0]).delete()
    db.commit()
    learn.refresh(db)
    assert db.query(ItsmLabelProposal).filter_by(reason="learned").count() == 0


def _proposals(db):
    return {(p.label_norm, p.field): p.reason for p in db.query(ItsmLabelProposal)}


def test_value_type_and_similar_suggestions(db):
    ip = [["a-0", "4", "8", f"10.0.0.{i}"] for i in range(1, 4)]
    _req(db, 1, _body(["Tên VM", "vCPU", "RAM", "Mạng A"], ip))
    _req(db, 2, _body(["Tên VM", "vCPU", "RAM", "Dải B"], [["a", "4", "8", "10.0.1.0/24"], ["b", "4", "8", "10.0.2.0/24"]]))
    _req(db, 3, _body(["Tên VM", "vCPU", "RAM", "IP Adress"], [["a", "4", "8", "x"]]))
    _req(db, 4, _body(["Tên VM", "vCPU", "RAM", "Kích cỡ X"], [["a", "4", "8", "16 GB"]]))          # a size, RAM or disk unknown: no guess
    process.process(db, allow_ai=False)
    learn.refresh(db)
    assert _proposals(db) == {("mang a", "ip"): "value_type", ("dai b", "subnet"): "value_type", ("ip adress", "ip"): "similar"}
    p = db.query(ItsmLabelProposal).filter_by(label_norm="ip adress").one()
    assert p.score == 0.95 and p.requests == 1 and p.label == "IP Adress"
    assert json.loads(db.query(ItsmLabelProposal).filter_by(label_norm="mang a").one().examples)[0]["values"] == ["10.0.0.1", "10.0.0.2", "10.0.0.3"]


def test_decide_approves_and_rereads_only_related_requests(admin, db):
    body = _body(["Tên VM", "vCPU", "RAM", "Mạng A"], [["a-0", "4", "8", "10.0.0.5"], ["a-1", "4", "8", "10.0.0.6"]])
    r1, r2 = _req(db, 1, body), _req(db, 2, body)
    other = _req(db, 3, _body(["Tên VM", "vCPU", "RAM"], [["z", "4", "8"]]))
    ai = _req(db, 4, _body(["Tên VM", "Mạng A", "Ghi chú"], [["q", "10.0.0.9", "x"]]))
    process.process(db, allow_ai=False)
    ai.parse_status = "review"
    db.query(ItsmRequestLine).filter_by(request_id=ai.id).delete()
    db.add(ItsmRequestLine(request_id=ai.id, line_no=1, vm_name="q", vcpu=2, ram_gb=4, raw='{"source": "ai"}'))
    db.commit()
    assert [r.parse_status for r in (r1, r2, other)] == ["review", "review", "parsed"]
    learn.refresh(db)
    [pid] = [p.id for p in db.query(ItsmLabelProposal).filter_by(label_norm="mang a")]
    from app.models import AuditLog
    last = db.query(func.coalesce(func.max(AuditLog.id), 0)).scalar()
    out = admin.post("/api/itsm/label-proposals/decide", json={"items": [{"id": pid, "action": "approve"}]}).json()
    assert out["decided"] == {"approve": 1, "reject": 0, "ignore": 0} and out["reparsed"] == {"requests": 3, "changed": 2}
    db.expire_all()
    m = db.query(ItsmLabelMap).filter_by(label_norm="mang a").one()
    assert (m.field, m.status, m.source, m.template, m.evidence) == ("ip", "approved", "suggested", "", 3)
    assert [r.parse_status for r in (r1, r2, other)] == ["parsed", "parsed", "parsed"]
    assert sorted(x.ip for x in db.query(ItsmRequestLine).filter_by(request_id=r1.id)) == ["10.0.0.5", "10.0.0.6"]
    [al] = db.query(ItsmRequestLine).filter_by(request_id=ai.id).all()
    assert json.loads(al.raw) == {"source": "ai"} and al.vcpu == 2                    # the AI lines survive a reading below 0,7
    assert db.query(ItsmLabelProposal).get(pid).status == "approved"
    assert sorted(a.action for a in db.query(AuditLog).filter(AuditLog.id > last)) == ["itsm.label.proposal.approve", "itsm.reparse"]


def test_decide_ignore_reject_and_admin_only(admin, editor, db):
    _req(db, 1, _body(["Tên VM", "vCPU", "RAM", "Mạng A"], [["a", "4", "8", "10.0.0.5"]]))
    _req(db, 2, _body(["Tên VM", "vCPU", "RAM", "Dải B"], [["a", "4", "8", "10.0.1.0/24"]]))
    process.process(db, allow_ai=False)
    learn.refresh(db)
    ids = {p.label_norm: p.id for p in db.query(ItsmLabelProposal)}
    assert editor.get("/api/itsm/label-proposals").status_code == 403
    assert editor.post("/api/itsm/label-proposals/decide", json={"items": [{"id": ids["mang a"], "action": "approve"}]}).status_code == 403
    out = admin.post("/api/itsm/label-proposals/decide", json={"items": [{"id": ids["mang a"], "action": "ignore"}, {"id": ids["dai b"], "action": "reject"}]}).json()
    assert out["decided"] == {"approve": 0, "reject": 1, "ignore": 1}
    db.expire_all()
    assert db.query(ItsmLabelMap).filter_by(label_norm="mang a").one().field == "ignore"
    assert db.query(ItsmLabelMap).filter_by(label_norm="dai b").count() == 0
    learn.refresh(db)
    assert {p.status for p in db.query(ItsmLabelProposal)} == {"ignored", "rejected"}        # decided labels are not proposed again


# ---------------------------------------------------------------- L-03: evaluate + parser-stats
HEAD3 = ["Tên VM", "vCPU", "RAM"]


def _case(row, expected, template="T1", edited=False):
    return {"template": template, "html": _body(HEAD3, [row]), "expected": [expected], "edited": edited}


def test_score_precision_recall_by_field_and_template():
    from app.itsm import evaluate
    r = evaluate.score([
        _case(["a", "4", "8"], {"vm_name": "a", "vcpu": 4, "ram_gb": 8, "qty": 1}),
        _case(["b", "4", "8"], {"vm_name": "b", "vcpu": 4, "ram_gb": 16, "qty": 1}, edited=True),                  # RAM wrong
        _case(["c", "2", "8"], {"vm_name": "c", "ram_gb": 8, "disk_gb": 100, "qty": 1}, template="T2", edited=True),  # vCPU not in key, disk missing
    ])
    f = r["fields"]
    assert (f["vm_name"]["tp"], f["vm_name"]["precision"], f["vm_name"]["recall"]) == (3, 1.0, 1.0)
    assert (f["vcpu"]["tp"], f["vcpu"]["fp"], f["vcpu"]["precision"], f["vcpu"]["recall"]) == (2, 1, 0.667, 1.0)
    assert (f["ram_gb"]["tp"], f["ram_gb"]["fp"], f["ram_gb"]["fn"], f["ram_gb"]["precision"], f["ram_gb"]["recall"]) == (2, 1, 1, 0.667, 0.667)   # wrong value = fp + fn
    assert (f["disk_gb"]["fn"], f["disk_gb"]["precision"], f["disk_gb"]["recall"]) == (1, None, 0.0)
    assert r["cases"] == 3 and r["exactPct"] == 33.3
    assert (r["unchanged"]["cases"], r["unchanged"]["exactPct"]) == (1, 100.0)
    assert (r["edited"]["cases"], r["edited"]["exactPct"]) == (2, 0.0)
    assert [(t["template"], t["cases"], t["exactPct"]) for t in r["byTemplate"]] == [("T1", 2, 50.0), ("T2", 1, 0.0)]


def _reviewed(db, n, row, lines, template="T1", body=None):
    body = body or _body(HEAD3, [row])
    r = _req(db, n, body, template)
    r.parse_status, r.reviewed_hash = "parsed", hashlib.sha256(body.encode()).hexdigest()
    r.reviewed_at = __import__("datetime").datetime.utcnow()
    for i, ln in enumerate(lines, 1):
        db.add(ItsmRequestLine(request_id=r.id, line_no=i, qty=1, **ln))
    db.commit()
    return r


def test_cases_skip_changed_body_and_different_line_count(db):
    from app.itsm import evaluate
    _reviewed(db, 1, ["a", "4", "8"], [{"vm_name": "a", "vcpu": 4, "ram_gb": 8}])                                    # kept, unedited
    _reviewed(db, 2, ["b", "4", "8"], [{"vm_name": "b", "vcpu": 4, "ram_gb": 16}])                                   # kept, edited
    changed = _reviewed(db, 3, ["c", "4", "8"], [{"vm_name": "c", "vcpu": 4, "ram_gb": 8}])
    changed.description += "<p>sửa sau</p>"                                                                          # body changed after approval
    _reviewed(db, 4, ["d", "4", "8"], [{"vm_name": "d", "vcpu": 4}, {"vm_name": "e", "vcpu": 2}])                    # person added a row
    _reviewed(db, 5, ["f", "4", "8"], [{"vm_name": "f"}], body="<p>không có bảng</p>")                               # no table
    db.commit()
    got = evaluate.cases(db)
    assert sorted(c["expected"][0]["vm_name"] for c in got["cases"]) == ["a", "b"] and got["skipped"] == 2
    assert {c["expected"][0]["vm_name"]: c["edited"] for c in got["cases"]} == {"a": False, "b": True}


def test_parser_stats_api(admin, editor, db):
    from app.itsm import evaluate
    _reviewed(db, 1, ["a", "4", "8"], [{"vm_name": "a", "vcpu": 4, "ram_gb": 8}])
    _reviewed(db, 2, ["b", "4", "8"], [{"vm_name": "b", "vcpu": 4, "ram_gb": 16}])
    u = _req(db, 3, UNKNOWN_DATA)
    u2 = _req(db, 4, UNKNOWN_DATA)
    u.parse_status, u.unknown_labels = "parsed", json.dumps(["Dung tích"])
    u2.parse_status, u2.unknown_labels = "review", json.dumps(["Dung tích", "Máy"])
    db.add(ItsmLabelProposal(label_norm="x", label="X", field="disk_gb", reason="similar", requests=1))
    db.commit()
    evaluate.invalidate()
    assert editor.get("/api/itsm/parser-stats").status_code == 403
    d = admin.get("/api/itsm/parser-stats").json()
    assert (d["total"], d["parsed"], d["review"], d["failed"]) == (4, 3, 1, 0)
    assert d["autoPct"] == 75.0 and d["parsedWithUnknown"] == 1 and d["proposalsPending"] == 1
    assert d["editRate"] == 0.5 and d["topUnknown"] == [{"label": "Dung tích", "requests": 2}, {"label": "Máy", "requests": 1}]
    e = d["eval"]
    assert (e["cases"], e["skipped"], e["exactPct"]) == (2, 0, 50.0)
    assert e["fields"]["ram_gb"]["recall"] == 0.5 and e["unchanged"]["cases"] == 1 and e["edited"]["cases"] == 1 and d["computedAt"]
    db.query(ItsmRequest).filter_by(req_id="4").delete()
    db.commit()
    assert admin.get("/api/itsm/parser-stats").json()["total"] == 4          # cached
    evaluate.invalidate()
    assert admin.get("/api/itsm/parser-stats").json()["total"] == 3


def test_parser_version_keeps_ai_lines_and_does_not_call_ai_again(db, monkeypatch):
    from app.models import AppSetting
    calls = []
    monkeypatch.setattr(process, "_ai", lambda *a, **k: calls.append(1))
    r = _req(db, 1, "<p>cần 2 VM, 4 vCPU</p>")
    process.process(db, allow_ai=False)
    r.parse_status = "review"
    db.add(ItsmRequestLine(request_id=r.id, line_no=1, vm_name="q", vcpu=2, ram_gb=4, raw='{"source": "ai"}'))
    db.merge(AppSetting(key="itsm.parser_version", value="2"))               # a release ago: every undecided request is read again once
    db.commit()
    process.process(db, allow_ai=True)
    db.expire_all()
    assert calls == [] and r.parse_status == "review"
    [ln] = db.query(ItsmRequestLine).filter_by(request_id=r.id).all()
    assert json.loads(ln.raw) == {"source": "ai"} and ln.vcpu == 2


def test_label_longer_than_128_chars_is_one_key(admin, db):
    long = "Cột " + "x" * 200
    for n in (1, 2):
        _req(db, n, _body(["Tên VM", "vCPU", "RAM", long], [["a", "4", "8", "10.0.0.5"]]))
    process.process(db, allow_ai=False)
    learn.refresh(db)
    learn.refresh(db)
    assert {len(p.label_norm) for p in db.query(ItsmLabelProposal)} == {128} and db.query(ItsmLabelProposal).count() == 1


def test_rejected_pair_blocks_only_that_field(admin, db):
    _req(db, 1, _body(["Tên VM", "vCPU", "RAM", "Mạng A"], [["a", "4", "8", "10.0.0.5"]]))
    process.process(db, allow_ai=False)
    learn.refresh(db)
    db.query(ItsmLabelProposal).update({"status": "rejected"})
    db.add(ItsmLabelProposal(label_norm="mang a", label="Mạng A", field="subnet", reason="similar", score=0.9, requests=1))
    db.commit()
    learn.refresh(db)
    assert db.query(ItsmLabelProposal).filter_by(field="ip").one().status == "rejected"


def test_decide_validation_and_queue(admin, db):
    for n in range(1, 4):
        _req(db, n, _body(["Tên VM", "vCPU", "RAM", "Mạng A"], [["a", "4", "8", "10.0.0.5"]]))
    process.process(db, allow_ai=False)
    learn.refresh(db)
    pid = db.query(ItsmLabelProposal.id).filter_by(label_norm="mang a").scalar()
    post = lambda items: admin.post("/api/itsm/label-proposals/decide", json={"items": items})      # noqa: E731
    assert post([{"id": pid, "action": "approve", "field": ["ip"]}]).status_code == 422
    assert post([{"id": pid, "action": "approve", "field": "zzz"}]).status_code == 422
    assert post([{"id": pid, "action": "approve"}, {"id": pid, "action": "reject"}]).status_code == 422
    assert db.query(ItsmLabelProposal).get(pid).status == "pending"
    old = process.REPARSE_INLINE
    process.REPARSE_INLINE = 2                                              # 3 requests are over the inline limit
    try:
        out = post([{"id": pid, "action": "approve"}]).json()
        assert out["processed"] == [pid] and out["queued"] == 3
        db.expire_all()
        assert {r.parse_status for r in db.query(ItsmRequest)} == {None}      # the next sync round reads them
        assert post([{"id": pid, "action": "approve"}]).json()["processed"] == []       # someone else decided it already
    finally:
        process.REPARSE_INLINE = old
