"""B-03: Executive Backup report — three full A4 sheets, wording of .vibe/tasks/B-01-copy.md, every number from `backup_brief`."""
import io
import re
from html import escape as html_escape

import pdfplumber
from pdf_fill import page_fill

from app import ai_tasks, report_backup as rb, report_pdf as rp
from app.backup import analysis
from app.backup.brief import backup_brief
import pytest

pytestmark = pytest.mark.slow       # PDF layout tests: skipped on pull requests (backend/pytest.ini)

XSS = "<script>x</script>"
FILL = 0.85
# B-01 §0: NetBackup vocabulary stays out of the template text (RPO / RTO / WORM / job are allowed)
BANNED = re.compile(r"\b(client|policy|schedule|storage unit|disk pool|HWM|high-water|status code|SLP|bpcd|vnetd|1556)\b", re.I)
TH = {"storage_warn_pct": 80.0, "storage_crit_pct": 90.0, "coverage_days": 7, "success_target_pct": 95.0, "success_crit_pct": 85.0,
      "rpo_by_criticality": "24,24,48,168"}
GROUPS = ("client", "snapshot", "storage", "data", "window", "config")


def _rep(n_clusters=4, jobs=830, unprot=16, pools=2, failures=3, clients=6, days=14, ip=True, name="app"):
    per = max(25, unprot * 2)
    byc = [{"vcenterKey": f"vc{c % 2 + 1}", "cluster": f"CL{c:02d}", "total": per, "protected": per - (unprot if c == 0 else 0), "failing": 0,
            "unprotected": unprot if c == 0 else 0, "pct": 100.0 - (unprot * 100.0 / per if c == 0 else 0.0)} for c in range(n_clusters)]
    total = per * n_clusters
    cov = {"available": bool(n_clusters), "total": total, "protected": total - unprot, "failing": 0, "unprotected": unprot,
           "pct": round((total - unprot) * 100.0 / total, 1) if total else None, "byCluster": byc,
           "unprotectedVms": [{"vm": f"{name}-vm{i:03d}", "vcenterKey": "vc1", "cluster": "CL00", "diskGB": 200 + i, "ip": f"10.0.0.{i + 1}" if ip else None}
                              for i in range(unprot)]}
    st = [{"nbuKey": "n", "name": f"msdp-pool-{i + 1:02d}", "usedTB": round(240.0 * (83.4 + 7 * i) / 100, 2), "totalTB": 240.0, "usedPct": 83.4 + 7 * i,
           "daysToFull": 40 - 15 * i if i < 2 else None, "status": "warn" if i == 0 else "crit"} for i in range(pools)]
    return {"period": {"days": 7}, "thresholds": dict(TH), "kpis": {"jobs": jobs, "successRate": 94.9 if jobs else None, "copyRate": 96.7 if jobs else None},
            "daily": [{"date": f"2026-11-{10 + i:02d}", "success": 50 + i, "partial": 1, "failed": 2 + i % 3} for i in range(days)],
            "failureGroups": [{"group": GROUPS[i % len(GROUPS)], "count": 15 - 2 * i, "clientCount": 7 - i} for i in range(failures)],
            "clients": [{"client": f"{name}{i:02d}.corp.local", "ip": f"10.1.0.{i + 1}", "status": "crit"} for i in range(clients)],
            "storage": st, "coverage": cov}


def _sys(i, crit=1, vms=6, prot=6, imm=6, over=0, drill="ok", hours=5.0, name=None):
    return {"id": i, "name": name or f"He thong {i}", "criticality": crit, "rpoHours": 24.0, "vms": vms, "protected": prot, "immutable": imm,
            "overRpo": over, "level": "ok", "drill": {"level": drill},
            "vmRows": [{"vm": f"v{k}", "hoursSince": hours if k < prot else None} for k in range(vms)]}


def _dr(*systems, catalog=40, vcsa=()):
    return {"systems": list(systems), "vcsa": list(vcsa), "summary": {"catalogClients": catalog}}


def _bad_systems(n=3):
    return [_sys(1, prot=3, imm=0, drill="bad", name="Thanh toan"), _sys(2, over=2, hours=30.0, imm=0, name="Ke toan"),
            _sys(3, name="Nhan su"), *[_sys(10 + k, name=f"Dich vu {k}") for k in range(n)]]


def _render(rep, dr, osc=False, no_system=40, box=None):
    brief = backup_brief(rep, dr, osc_active=osc, no_system=no_system)
    rp.AI_BOX.set(box)
    html = rb.render_backup_executive_html(brief, rep, dr, "Toàn bộ máy chủ backup")
    html = rp._inject_ai_box(html)
    return brief, html, rp._render_pdf(html)


def _text(pdf):
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        return [page.extract_text() or "" for page in p.pages]


_CACHE = {}


def _matrix_pdfs():
    """label -> (brief, html, pdf, text per page) of the whole matrix, rendered once for every test of this module."""
    if not _CACHE:
        for label, (rep, dr) in _matrix().items():
            brief, html, pdf = _render(rep, dr)
            _CACHE[label] = (brief, html, pdf, _text(pdf))
    return _CACHE


