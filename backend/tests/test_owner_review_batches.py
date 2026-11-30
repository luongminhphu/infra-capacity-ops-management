"""Owner review by batches (V-02): a batched parent has no items / e-mails; each batch is a child campaign built when it
is created, with its own due date, e-mails, reminders; closing the parent snapshots the VMs left over."""
import datetime as dt
import json

import pytest

from app.cmdb.models import Ci
from app.owners import review
from app.owners.models import ReviewCampaign, ReviewItem, ReviewNotice, System, SystemMember
from test_cmdb import db  # noqa: F401  (fixture)
from test_owner_review import NOW, world  # noqa: F401,F811  (fixtures + clock: 05/01/2027 09:00 VN)
from test_owner_review_flow import admin, app_, portal  # noqa: F401,F811  (fixtures)

D1, D2 = dt.date(2027, 1, 20), dt.date(2027, 2, 10)


def _a3(db, world):  # noqa: F811
    """A third system of owner A with one VM (a-3); returns the ids of SYS-0001..0004 and SYS-0006."""
    s = System(code="SYS-0006", name="Core 3", name_norm="core 3", owner_email="lead.a@corp.example")
    db.add(s)
    db.flush()
    c = Ci(type="vm", name="a-3", source_kind="vcenter", source_key="u-a-3", status="active", first_seen=NOW, last_seen=NOW,
           attrs=json.dumps({"vcenterKey": "vc1"}))
    db.add(c)
    db.flush()
    db.add(SystemMember(ci_id=c.id, system_id=s.id, source="manual", assigned_at=NOW))
    db.commit()
    return {**world["systems"], "SYS-0006": s.id}


def _notices(db, c, kind="open"):  # noqa: F811
    return sorted((n.recipient, n.vm_count) for n in db.query(ReviewNotice).filter_by(campaign_id=c.id, kind=kind))


def _parent(db):  # noqa: F811
    return review.open_campaign(db, dry_run=False, now=NOW, batched=True)


