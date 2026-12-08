"""Hoàn tác lần nhập Opex / Capex (X-2): xoá mục chưa ai đụng, giữ mục đã đụng kèm lý do."""
import datetime as dt

from app.database import SessionLocal
from app.spend.models import (BudgetPlanLine, CapexItem, CapexProject, DocBundle, DocLink, OpexAttachment, OpexItem,
                              SpendFile, SpendNotifyChannel, SpendReminderLog)

from test_spend_import import Y, _post, _xlsx
from test_spend_opex import _login, _opex, admin, app_  # noqa: F401  (fixtures)

HEAD = ["Loại", "Dịch vụ", "NCC", "Từ ngày", "Đến ngày", "Giá trị trước VAT", "Thuế suất"]
THREE = [HEAD,
         ["Bảo hành máy chủ", "Dịch vụ A", "Dell Việt Nam", f"01/01/{Y}", f"31/12/{Y}", 100_000_000, 10],
         ["Bảo hành máy chủ", "Dịch vụ B", "FPT IS", f"01/02/{Y}", f"31/01/{Y + 1}", 200_000_000, 10],
         ["Bảo hành máy chủ", "Dịch vụ C", "Cisco", f"01/03/{Y}", f"28/02/{Y + 1}", 300_000_000, 10]]
CAPEX = [["Tên dự án", "Năm tài chính", "Trạng thái", "Loại chi phí", "Hạng mục", "Nhà cung cấp", "SL", "Thành tiền", "VAT",
          "Ngày bắt đầu bảo hành", "Số năm bảo hành"],
         ["Mở rộng cụm PROD", Y, "Đã duyệt", "Bảo hành máy chủ", "4 máy chủ R760", "Dell Việt Nam", 4, 2_000_000_000, 10,
          f"15/06/{Y}", 3]]


def _import(c, rows, kind="opex"):
    r = _post(c, f"/api/spend/import/commit?kind={kind}", _xlsx(rows, title_rows=0))
    assert r.status_code == 200, r.text
    return r.json()


def _undo(c, batch):
    return c.post("/api/spend/import/undo", json={"batch": batch})


def _count(model, **kw):
    db = SessionLocal()
    try:
        return db.query(model).filter_by(**kw).count()
    finally:
        db.close()


def test_undo_deletes_untouched_keeps_edited_and_is_idempotent(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, THREE)
    batch, codes = out["batch"], out["created"]
    assert len(batch) == 16 and len(codes) == 3
    lst = ed.get("/api/spend/import/batches").json()["batches"]
    assert [(b["kind"], b["count"], len(b["codes"])) for b in lst] == [("opex", 3, 3)]
    assert ed.post(f"/api/spend/opex/{codes[1]}/stop", json={"reason": "đổi nhà cung cấp"}).status_code == 200
    r = _undo(ed, batch).json()
    assert sorted(r["deleted"]) == sorted([codes[0], codes[2]])
    assert [k["code"] for k in r["kept"]] == [codes[1]] and "sửa" in r["kept"][0]["reason"]
    assert _count(OpexItem, import_batch=batch) == 1
    assert _undo(ed, batch).json() == {"deleted": [], "kept": [{"code": codes[1], "reason": r["kept"][0]["reason"]}]}
    assert _undo(ed, "0" * 16).json() == {"deleted": [], "kept": []}


def test_undo_is_limited_to_the_importer_and_24_hours(app_, admin):
    ed, other, viewer = _login(app_, "editor1"), _login(app_, "approver1"), _login(app_, "viewer1")
    batch = _import(ed, THREE)["batch"]
    assert _undo(viewer, batch).status_code == 403 and viewer.get("/api/spend/import/batches").status_code == 403
    assert other.get("/api/spend/import/batches").json()["batches"] == []
    assert _undo(other, batch).json() == {"deleted": [], "kept": []}
    db = SessionLocal()
    db.query(OpexItem).filter_by(import_batch=batch).update({"created_at": dt.datetime.utcnow() - dt.timedelta(hours=25)})
    db.commit()
    db.close()
    assert _undo(ed, batch).json() == {"deleted": [], "kept": []}
    assert ed.get("/api/spend/import/batches").json()["batches"] == []
    assert _count(OpexItem, import_batch=batch) == 3