def _many_proposals():
    rep = _rep(unprot=40, pools=2)
    return rep, _dr(*_bad_systems(), vcsa=[{"vcenterKey": "vc1", "level": "bad"}])


def _matrix():
    big = _rep(n_clusters=30, unprot=60, pools=6, failures=6, clients=40)
    huge_dr = _dr(*[_sys(i, crit=1 + i % 2, vms=8, prot=8 if i % 3 else 4, imm=8 if i % 4 else 0, drill="ok" if i % 5 else "bad", name=f"HT {i:03d}")
                    for i in range(500)])
    return {
        "many proposals": _many_proposals(),
        "demo-like": (_rep(), _dr(*_bad_systems(2))),
        "500 clients / 30 clusters": (big, huge_dr),
        "no systems": (_rep(), _dr()),
        "empty catalog": (_rep(), _dr(*_bad_systems(1), catalog=0)),
        "healthy": (_rep(unprot=0, pools=1, failures=0, clients=0), _dr(_sys(1), _sys(2))),
        "no store / no failures": (_rep(pools=0, failures=0, clients=0, unprot=0), _dr()),
        "nothing at all": (_rep(n_clusters=0, jobs=0, pools=0, failures=0, clients=0, days=0), None),
    }


def test_three_pages_and_each_at_least_85_percent_full():
    for label, (_brief, _html, pdf, _t) in _matrix_pdfs().items():
        fills = page_fill(pdf)
        if label == "nothing at all":                    # no VM, no job, no catalog: nothing to fill with, but still three pages and no error
            assert len(fills) == 3 and fills[0] >= FILL and fills[2] >= FILL, fills
            continue
        assert len(fills) == 3 and min(fills) >= FILL, (label, [round(f, 2) for f in fills])


def test_owner_filter_and_ai_box_keep_three_full_pages():
    big = ai_tasks.box_html({"headline": "Tổng kết ngắn", "points": [{"level": "ok", "text": "Một ý " * 12}] * 5, "decisions": ["Duyệt việc " * 6] * 4})
    small = ai_tasks.box_html({"headline": "Tổng kết ngắn", "points": [{"level": "ok", "text": "Một ý ngắn"}] * 2, "decisions": ["Duyệt việc"]})
    cases = [("owner filter", *_many_proposals(), True, None), ("big AI box", *_many_proposals(), False, big), ("small AI box", *_many_proposals(), False, small),
             ("AI box, no systems", _rep(), _dr(), False, big), ("AI box, healthy", _rep(unprot=0, failures=0, clients=0), _dr(_sys(1)), False, small)]
    for label, rep, dr, osc, box in cases:
        _b, html, pdf = _render(rep, dr, osc=osc, box=box)
        fills = page_fill(pdf)
        assert len(fills) == 3 and min(fills) >= FILL, (label, [round(f, 2) for f in fills])
        if box:
            assert "AI soạn" in html and html.count('<div class="exec-brief ') == 2
    rp.AI_BOX.set(None)
    brief, _html, _pdf = _render(*_many_proposals(), osc=True)
    assert brief["scopeAllLabel"] == "toàn hệ thống backup" and "toàn hệ thống backup" in _html


def test_nothing_is_clipped_every_title_and_bold_name_of_the_html_is_printed():
    """`.sheet` hides overflow: whatever the plan under-estimates would vanish silently, so check the text of every block made it into the PDF."""
    squash = lambda x: re.sub(r"\s+", "", x)                                          # noqa: E731
    for label, (_brief, html, _pdf, pages) in _matrix_pdfs().items():
        printed = squash(" ".join(pages))
        for m in re.findall(r'section-title">(.*?)</div>|<b>(.*?)</b>', html):
            txt = squash(re.sub(r"<[^>]+>", "", "".join(m)).replace("&amp;", "&"))
            assert txt in printed, (label, txt)


def test_no_banned_words_in_template_text_and_no_placeholders():
    for label, (_brief, _html, _pdf, pages) in _matrix_pdfs().items():
        for page in pages:
            assert not BANNED.search(page), (label, BANNED.search(page).group(0))
            assert "{" not in page and "None" not in page, label


def test_tiles_match_the_brief_and_the_summary():
    rep, dr = _many_proposals()
    brief, _html, pdf = _render(rep, dr)
    p1 = _text(pdf)[0]
    s = brief["stats"]
    assert s[0]["value"] == f'{round(rep["coverage"]["pct"])}%' and s[3]["value"] == "94,9%"
    for st in s:
        assert st["value"] in p1 and st["label"] in p1
    assert brief["headline"] in p1.replace("\n", " ")
    assert "VM được bảo vệ thế nào" in p1 and "Hệ thống quan trọng (mức 1–2)" in p1
    cov = rep["coverage"]
    assert f'{cov["total"]}' in p1 and f'{cov["unprotected"]}' in p1                       # figure numbers = coverage numbers
    assert "40 VM chưa thuộc hệ thống nào" in p1