def test_parent_has_no_items_or_notices_and_batches_split_by_system(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    assert (p.period_label, p.batched, p.item_count) == ("2027-H1", True, 0)
    assert db.query(ReviewItem).count() == 0 and db.query(ReviewNotice).count() == 0
    assert review.campaign_ids(db, p) == []
    b1 = review.create_batch(db, p, [sy["SYS-0001"], sy["SYS-0002"]], D1, "admin", NOW)
    b2 = review.create_batch(db, p, [sy["SYS-0006"], sy["SYS-0003"]], D2, "admin", NOW)
    assert (b1.period_label, b2.period_label, b1.parent_id, b1.due_at, b1.dry_run) == ("2027-H1/1", "2027-H1/2", p.id, D1, False)
    assert review.campaign_ids(db, p) == [b1.id, b2.id] and review.campaign_ids(db, b1) == [b1.id]
    assert _notices(db, b1) == [("lead.a@corp.example", 4)]                                # a-1, a-2, <script>, a-api
    assert _notices(db, b2) == [("lead.a@corp.example", 1), ("lead.b@corp.example", 3)]    # a-3 | b-1, b-2, b-off
    assert (b1.item_count, b2.item_count) == (4, 4)
    assert all(i.decide_by_date == D2 for i in db.query(ReviewItem).filter_by(campaign_id=b2.id))
    assert db.query(ReviewNotice).filter_by(campaign_id=p.id).count() == 0
    assert db.query(ReviewCampaign).filter_by(parent_id=p.id).count() == 2
    with pytest.raises(ValueError, match="Kỳ theo đợt gửi theo từng đợt"):
        review.send_campaign(db, p, "admin")


def test_batch_validation(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    with pytest.raises(review.Conflict):                       # system already in batch 1
        review.create_batch(db, p, [sy["SYS-0001"], sy["SYS-0004"]], D1, "admin", NOW)
    assert db.query(ReviewCampaign).filter_by(parent_id=p.id).count() == 1          # rolled back, no half batch
    with pytest.raises(review.Invalid):                        # today + 7 days
        review.create_batch(db, p, [sy["SYS-0004"]], dt.date(2027, 1, 12), "admin", NOW)
    with pytest.raises(review.Invalid):                        # > 120 days
        review.create_batch(db, p, [sy["SYS-0004"]], dt.date(2027, 5, 6), "admin", NOW)
    review.create_batch(db, p, [sy["SYS-0004"]], dt.date(2027, 1, 13), "admin", NOW)    # exactly +8: allowed
    with pytest.raises(review.Invalid):                        # no owner
        review.create_batch(db, p, [sy["SYS-0005"]], D1, "admin", NOW)
    with pytest.raises(review.Conflict):                       # not a batched parent
        review.create_batch(db, review.open_campaign(db, "2026-X", now=NOW - dt.timedelta(days=200)), [sy["SYS-0003"]], D1, "admin", NOW)


def test_two_creates_with_the_same_number_give_one_conflict(db, world, monkeypatch):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    monkeypatch.setattr(review, "_next_batch_no", lambda db, parent: 1)          # the other admin computed n = 1 too
    with pytest.raises(review.Conflict, match="tải lại"):
        review.create_batch(db, p, [sy["SYS-0004"]], D1, "admin", NOW)
    assert [c.period_label for c in db.query(ReviewCampaign).filter_by(parent_id=p.id)] == ["2027-H1/1"]


def test_vm_moved_to_a_used_system_is_skipped(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    b1 = review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    a1 = db.query(Ci).filter_by(name="a-1").one()
    db.query(SystemMember).filter_by(ci_id=a1.id).update({"system_id": sy["SYS-0006"]})      # moved to SYS-0006 after batch 1
    db.commit()
    b2 = review.create_batch(db, p, [sy["SYS-0006"]], D2, "admin", NOW)
    assert [i.vm_name for i in db.query(ReviewItem).filter_by(campaign_id=b2.id)] == ["a-3"]
    assert b1.item_count == 3


def test_advance_uses_each_batch_due_date_and_never_closes_the_parent(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    b1 = review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    b2 = review.create_batch(db, p, [sy["SYS-0003"]], D2, "admin", NOW)
    review.advance(db, dt.datetime(2027, 1, 13, 2))                                  # 13/01 = D1 − 7
    assert _notices(db, b1, "reminder1") == [("lead.a@corp.example", 3)] and _notices(db, b2, "reminder1") == []
    review.advance(db, dt.datetime(2027, 3, 1, 2))                                   # far past the parent's due (26/01)
    db.expire_all()
    assert (db.get(ReviewCampaign, b1.id).status, db.get(ReviewCampaign, b2.id).status, db.get(ReviewCampaign, p.id).status) == \
        ("closed", "closed", "open")


def test_close_parent_snapshots_the_vms_left_over(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    b1 = review.create_batch(db, p, [sy["SYS-0001"], sy["SYS-0002"]], D1, "admin", NOW)
    b2 = review.create_batch(db, p, [sy["SYS-0006"], sy["SYS-0003"]], D2, "admin", NOW)
    with pytest.raises(review.Conflict, match="đang mở"):
        review.close_parent(db, p, "admin", NOW)
    review.advance(db, dt.datetime(2027, 3, 1, 2))
    review.close_parent(db, p, "admin", dt.datetime(2027, 3, 1, 3))
    db.expire_all()
    rest = db.query(ReviewCampaign).filter_by(period_label="2027-H1/x").one()
    assert (p.status, rest.status, rest.parent_id, rest.item_count) == ("closed", "closed", p.id, 5)
    left = {i.vm_name: i.owner_email for i in db.query(ReviewItem).filter_by(campaign_id=rest.id)}
    assert left == {"c-1": "lead.c@corp.example", "c-idle": "lead.c@corp.example", "c-snap": "lead.c@corp.example",
                    "orphan-in-system": None, "unassigned-1": None}
    assert db.query(ReviewNotice).filter_by(campaign_id=rest.id).count() == 0
    assert b1.status == b2.status == "closed"
    with pytest.raises(review.Conflict):
        review.close_parent(db, p, "admin", NOW)


def test_tick_opens_batched_by_setting_and_closes_the_old_parent(db, world, monkeypatch):  # noqa: F811
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "review_batched", True)
    first = review.tick(db, NOW)
    assert first["opened"] == "2027-H1"
    assert db.query(ReviewCampaign).filter_by(period_label="2027-H1").one().batched is True
    review.tick(db, NOW)                                                       # same period: nothing opens twice
    assert db.query(ReviewCampaign).count() == 1
    review.tick(db, dt.datetime(2027, 7, 5, 2))                                # next period: old parent closes (no batches open)
    db.expire_all()
    old = db.query(ReviewCampaign).filter_by(period_label="2027-H1").one()
    assert old.status == "closed"
    assert db.query(ReviewCampaign).filter_by(period_label="2027-H2").one().status == "open"


def test_previous_decisions_span_all_batches_of_the_previous_period(db, world):  # noqa: F811
    sy = _a3(db, world)
    old = review.open_campaign(db, "2026-H2", dry_run=False, now=NOW - dt.timedelta(days=180))
    p = _parent(db)
    b1 = review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    b2 = review.create_batch(db, p, [sy["SYS-0003"]], D2, "admin", NOW)
    prev = {i.vm_name: json.loads(i.signals)["lastReviewDecision"] for i in db.query(ReviewItem).filter(ReviewItem.campaign_id.in_([b1.id, b2.id]))}
    assert set(prev.values()) == {None}                                        # nothing decided in "2026-H2" yet
    db.query(ReviewItem).filter_by(campaign_id=old.id, vm_name="a-1").update({"decision": "keep"})
    db.commit()
    for it in db.query(ReviewItem).filter(ReviewItem.campaign_id.in_([b1.id, b2.id]), ReviewItem.vm_name.in_(("a-1", "b-1"))):
        it.decision = "resize" if it.vm_name == "a-1" else "keep"
    db.commit()
    nxt = review.open_campaign(db, "2027-H2", dry_run=False, now=NOW + dt.timedelta(days=180), batched=False)
    got = {i.vm_name: json.loads(i.signals)["lastReviewDecision"] for i in db.query(ReviewItem).filter_by(campaign_id=nxt.id)}
    assert (got["a-1"], got["b-1"], got["b-2"], got["c-1"]) == ("resize", "keep", None, None)   # both batches seen


@pytest.mark.parametrize("label,batched", [("2027/H1", False), ("2027/H1", True), ("2027-H1-LONGLB", True)])
def test_label_rules(db, world, label, batched):  # noqa: F811
    with pytest.raises(review.Invalid):
        review.open_campaign(db, label, now=NOW, batched=batched)
    assert db.query(ReviewCampaign).count() == 0


def test_label_with_slash_is_422_and_batch_endpoints(app_, admin, portal):  # noqa: F811
    assert admin.post("/api/reviews", json={"periodLabel": "a/b"}).status_code == 422
    r = admin.post("/api/reviews", json={"periodLabel": "2099-H1", "batched": True, "dryRun": True})
    assert r.status_code == 200 and r.json()["batched"] is True
    pid = r.json()["id"]
    assert admin.post(f"/api/reviews/{pid}/send").status_code == 409
    assert admin.post(f"/api/reviews/{pid}/batches", json={"systemIds": [], "due": "2099-02-01"}).status_code == 422
    assert admin.post(f"/api/reviews/{portal['c']}/batches", json={"systemIds": [1], "due": "2099-02-01"}).status_code == 409
    cand = admin.get(f"/api/reviews/{pid}/batch-candidates")
    assert cand.status_code == 200 and cand.json()["items"] == []                  # portal systems have no CI-backed VM members
    assert admin.post(f"/api/reviews/{portal['c']}/close").status_code == 409      # not batched
    assert admin.post(f"/api/reviews/{pid}/close").json()["status"] == "closed"    # nothing left over, no open batch
    items = admin.get("/api/reviews").json()["items"]
    assert [x["periodLabel"] for x in items if x["batched"]] == ["2099-H1"] and items[0]["children"] == []


def test_my_reviews_survives_many_child_campaigns(app_, portal):  # noqa: F811
    from app.database import SessionLocal
    from test_spend_opex import _login
    s = SessionLocal()
    sb = s.query(System).filter_by(code="SYS-8002").one()
    parent = ReviewCampaign(period_label="2099-B", due_at=dt.date(2099, 2, 1), status="open", batched=True,
                            opened_at=dt.datetime(2099, 1, 1))
    s.add(parent)
    s.flush()
    for n in range(1, 26):                         # 25 newer child campaigns, all of owner B only
        k = ReviewCampaign(period_label=f"2099-B/{n}", due_at=dt.date(2099, 2, 1), status="open", parent_id=parent.id,
                           opened_at=dt.datetime(2099, 1, 1, 0, n))
        s.add(k)
        s.flush()
        s.add(ReviewItem(campaign_id=k.id, vm_name=f"kb-{n}", vcenter_key="vc1", system_id=sb.id, system_code=sb.code,
                         owner_email=sb.owner_email, signals="{}", reasons="[]"))
    s.commit()
    s.close()
    a, b = _login(app_, "rv.a@corp.example"), _login(app_, "rv.b@corp.example")
    assert [x["periodLabel"] for x in a.get("/api/owner/reviews").json()["items"]] == ["2098-H1"]
    got = b.get("/api/owner/reviews").json()["items"]
    assert len(got) == 20 and "2098-H1" not in {x["periodLabel"] for x in got} and all(x["items"] == 1 for x in got)


def test_tick_retries_closing_old_parent_until_batches_are_closed(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    b = review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    review.open_campaign(db, "2027-H2", dry_run=False, now=NOW + dt.timedelta(days=180), batched=True)
    review.tick(db, dt.datetime(2027, 1, 6, 2))                       # batch still open: parent stays
    db.expire_all()
    assert db.get(ReviewCampaign, p.id).status == "open"
    db.get(ReviewCampaign, b.id).status = "closed"
    db.commit()
    review.tick(db, dt.datetime(2027, 1, 7, 2))                       # next round closes it
    db.expire_all()
    assert db.get(ReviewCampaign, p.id).status == "closed"
    assert db.query(ReviewCampaign).filter_by(period_label="2027-H1/x").count() == 1


def test_close_twice_and_batch_on_closed_parent_are_conflicts(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    review.close_parent(db, p, "admin", NOW)
    with pytest.raises(review.Conflict):
        review.close_parent(db, p, "admin", NOW)
    with pytest.raises(review.Conflict):
        review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    assert db.query(ReviewCampaign).filter_by(period_label="2027-H1/x").count() == 1


def test_empty_batch_is_rejected_and_does_not_take_a_number(db, world):  # noqa: F811
    sy = _a3(db, world)
    p = _parent(db)
    a3 = db.query(Ci).filter_by(name="a-3").one()
    review.create_batch(db, p, [sy["SYS-0001"]], D1, "admin", NOW)
    # a-3 now sits in batch 1 too, so SYS-0006 (only VM a-3) has nothing left to review
    db.add(ReviewItem(campaign_id=db.query(ReviewCampaign).filter_by(period_label="2027-H1/1").one().id, ci_id=a3.id,
                      vm_name="a-3", system_id=sy["SYS-0001"], decide_by_date=D1))
    db.commit()
    with pytest.raises(review.Invalid, match="không còn VM nào"):
        review.create_batch(db, p, [sy["SYS-0006"]], D2, "admin", NOW)
    assert [c.period_label for c in db.query(ReviewCampaign).filter_by(parent_id=p.id)] == ["2027-H1/1"]


def _two_batches(db, world):  # noqa: F811
    """Parent with batch 1 (SYS-0001 + 0002 = 4 VMs) and batch 2 (SYS-0006 + 0003 = 4 VMs); SYS-0004 (3 VMs) not batched."""
    sy = _a3(db, world)
    p = _parent(db)
    b1 = review.create_batch(db, p, [sy["SYS-0001"], sy["SYS-0002"]], D1, "admin", NOW)
    b2 = review.create_batch(db, p, [sy["SYS-0006"], sy["SYS-0003"]], D2, "admin", NOW)
    for cid, names in ((b1.id, ("a-1", "a-2")), (b2.id, ("b-1", "a-3"))):
        db.query(ReviewItem).filter(ReviewItem.campaign_id == cid, ReviewItem.vm_name.in_(names)).update({"decision": "keep"}, synchronize_session=False)
    db.commit()
    return p, b1, b2


def test_parent_summary_merges_batches_and_separates_not_batched(db, world):  # noqa: F811
    p, b1, b2 = _two_batches(db, world)
    s = review.summary(db, p)
    t = s["totals"]
    assert (t["items"], t["owned"], t["decided"], t["undecided"], t["responsePct"]) == (8, 8, 4, 4, 50.0)
    assert s["notBatched"] == {"systems": 1, "vms": 3}
    assert [(b["label"], b["vms"], b["responsePct"], b["status"]) for b in s["batches"]] == [("2027-H1/1", 4, 50.0, "open"), ("2027-H1/2", 4, 50.0, "open")]
    db.query(ReviewCampaign).filter(ReviewCampaign.id == b1.id).update({"status": "closed"})
    db.commit()
    labels = {i["vm"]: i["decisionLabel"] for i in review.summary(db, p)["items"]}      # label follows the batch holding the item
    assert (labels["a-api"], labels["b-2"]) == ("Chờ team hạ tầng xác nhận", "Chưa quyết định")
    db.query(ReviewCampaign).filter(ReviewCampaign.id == b2.id).update({"status": "closed"})
    db.commit()
    review.close_parent(db, p, "admin", dt.datetime(2027, 3, 1, 3))
    s = review.summary(db, p)
    assert (s["totals"]["responsePct"], s["totals"]["items"], s["totals"]["unowned"], s["totals"]["owned"]) == (50.0, 13, 2, 8)   # /x items not in the rate
    assert s["notBatched"] == {"systems": 1, "vms": 3}
    rest = db.query(ReviewCampaign).filter_by(period_label="2027-H1/x").one()
    assert review.is_leftover(rest) and not review.is_leftover(b1) and not review.is_leftover(p)
    from app import excel_review, report_review
    assert "Chưa vào đợt" in report_review.render_html(s, "Admin") and report_review.build_pdf(s, "Admin")[:4] == b"%PDF"
    assert excel_review.build_xlsx(s)[:2] == b"PK"


def test_evidence_inbox_and_portal_count_a_batched_period_once(db, world):  # noqa: F811
    from app import inbox
    from app.evidence import service
    p, b1, b2 = _two_batches(db, world)
    db.query(ReviewCampaign).filter(ReviewCampaign.id.in_([b1.id, b2.id])).update({"status": "closed"}, synchronize_session=False)
    db.commit()
    review.close_parent(db, p, "admin", dt.datetime(2027, 3, 1, 3))
    out = service.a59(service.Ctx(db, "2027", "admin", dt.date(2027, 3, 2)))
    assert out["facts"] == [("Kỳ rà soát owner mở trong kỳ", 1)] and len(out["files"]) == 2          # one PDF + one Excel for the parent only
    got = [i["title"] for i in inbox.review_items(db, dt.date(2027, 3, 2)) if "xác nhận" in i["title"]]
    assert got == ["Kỳ rà soát 2027-H1: 4 VM chờ team hạ tầng xác nhận"]                        # /x (owned c-*) not counted


def test_inbox_flags_open_batched_parent_without_batches(db, world):  # noqa: F811
    from app import inbox
    p = _parent(db)
    got = [i for i in inbox.review_items(db, dt.date(2027, 1, 6)) if "chưa có đợt" in i["title"]]
    assert len(got) == 1 and "2027-H1" in got[0]["title"]
    review.create_batch(db, p, [next(iter(world["systems"].values()))], D1, "admin", NOW)
    assert not [i for i in inbox.review_items(db, dt.date(2027, 1, 6)) if "chưa có đợt" in i["title"]]


def test_parent_endpoints_merge_children_and_file_names_have_no_slash(app_, admin, db, world):  # noqa: F811
    from app.database import SessionLocal
    s = SessionLocal()
    parent = ReviewCampaign(period_label="2099-Z", due_at=dt.date(2099, 2, 1), status="open", batched=True, opened_at=dt.datetime(2099, 1, 1))
    s.add(parent)
    s.flush()
    kid = ReviewCampaign(period_label="2099-Z/1", due_at=dt.date(2099, 2, 1), status="open", parent_id=parent.id, opened_at=dt.datetime(2099, 1, 2))
    s.add(kid)
    s.flush()
    s.add(ReviewItem(campaign_id=kid.id, vm_name="zz-1", vcenter_key="vc1", owner_email="o@corp.example", signals="{}", reasons="[]"))
    s.commit()
    pid, kid_id = parent.id, kid.id
    s.close()
    assert admin.get(f"/api/reviews/{pid}").json()["counts"]["items"] == 1
    assert [i["vm"] for i in admin.get(f"/api/reviews/{pid}/items").json()["items"]] == ["zz-1"]
    r = admin.get(f"/api/reviews/{pid}/report.xlsx")
    assert r.status_code == 200 and "2099-Z" in r.headers["content-disposition"]
    k = admin.get(f"/api/reviews/{kid_id}/report.xlsx")
    assert "2099-Z-1" in k.headers["content-disposition"] and "/" not in k.headers["content-disposition"].split("filename", 1)[1]