def test_undo_gives_the_predecessor_back_its_status(app_, admin):
    ed = _login(app_, "editor1")
    old = ed.post("/api/spend/opex", json=_opex(title="Bảo hành Dell R750", vendorName="Dell Việt Nam",
                                                startDate=f"{Y - 1}-07-01", endDate=f"{Y}-06-30")).json()
    assert old["status"] == "active", old
    out = _import(ed, [HEAD, ["Bảo hành máy chủ", "Bảo hành Dell R750", "Dell Việt Nam", f"01/07/{Y}", f"30/06/{Y + 1}", 500_000_000, 10]])
    db = SessionLocal()
    assert db.query(OpexItem).filter_by(code=old["code"]).one().status == "renewed"
    db.close()
    r = _undo(ed, out["batch"]).json()
    assert r["deleted"] == out["created"] and r["kept"] == []
    db = SessionLocal()
    o = db.query(OpexItem).filter_by(code=old["code"]).one()
    assert (o.status, o.row_version) == ("active", 3)       # create 1 -> renewed 2 -> given back 3
    db.close()


def test_undo_capex_removes_generated_opex_unless_one_was_touched(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, CAPEX, "capex")
    db = SessionLocal()
    p = db.query(CapexProject).filter_by(code=out["created"][0]).one()
    gen = db.query(OpexItem).filter_by(capex_project_id=p.id).one()
    gen_code, pid = gen.code, p.id
    assert p.import_batch == out["batch"] and gen.import_batch is None
    db.close()
    assert ed.get("/api/spend/import/batches").json()["batches"][0]["kind"] == "capex"
    assert ed.post(f"/api/spend/opex/{gen_code}/stop", json={"reason": "hủy"}).status_code == 200
    r = _undo(ed, out["batch"]).json()
    assert r["deleted"] == [] and r["kept"][0]["code"] == out["created"][0] and "Opex" in r["kept"][0]["reason"]
    db = SessionLocal()
    assert db.get(CapexProject, pid).row_version == 1                 # the failed attempt left no version bump
    db.query(OpexItem).filter_by(code=gen_code).delete()
    db.commit()
    db.close()
    assert _undo(ed, out["batch"]).json() == {"deleted": out["created"], "kept": []}
    assert _count(CapexProject, id=pid) == 0 and _count(CapexItem, project_id=pid) == 0