def test_proposal_cards_and_as_is_to_be_numbers():
    rep, dr = _many_proposals()
    brief, html, pdf = _render(rep, dr)
    p2 = _text(pdf)[1]
    assert len(brief["proposals"]) == 4 and brief["moreCount"] > 0
    for c in brief["proposals"]:
        assert c["title"].split(":")[0][:30] in p2.replace("\n", " ")
    assert "Còn " in p2 and "đề xuất ở bản Kỹ thuật" in p2 and "Ý kiến" in p2
    cov = next(c for c in brief["proposals"] if c["key"] == "cov")
    assert cov["visual"]["rows"][0] == {"label": "VM được bảo vệ", "now": rep["coverage"]["pct"], "after": 100.0, "nowCls": "warn", "afterCls": "ok"}
    assert f'{rb.vn(rep["coverage"]["pct"], 0)}%' in p2 and "100%" in p2 and "mục tiêu" in p2
    assert rp.svg_as_is_to_be(cov["visual"]).count("<svg") == 1


def test_approve_all_tile_with_computed_before_after():
    rep = _rep(unprot=16)
    pct = rb.vn(rep["coverage"]["pct"], 0)
    brief = backup_brief(rep, _dr(_sys(1, prot=3, imm=3, name="A"), _sys(2, name="B")), no_system=0)
    blk = rb._approve_block(brief)
    assert blk is not None
    html = blk.draw(0.0)
    assert "Nếu làm tất cả đề xuất" in html and f"độ phủ {pct}% → 100%" in html and "hệ thống đạt RPO 1/2 → 2/2" in html
    assert rb._approve_block(backup_brief(_rep(unprot=0, failures=0), _dr(_sys(1)))) is None


def test_empty_cases_say_why_and_never_divide_by_zero():
    t = " ".join(_text(_render(_rep(), _dr())[2])[0].split())
    assert "Chưa khai hệ thống mức 1–2" in t
    t = " ".join(_text(_render(_rep(), _dr(_sys(1), catalog=0))[2])[0].split())
    assert "Chưa đọc được danh mục bản backup" in t
    t = " ".join(_text(_render(_rep(n_clusters=0, jobs=0, pools=0, failures=0, clients=0, days=0), None)[2])[0].split())
    assert "Chưa đủ dữ liệu backup để đánh giá" in t and "Chưa có dữ liệu VM." in t and "Chưa đọc được dữ liệu khôi phục." in t


def test_names_are_escaped_and_vms_have_ip():
    rep, dr = _many_proposals()
    rep["coverage"]["unprotectedVms"][0]["vm"] = XSS
    rep["storage"][0]["name"] = XSS
    rep["coverage"]["byCluster"][0]["cluster"] = XSS
    rep["clients"][0]["client"] = XSS
    dr["systems"][0]["name"] = XSS
    brief, html, pdf = _render(rep, dr)
    assert XSS not in html and "&lt;script&gt;" in html
    tasks = brief["details"]["ownerTasks"]
    assert all(t["ip"] for t in tasks) and 5 <= len(tasks) <= 10
    p3 = _text(pdf)[2]
    assert all(t["ip"] in p3 and t["name"] in p3 for t in tasks)                              # owner work rows carry the IP next to the name


def test_flow_and_bars_helpers():
    v = {"total": 250, "protected": 210, "failing": 4, "unprotected": 36, "noSystem": 10, "days": 14}
    svg = rb._svg_flow(v, "warn")
    assert ">250<" in svg and ">210<" in svg and ">40<" in svg and "THEO DÕI" in svg and "36 chưa có lịch · 4 đang lỗi" in svg
    assert "Có backup trong 14 ngày" in svg
    bars = rb._svg_system_bars({"n": 3, "rpoOk": 1, "worm": 3, "drill": 0})
    assert "1/3" in bars and "3/3" in bars and "0/3" in bars and "AN TOÀN" in bars and "VƯỢT NGƯỠNG" in bars


def test_facts_for_the_ai_box_come_from_the_brief():
    rep, dr = _many_proposals()
    brief = backup_brief(rep, dr, no_system=40)
    f = rb.backup_exec_facts(brief)
    assert f["tong_quan"] == brief["headline"] and len(f["chi_so"]) == 4 and len(f["de_xuat"]) == len(brief["proposals"])
    assert f["de_xuat"][0]["tieu_de"] == brief["proposals"][0]["title"] and f["con_lai"] == brief["moreCount"]


