"""B-03: Executive Backup report — three full A4 sheets, wording of .vibe/tasks/B-01-copy.md, every number from `backup_brief`."""
import io
import re
from html import escape as html_escape

import pdfplumber
from pdf_fill import page_fill

from app import ai_tasks, report_backup as rb, report_pdf as rp
from app.backup import analysis
from app.backup.brief import backup_brief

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
    assert cov["visual"]["rows"][0] == {"label": "VM được bảo vệ", "now": rep["coverage"]["pct"], "after": 100.0}
    assert f'{rb.vn(rep["coverage"]["pct"], 0)}%' in p2 and "100%" in p2 and "mục tiêu" in p2
    assert rp.svg_as_is_to_be(cov["visual"]).count("<svg") == 1


def test_approve_all_tile_with_computed_before_after():
    rep = _rep(unprot=16)
    pct = rb.vn(rep["coverage"]["pct"], 0)
    brief = backup_brief(rep, _dr(_sys(1, prot=3, imm=3, name="A"), _sys(2, name="B")), no_system=0)
    blk = rb._approve_block(brief)
    assert blk is not None
    html = blk.draw(0.0)
    assert "Nếu làm tất cả đề xuất" in html and f"độ phủ {pct}% → 100%" in html and "hệ thống an toàn 1/2 → 2/2" in html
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
    v = {"total": 250, "protected": 210, "failing": 4, "unprotected": 36, "noSystem": 10}
    svg = rb._svg_flow(v, "warn")
    assert ">250<" in svg and ">210<" in svg and ">36<" in svg and "THEO DÕI" in svg and "lỗi gần đây 4" in svg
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
        th = analysis.BackupThresholds()
        assert rb.vms_without_system(db, vms, th) == 2                                      # lonely + other; template name excluded
        assert rb.vms_without_system(db, vms, th, [{"vcenterKey": "vc1"}]) == 1             # only vc1 in scope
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