def test_undo_keeps_opex_with_document_links(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, THREE)
    db = SessionLocal()
    f = SpendFile(storage_key="k-undo", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    b = DocBundle(code="HSCT-2026-0900", title="x", file_id=f.id, page_count=1, created_by="t")
    db.add(b)
    db.flush()
    keep = db.query(OpexItem).filter_by(code=out["created"][0]).one()
    db.add(DocLink(bundle_id=b.id, opex_id=keep.id, created_by="t"))
    db.commit()
    kid = keep.id
    db.close()
    r = _undo(ed, out["batch"]).json()
    assert len(r["deleted"]) == 2 and [k["code"] for k in r["kept"]] == [out["created"][0]]
    assert "hồ sơ chứng từ" in r["kept"][0]["reason"] and _count(DocLink, opex_id=kid) == 1
    db = SessionLocal()                   # the shared _wipe() does not know the bundle tables
    for model in (DocLink, DocBundle, SpendFile):
        db.query(model).delete()
    db.commit()
    db.close()


def _file(db, key):
    f = SpendFile(storage_key=key, sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    return f


def _drop_files(*models):
    db = SessionLocal()
    for model in models:
        db.query(model).delete()
    db.commit()
    db.close()


def test_undo_keeps_opex_and_capex_with_attachments(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, THREE)
    db = SessionLocal()
    keep = db.query(OpexItem).filter_by(code=out["created"][0]).one()
    db.add(OpexAttachment(opex_id=keep.id, file_id=_file(db, "k-att-1").id))
    db.commit()
    db.close()
    r = _undo(ed, out["batch"]).json()
    assert len(r["deleted"]) == 2 and [k["code"] for k in r["kept"]] == [out["created"][0]]
    assert "file đính kèm" in r["kept"][0]["reason"]
    assert _count(SpendFile, storage_key="k-att-1") == 1 and _count(OpexAttachment) == 1   # rolled back: file row + blob stay
    _drop_files(OpexAttachment, SpendFile)

    cp = _import(ed, CAPEX, "capex")
    db = SessionLocal()
    p = db.query(CapexProject).filter_by(code=cp["created"][0]).one()
    gen = db.query(OpexItem).filter_by(capex_project_id=p.id).one()
    db.add(OpexAttachment(opex_id=gen.id, file_id=_file(db, "k-att-2").id))
    db.commit()
    pid = p.id
    db.close()
    r = _undo(ed, cp["batch"]).json()
    assert r["deleted"] == [] and "file đính kèm" in r["kept"][0]["reason"]
    assert _count(CapexProject, id=pid) == 1 and _count(SpendFile, storage_key="k-att-2") == 1
    _drop_files(OpexAttachment, SpendFile)


def test_undo_chain_in_batch_gives_kept_predecessor_a_date_status(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, [HEAD,
                       ["Bảo hành máy chủ", "Bảo hành Dell R750", "Dell Việt Nam", f"01/01/{Y}", f"31/12/{Y}", 100_000_000, 10],
                       ["Bảo hành máy chủ", "Bảo hành Dell R750", "Dell Việt Nam", f"01/01/{Y + 1}", f"31/12/{Y + 1}", 110_000_000, 10]])
    db = SessionLocal()
    first = db.query(OpexItem).filter_by(import_batch=out["batch"], start_date=dt.date(Y, 1, 1)).one()
    assert first.status == "renewed"
    f = _file(db, "k-chain")
    b = DocBundle(code="HSCT-2026-0901", title="x", file_id=f.id, page_count=1, created_by="t")
    db.add(b)
    db.flush()
    db.add(DocLink(bundle_id=b.id, opex_id=first.id, created_by="t"))
    db.commit()
    fid = first.id
    db.close()
    r = _undo(ed, out["batch"])
    assert r.status_code == 200, r.text
    r = r.json()
    assert len(r["deleted"]) == 1 and [k["code"] for k in r["kept"]] == [first.code]
    db = SessionLocal()
    o = db.get(OpexItem, fid)
    assert o.status == "active" and o.row_version == 2          # created renewed at 1, given back 2
    db.close()
    _drop_files(DocLink, DocBundle, SpendFile)


def test_undo_keeps_reminded_and_restores_planned_predecessor(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, THREE)
    db = SessionLocal()
    ch = SpendNotifyChannel(kind="email", name="e", include_owner=True, created_by="t", updated_by="t")
    db.add(ch)
    db.flush()
    keep = db.query(OpexItem).filter_by(code=out["created"][0]).one()
    db.add(SpendReminderLog(opex_id=keep.id, end_date=keep.end_date, threshold_days=30, channel_id=ch.id, status="sent"))
    db.commit()
    db.close()
    r = _undo(ed, out["batch"]).json()
    assert len(r["deleted"]) == 2 and [k["code"] for k in r["kept"]] == [out["created"][0]] and "nhắc hạn" in r["kept"][0]["reason"]
    db = SessionLocal()
    db.query(SpendReminderLog).delete()
    db.query(SpendNotifyChannel).delete()
    db.commit()
    db.close()

    old = ed.post("/api/spend/opex", json=_opex(title="Bảo hành Dell R650", vendorName="Dell Việt Nam", status="planned",
                                                startDate=f"{Y + 1}-01-01", endDate=f"{Y + 1}-06-30")).json()
    assert old["status"] == "planned", old
    out = _import(ed, [HEAD, ["Bảo hành máy chủ", "Bảo hành Dell R650", "Dell Việt Nam", f"01/07/{Y + 1}", f"31/12/{Y + 1}", 5_000_000, 10]])
    assert _undo(ed, out["batch"]).json()["deleted"] == out["created"]
    db = SessionLocal()
    assert db.query(OpexItem).filter_by(code=old["code"]).one().status == "planned"
    db.close()


def test_undone_opex_does_not_break_the_next_year_plan(app_, admin):
    """Plan lines point at an Opex by id (soft reference): after undo a refresh drops an untouched line, flags an edited one."""
    ed = _login(app_, "editor1")
    y = Y + 1
    out = _import(ed, [HEAD, ["Bảo hành máy chủ", "Dịch vụ Q1", "Dell Việt Nam", f"01/02/{y}", f"31/01/{y + 1}", 50_000_000, 10],
                       ["Bảo hành máy chủ", "Dịch vụ Q2", "FPT IS", f"01/03/{y}", f"28/02/{y + 1}", 60_000_000, 10]])
    plan = ed.post("/api/spend/plans", json={"fiscalYear": y}).json()
    lines = {l["title"]: l for l in plan["lines"]}
    assert {"Dịch vụ Q1", "Dịch vụ Q2"} <= set(lines)
    edited = ed.put(f"/api/spend/plans/{plan['id']}/lines/{lines['Dịch vụ Q2']['id']}", json={"amountNet": 70_000_000}).json()
    assert sorted(_undo(ed, out["batch"]).json()["deleted"]) == sorted(out["created"])
    plan = ed.post(f"/api/spend/plans/{plan['id']}/refresh").json()
    by = {l["title"]: l for l in plan["lines"]}
    assert "Dịch vụ Q1" not in by and by["Dịch vụ Q2"]["stale"] is True and edited["rowVersion"] >= 1
    assert plan["summary"]["total"] >= 0
    db = SessionLocal()
    db.query(BudgetPlanLine).delete()
    db.commit()
    db.close()


def test_undo_capex_keeps_project_when_generated_opex_was_edited_in_bulk(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, CAPEX, "capex")
    db = SessionLocal()
    g = db.query(OpexItem).filter(OpexItem.capex_project_id.isnot(None)).one()
    code, ver = g.code, g.row_version
    db.close()
    r = ed.post("/api/spend/opex/bulk", json={"items": [{"code": code, "rowVersion": ver}], "set": {"ownerEmail": "b@corp.example"}})
    assert r.status_code == 200, r.text
    r = _undo(ed, out["batch"]).json()
    assert r["deleted"] == [] and r["kept"][0]["reason"] == "Khoản Opex sinh ra đã được sửa — giữ lại."
    assert _count(CapexProject, code=out["created"][0]) == 1


def test_undo_keeps_opex_with_pending_reminder(app_, admin):
    ed = _login(app_, "editor1")
    out = _import(ed, THREE)
    db = SessionLocal()
    ch = SpendNotifyChannel(kind="email", name="e", include_owner=True, created_by="t", updated_by="t")
    db.add(ch)
    db.flush()
    keep = db.query(OpexItem).filter_by(code=out["created"][0]).one()
    db.add(SpendReminderLog(opex_id=keep.id, end_date=keep.end_date, threshold_days=30, channel_id=ch.id, status="pending"))
    db.commit()
    db.close()
    r = _undo(ed, out["batch"]).json()
    assert len(r["deleted"]) == 2 and [k["code"] for k in r["kept"]] == [out["created"][0]] and "nhắc hạn" in r["kept"][0]["reason"]
    db = SessionLocal()
    db.query(SpendReminderLog).delete()
    db.query(SpendNotifyChannel).delete()
    db.commit()
    db.close()


def test_recent_batches_groups_in_sql_with_three_sample_codes(app_, admin):
    ed = _login(app_, "editor1")
    four = THREE + [["Bảo hành máy chủ", "Dịch vụ D", "HPE", f"01/04/{Y}", f"31/03/{Y + 1}", 400_000_000, 10]]
    first = _import(ed, four)
    second = _import(ed, CAPEX, "capex")
    lst = ed.get("/api/spend/import/batches").json()["batches"]
    by = {b["batch"]: b for b in lst}
    assert set(by[first["batch"]]) == {"batch", "kind", "at", "count", "codes"}
    assert (by[first["batch"]]["kind"], by[first["batch"]]["count"]) == ("opex", 4)
    assert by[first["batch"]]["codes"] == sorted(first["created"])[:3]
    assert (by[second["batch"]]["kind"], by[second["batch"]]["count"], by[second["batch"]]["codes"]) == ("capex", 1, second["created"])