def test_vms_without_system_counts_running_vms_in_scope_only():
    from app.cmdb.models import Ci
    from app.database import SessionLocal, ensure_schema
    from app.owners.models import System, SystemMember
    ensure_schema()
    db = SessionLocal()
    try:
        for m in (SystemMember, System, Ci):
            db.query(m).delete()
        s = System(code="SYS-9001", name="Core", name_norm="core", criticality=1)
        db.add(s)
        ci = Ci(type="vm", name="in-sys", source_kind="vcenter", source_key="k1", attrs='{"vcenterKey": "vc1"}')
        db.add(ci)
        db.flush()
        db.add(SystemMember(ci_id=ci.id, system_id=s.id, source="manual"))
        db.commit()
        vms = [{"vm": "in-sys", "vcenterKey": "vc1", "isPoweredOn": True}, {"vm": "lonely", "vcenterKey": "vc1", "isPoweredOn": True},
               {"vm": "lonely-off", "vcenterKey": "vc1", "isPoweredOn": False}, {"vm": "tmpl-x", "vcenterKey": "vc1", "isPoweredOn": True},
               {"vm": "other", "vcenterKey": "vc2", "cluster": "Z", "isPoweredOn": True}]
        from app.backup.service import SummaryInputs, vms_without_system
        from app.dr.service import system_members
        th, members = analysis.BackupThresholds(), system_members(db)
        assert vms_without_system(SummaryInputs(vms, th, [], members)) == 2                 # lonely + other; template name excluded
        assert vms_without_system(SummaryInputs(vms, th, [{"vcenterKey": "vc1"}], members)) == 1   # only vc1 in scope
    finally:
        for m in (SystemMember, System, Ci):
            db.query(m).delete()
        db.commit()
        db.close()


def test_as_is_to_be_higher_is_better():
    visual = {"kind": "computed", "better": "high", "target": 100, "rows": [{"label": "VM được bảo vệ", "now": 84.0, "after": 100.0}]}
    svg = rp.svg_as_is_to_be(visual)
    assert "mục tiêu" in svg and "giới hạn 100%" not in svg and "84%" in svg and "100%" in svg
    assert svg.count("THEO DÕI") == 1 and svg.count("AN TOÀN") == 1                      # 16 points short = THEO DÕI, goal reached = AN TOÀN
    low = rp.svg_as_is_to_be({"kind": "computed", "rows": [{"label": "x", "now": 84.0, "after": 100.0}]})
    assert "giới hạn 100%" in low and "CẢNH BÁO" in low                                  # default stays the Capacity reading (higher = worse)
    far = rp.svg_as_is_to_be({**visual, "rows": [{"label": "x", "now": 40.0, "after": 100.0}]})
    assert "VƯỢT NGƯỠNG" in far and rp.svg_as_is_to_be({**visual, "rows": [{"label": "x", "now": 70.0, "after": 100.0}]}).count("CẢNH BÁO") == 1


# ---------------------------------------------------------------------------
# B-04: Technical report
# ---------------------------------------------------------------------------
def _demo_rep(n_vm=60, days=7):
    """The analysis of the NetBackup demo generator for `n_vm` VMs (45 days of jobs): real shapes for every section of the report."""
    import datetime as dt
    from types import SimpleNamespace as NS
    from app.backup import client as nbu, demo_generator as dg
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    cfg, names = NS(key="nbu", host="nbu.local", name="nbu"), [f"app-{i:03d}" for i in range(n_vm)]
    jobs = [{**j, "nbuKey": "nbu", "clientKey": nbu.client_key(j["clientName"]), "category": nbu.job_category(j["jobType"])}
            for j in (nbu.parse_job(x) for x in dg.jobs_payload(cfg, now - dt.timedelta(days=45), names, now)) if j]
    pols = [{**p, "nbuKey": "nbu"} for p in (nbu.parse_policy(x) for x in dg.policies_payload(cfg, names)) if p]
    pools = [{**p, "nbuKey": "nbu", "capturedAt": now} for p in (nbu.parse_disk_pool(x) for x in dg.pools_payload(cfg, now)) if p]
    vms = [{"vm": m, "vcenterKey": f"vc{i % 2 + 1}", "cluster": f"CL{i % 30}", "isPoweredOn": True, "ipAddress": f"10.0.{i // 250}.{i % 250 + 1}",
            "vcpu": 2, "ramGB": 8, "diskUsedGB": 50, "diskProvGB": 100} for i, m in enumerate(names)]
    return analysis.analyze(jobs, pols, pools, [], vms, analysis.BackupThresholds(), now, days=days)


def _tech(rep, dr, **kw):
    brief = backup_brief(rep, dr, no_system=kw.pop("no_system", 0))
    html = rb.render_backup_technical_html(brief, rep, dr, "Toàn bộ máy chủ backup", **kw)
    return brief, html


def _tech_pdf(rep, dr, **kw):
    brief, html = _tech(rep, dr, **kw)
    return brief, html, rp._render_pdf(html)


def _tech_matrix():
    huge = _dr(*[_sys(i, crit=1 + i % 2, vms=8, prot=8 if i % 3 else 4, imm=8 if i % 4 else 0, drill="ok" if i % 5 else "bad", name=f"HT {i:03d}") for i in range(500)])
    return {"demo + DR": (_demo_rep(60), _dr(*_bad_systems(2), vcsa=[{"vcenterKey": "vc1", "level": "bad", "reasons": ["chưa có lịch backup VCSA"]}])),
            "demo, DR unreadable": (_demo_rep(60), None), "small": (_demo_rep(20), _dr()), "500 clients + 500 systems": (_demo_rep(500), huge),
            "200 clients": (_demo_rep(200), _dr(*_bad_systems(2)))}


def test_technical_pages_before_the_last_are_full():
    for label, (rep, dr) in _tech_matrix().items():
        _b, _h, pdf = _tech_pdf(rep, dr)
        fills = page_fill(pdf)
        assert all(f >= FILL for f in fills[:-1]), (label, [round(f, 2) for f in fills])


def test_technical_has_read_box_proposals_and_dr_in_order():
    rep, dr = _demo_rep(60), _dr(*_bad_systems(2), vcsa=[{"vcenterKey": "vc1", "level": "bad", "reasons": ["chưa có lịch backup VCSA"]}])
    brief, html, pdf = _tech_pdf(rep, dr, servers=[{"name": "nbu", "host": "nbu.local", "lastSyncAt": None, "demo": True}])
    text = " ".join(" ".join(_text(pdf)).split())
    for title in ("Đọc báo cáo này", "Khôi phục & DR", "Đề xuất (", "Phát hiện & khuyến nghị"):
        assert title in text, title
    assert "Tiêu chí đánh giá" not in text and "Lập lúc" not in text
    assert text.index("Đọc báo cáo này") < text.index("Khôi phục & DR") < text.index("Phụ lục A")
    nums = [int(n) for n in re.findall(r'sec-num">(\d+)<', html)]
    assert nums == list(range(1, len(nums) + 1))                                              # numbered in print order, no hole
    assert brief["headline"] in text and all(s["label"] in text for s in brief["stats"])        # same summary as the Executive report
    assert "Thanh toan" in text and "chưa có lịch backup VCSA" in text and "Chưa có" in text    # DR rows: system, VCSA reason, no drill yet
    assert len(brief["allProposals"]) > len(brief["proposals"]) or brief["moreCount"] == 0


def test_technical_lists_every_proposal_including_those_cut_from_the_executive_report():
    rep, dr = _demo_rep(60), _dr(*_bad_systems(), vcsa=[{"vcenterKey": "vc1", "level": "bad"}])
    brief, html = _tech(rep, dr, no_system=50)
    assert brief["moreCount"] > 0 and len(brief["allProposals"]) == len(brief["proposals"]) + brief["moreCount"]
    for c in brief["allProposals"]:
        assert html_escape(c["title"]) in html
    assert f"Đề xuất ({len(brief['allProposals'])})" in html


def test_technical_appendix_is_limited_to_200_rows_and_points_to_excel():
    rep = _demo_rep(30)
    rep["failedJobs"] = [{**rep["failedJobs"][0], "jobId": 9000 + i, "ip": f"10.9.0.{i % 250}"} for i in range(350)]
    rep["coverage"]["unprotectedVms"] = [{"vm": f"lost-{i:03d}", "vcenterKey": "vc1", "cluster": "CL0", "ip": f"10.8.0.{i % 250}", "vcpu": 2, "ramGB": 8, "diskGB": 100}
                                         for i in range(350)]
    _b, html = _tech(rep, None)
    a, b = html.split("Phụ lục B. VM")
    assert a.count("10.9.0.") == 200 and b.count("lost-") == 200 and b.count("10.8.0.") == 200   # IP next to every VM / client
    assert html.count("— xem file Excel.") >= 2 and "Còn 150 job" in html and "Còn 150 VM" in html
    _b, html2 = _tech(rep, None, appendix=False)
    assert "Phụ lục" not in html2


def test_technical_escapes_names_and_keeps_ip_next_to_vm_names():
    rep = _demo_rep(30)
    rep["clients"][0]["client"] = XSS
    rep["failedJobs"][0]["client"] = XSS
    rep["coverage"]["unprotectedVms"][0]["vm"] = XSS
    rep["storage"][0]["name"] = XSS
    dr = _dr(_sys(1, name=XSS), vcsa=[{"vcenterKey": XSS, "level": "bad", "reasons": [XSS]}])
    _b, html = _tech(rep, dr, servers=[{"name": XSS, "host": XSS, "lastSyncAt": None}], logo_data_url="data:image/png;base64,AAAA")
    assert XSS not in html and "&lt;script&gt;" in html
    row = html[html.index("Phụ lục B."):]
    assert "&lt;script&gt;" in row and rep["coverage"]["unprotectedVms"][0]["ip"] in row


def test_build_backup_pdf_keeps_the_old_signature_and_serves_both_views():
    rep = _demo_rep(30)
    old = rb.build_backup_pdf(rep, [], "Toàn bộ · 30 ngày gần nhất")                           # evidence/service.py: no DR, no brief
    assert old.startswith(b"%PDF") and "Báo cáo Backup — Kỹ thuật" in _text(old)[0]
    ex = rb.build_backup_pdf(rep, [], "Toàn bộ", view="executive", dr=_dr(*_bad_systems(1)))
    assert len(_text(ex)) == 3 and "Báo cáo Backup — Điều hành" in _text(ex)[0]
    tech = rb.build_backup_pdf(rep, [], "Toàn bộ", dr=_dr(*_bad_systems(1)), appendix=False)
    assert "Phụ lục" not in " ".join(_text(tech)) and "Thanh toan" in " ".join(_text(tech))


def test_executive_system_tile_says_what_it_counts():
    brief = backup_brief(_rep(), _dr(_sys(1), _sys(2, prot=3)))
    assert brief["stats"][1]["label"] == "Hệ thống quan trọng đạt RPO" and brief["stats"][1]["value"] == "1/2"


def test_trend_scale_follows_the_data_and_the_target_label_stays_clear_of_the_last_point():
    assert rb._trend_floor([94.9, 96.0, 97.2], 95.0) == 80.0 and rb._trend_floor([60.0, 99.0], 95.0) == 50.0 and rb._trend_floor([99.0], 95.0) == 80.0
    dates, series = [f"2026-11-{d:02d}" for d in range(10, 16)], [{"name": "x", "color": "#165AB8", "values": [94.0, 96.0, 95.5, 97.0, 96.0, 95.0]}]
    default = rp.svg_line_chart(dates, series, width=640, height=140, threshold=95.0, threshold_label="Mục tiêu")
    scaled = rp.svg_line_chart(dates, series, width=640, height=140, threshold=95.0, threshold_label="Mục tiêu", y_min=80.0, y_max=100.0, label_left=True)
    assert ">120%<" in default and ">0%<" in default                                         # default scale untouched (0 → nice ceiling)
    assert ">80%<" in scaled and ">100%<" in scaled and ">120%<" not in scaled
    lab = re.search(r'<text x="([\d.]+)" y="[\d.]+" text-anchor="(\w+)"[^>]*>Mục tiêu 95%', scaled)
    assert lab and lab.group(2) == "start" and float(lab.group(1)) < 60                      # at the left end, not on the value tag of the last point
    assert 'text-anchor="end" font-size="6.8" font-weight="700" fill="#' in default and re.search(r'text-anchor="end"[^>]*>Mục tiêu 95%', default)


# ---------------------------------------------------------------------------
# B-06 (Gate 2)
# ---------------------------------------------------------------------------
def _sheets(html):
    return re.split(r'<div class="sheet sheet-\d">', html)[1:]


def test_failing_and_unprotected_vms_show_both_numbers_on_sheet_1():                      # B-C10
    rep = _rep(unprot=5)
    c = rep["coverage"]
    c["failing"], c["protected"], c["total"] = 12, 83, 100
    c["pct"], c["byCluster"] = 83.0, []
    brief, html, _pdf = _render(rep, _dr(_sys(1)))
    s1 = _sheets(html)[0]
    assert ">17<" in s1 and "5 chưa có lịch · 12 đang lỗi" in s1 and "Chưa có bản dùng được" in s1
    assert "17 VM đang chạy chưa có bản backup dùng được" in _sheets(html)[1]


def test_store_stays_on_sheet_3_when_30_clusters_and_6_critical_pools_compete():         # B-C11
    brief, html, _pdf, text = _matrix_pdfs()["500 clients / 30 clusters"]
    assert len(brief["details"]["storage"]) == 6 and "Kho lưu trữ backup" in _sheets(html)[2]
    assert "msdp-pool-01" in text[2] and "msdp-pool-06" in text[2]                         # all six rows, not cut away
    for title in ("Nguyên nhân lỗi", "Độ phủ theo cụm"):
        assert title in _sheets(html)[2]


def test_place_must_cuts_rows_in_priority_order():                                       # B-C11
    b = backup_brief(_rep(n_clusters=30, unprot=60, pools=6, failures=6, clients=40), _dr(), no_system=0)
    pool = [rb._must(rb._storage_block, b, 6), rb._must(rb._cause_block, b, 6), rb._must(rb._task_block, b, 10), rb._must(rb._cluster_block, b, 10)]
    room = pool[0].nat + pool[1].nat + 30.0                                                # the first two whole, 30 mm for the rest
    placed = rb._place_must(pool, room)
    assert pool == [] and 2 <= len(placed) <= 4 and placed[0].limit == 6 and placed[1].limit == 6
    assert sum(x.nat for x in placed) <= room and all(x.limit <= o for x, o in zip(placed[2:], (10, 10)))


def test_seven_systems_four_rpo_none_with_worm_read_the_same_on_every_page():            # B-C13
    systems = [_sys(i, prot=6 if i < 4 else 3, imm=0, name=f"HT {i}") for i in range(7)]
    brief, html, pdf = _render(_rep(), _dr(*systems))
    s1, s2, _s3 = _sheets(html)
    assert brief["systems"]["counts"] == {"rpoOk": 4, "worm": 0, "drill": 7, "n": 7}
    assert "hệ thống đạt RPO 4/7 → 7/7" in s2 and "bản WORM 0/7 → 7/7" in s2 and "Mục tiêu" in s2
    assert "an toàn" not in "".join(_sheets(html))                                        # only the status word AN TOÀN (upper case) is left
    assert "4/7" in s1 and "0/7" in s1


def test_vm_figure_says_the_coverage_days():                                             # B-C16
    rep = _rep()
    rep["thresholds"]["coverage_days"] = 14
    brief, html, _pdf = _render(rep, _dr(_sys(1)))
    assert "Có backup trong 14 ngày" in _sheets(html)[0] and "Có backup trong 7 ngày" not in html


def test_80_character_system_names_keep_exactly_three_pages():                           # B-C15
    big = ai_tasks.box_html({"headline": "Tổng kết ngắn", "points": [{"level": "ok", "text": "Một ý " * 12}] * 5, "decisions": ["Duyệt việc " * 6] * 4})
    for name in ("Hệ thống " + "x" * 71, "Hệ thống thanh toán liên ngân hàng xuyên biên giới khu vực miền Nam số " + "1" * 9):
        assert len(name) == 80
        systems = [_sys(i, prot=3, imm=0, drill="bad", name=f"{name[:-2]}{i:02d}") for i in range(12)]
        rep = _rep(n_clusters=6, unprot=10, pools=3, failures=3, clients=10)
        rep["coverage"]["byCluster"][0]["cluster"] = "CL-" + "y" * 60
        for box in (None, big):                                                            # the AI box takes room of sheet 1: 4 pages before the fix
            brief, html, pdf = _render(rep, _dr(*systems), box=box)
            fills = page_fill(pdf)
            assert len(fills) == 3 and min(fills) >= 0.5, (name[:12], bool(box), fills)
            assert name.split()[1][:5] in _text(pdf)[0]
    rp.AI_BOX.set(None)


def test_scope_label_on_job_figures_and_in_the_facts_when_owner_filtered():               # B-C18
    brief, html, _pdf = _render(_rep(), _dr(*_bad_systems(2)), osc=True)
    assert "toàn hệ thống backup" in html and "Tỷ lệ job thành công theo ngày (toàn hệ thống backup)" in html
    f = rb.backup_exec_facts(brief)
    assert f["pham_vi_toan_he_thong"] == "toàn hệ thống backup" and f["chi_so"][3]["toan_he_thong"] is True
    assert rb.backup_exec_facts(backup_brief(_rep(), _dr(*_bad_systems(2))))["pham_vi_toan_he_thong"] is None


def test_filler_blocks_do_not_repeat_the_day_chart_or_the_system_table():                # B-C20
    brief, html, _pdf = _render(_rep(), _dr(*_bad_systems(2)))
    joined = "".join(_sheets(html))
    assert joined.count("Tỷ lệ job thành công theo ngày") + joined.count("Số job theo ngày") == 1
    assert "Hệ thống quan trọng — chi tiết" not in joined                                  # sheet 1 cut nothing


def test_storage_days_text_has_no_tilde_and_store_after_is_under_the_warn_line_when_printed():   # B-C20
    brief, html, _pdf = _render(_rep(pools=2), _dr(*_bad_systems(1)))
    assert "~" not in "".join(_sheets(html)) and "còn khoảng" in html or "tới ngưỡng đầy" in html
    card = next(c for c in brief["allProposals"] if c["key"] in ("store", "store_crit"))
    assert round(card["visual"]["rows"][0]["after"]) < 80


def test_technical_without_dr_argument_drops_the_dr_section_and_with_it_keeps_it():      # B-C14
    rep = _demo_rep(20)
    no_arg = rb.render_backup_technical_html(backup_brief(rep, None, with_dr=False), rep, None, "x")
    assert "Khôi phục &amp; DR" not in no_arg and NO_DR not in no_arg
    failed = rb.render_backup_technical_html(backup_brief(rep, None), rep, None, "x")
    assert NO_DR in failed
    real = rb.render_backup_technical_html(backup_brief(rep, _dr(_sys(1))), rep, _dr(_sys(1)), "x")
    assert "Khôi phục &amp; DR" in real and NO_DR not in real and "He thong 1" in real
    pdf = rb.build_backup_pdf(rep, [], "x")                                                 # signature of older callers
    assert pdf[:4] == b"%PDF"


NO_DR = "Chưa đọc được dữ liệu khôi phục"


# ---------------------------------------------------------------------------
# N-02: "Giả định chuyển policy ra NAS" in the Technical / Executive PDF and the Excel workbook
# ---------------------------------------------------------------------------
def _nas(select=("A",), name_a="A", warn=False):
    """backup.offload.simulate: pool of 100 TB using 80 TB, policy A 50 TB + B 150 TB (logic 200 TB), growth 1 TB/day."""
    import datetime as dt
    from test_backup_offload import NOW, TH as OFF_TH, img, pool, UNITS
    from app.backup import offload as off
    pools = [pool("poolA", "PureDisk", 100, 80, growth=1.0)]
    images = [img(name_a, 50, [("stu-a1", 40)]), img("B", 150, [("stu-a2", 400)])] + ([img("T", 400, [("stu-tape", 9)])] if warn else [])
    assert NOW - dt.timedelta(days=1) < NOW
    return off.simulate(pools, UNITS, images, {("nbu", s) for s in select}, OFF_TH, NOW)


def test_technical_nas_section_matches_the_offload_numbers():
    nas = _nas()
    _b, html = _tech(_demo_rep(30), _dr(), offload=nas)
    sec = html[html.index("Giả định chuyển policy ra NAS"):html.index("Khôi phục &amp; DR") if "Khôi phục &amp; DR" in html else None]
    # policy A: 50 TB before dedup, 20-50 TB after (low = 50 x 80/200), 0-60 % cut, 1-2,5:1
    for text in ("<b>50,0 TB</b>", "20,0–50,0 TB", "0,0–60,0%", "1,0–2,5:1"):
        assert text in sec, text
    # pool: as-is 200 / 80 TB (2,5:1, 80 % used) -> to-be 30-60 TB (30-60 %), growth 1 -> 0,75, days to HWM 51-91
    for text in ("200,0 TB trước dedup", "80,0 TB sau dedup", "80,0% dùng · 2,5:1", "30,0–60,0 TB sau dedup", "30,0–60,0% dùng", "0,75", "51–91"):
        assert text in sec, text
    # release table + NAS: 91,25 TB growth, 111,25-141,25 TB after dedup of 278,1 TB
    for text in ("Hết retention", "Không bao giờ hết hạn", "278,1 TB trước dedup", "111,2–141,2 TB sau dedup"):
        assert text in sec, text
    assert "svg" in sec and "Sau khi chuyển" in sec                                   # as-is / to-be figure


def test_technical_nas_without_policy_lists_candidates_only():
    nas = _nas(select=())
    _b, html = _tech(_demo_rep(30), _dr(), offload=nas)
    sec = html[html.index("Giả định chuyển policy ra NAS"):]
    assert "Chưa chọn policy nào" in sec and "<b>50,0 TB</b>" in sec and "<b>150,0 TB</b>" in sec
    assert "NAS cần" not in sec and "Chuyển ra NAS" not in sec and "Tổng các policy chọn" not in sec
    _b, html = _tech(_demo_rep(30), _dr())                                           # no what-if at all: no section
    assert "Giả định chuyển policy ra NAS" not in html


def test_technical_nas_escapes_names_warns_on_low_coverage_and_pages_stay_full():
    nas = _nas(select=(XSS,), name_a=XSS, warn=True)
    assert nas["coverageWarn"]
    brief, html, pdf = _tech_pdf(_demo_rep(60), _dr(*_bad_systems(2)), offload=nas)
    assert XSS not in html and "&lt;script&gt;x&lt;/script&gt;" in html and "chưa đủ tin cậy" in html
    fills = page_fill(pdf)
    assert all(f >= FILL for f in fills[:-1]), [round(f, 2) for f in fills]
    assert "Giả định chuyển policy ra NAS" in " ".join(_text(pdf))


def test_executive_card_only_with_a_chosen_policy_and_three_full_pages():
    rep, dr = _demo_rep(60), _dr(*_bad_systems(2))
    brief = backup_brief(rep, dr, no_system=0)
    plain = rb.render_backup_executive_html(brief, rep, dr, "Toàn bộ")
    assert rb.render_backup_executive_html(brief, rep, dr, "Toàn bộ", None, _nas(select=())) == plain       # candidates only: unchanged
    html = rb.render_backup_executive_html(brief, rep, dr, "Toàn bộ", None, _nas())
    assert "Chuyển 1 policy ra NAS: kho chính giảm 20,0–50,0 TB (25–62% dung lượng đang dùng), NAS cần 111,2–141,2 TB" in html and "Để theo dõi" in html
    pdf = rp._render_pdf(html)
    assert len(page_fill(pdf)) == 3 and min(page_fill(pdf)) >= FILL, [round(f, 2) for f in page_fill(pdf)]


def test_excel_has_the_nas_sheet_only_when_the_whatif_is_given():
    import io as _io
    from openpyxl import load_workbook
    from app import excel_backup
    rep = _demo_rep(30)
    assert "Giả định NAS" not in load_workbook(_io.BytesIO(excel_backup.build_backup_xlsx(rep, [], [], "Tất cả"))).sheetnames
    ws = load_workbook(_io.BytesIO(excel_backup.build_backup_xlsx(rep, [], [], "Tất cả", offload=_nas())))["Giả định NAS"]
    cells = {c.value for row in ws.iter_rows() for c in row if c.value is not None}
    assert {"A", "Có", 50, 20, 200, 80, 0.75, 51, 91} <= cells and "Tổng sau dedup cao" in cells and 141.25 in cells
