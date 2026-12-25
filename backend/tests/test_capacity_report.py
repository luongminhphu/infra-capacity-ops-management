"""R-02: Capacity report wording (management brief), reclaim matching and the new report figures."""
import re

from app import capacity, report_pdf as rp
from app.documents.service import frame
import pytest

pytestmark = pytest.mark.slow       # PDF layout tests: skipped on pull requests (backend/pytest.ini)

POLICY = capacity.Policy()          # CPU 6x, RAM 1x, HT 2, idle 30 days
XSS = "<script>x</script>"
BANNED = re.compile(r"overcommit|headroom|right-size|footprint|finding|pCPU|idle|over-provision|policy", re.I)


def _host(name, cluster="C1", vc="vc1", cores=16, ram=256):
    return {"host": name, "cluster": cluster, "vcenterKey": vc, "cores": cores, "ramGB": ram}


def _vm(name, cluster="C1", vc="vc1", on=True, vcpu=8, ram=12, **kw):
    return {"vm": name, "cluster": cluster, "vcenterKey": vc, "host": "h1", "isPoweredOn": on, "vcpu": vcpu, "ramGB": ram, **kw}


def _brief(hosts, vms):
    return rp.build_management_brief(hosts, vms, POLICY)


def _texts(b):
    out = [b["headline"], b["decision_line"], *b["points"]]
    for r in b["recommendations"]:
        out += [r["title"], r["meaning"], r["action"], r["impact"], r["decision"], r["timeframe"]]
    for s in b["stats"]:
        out += [s["label"], s["value"], s["sub"]]
    return out


# --- brief wording -------------------------------------------------------------------------------
def test_brief_healthy_uses_new_wording():
    b = _brief([_host("h1"), _host("h2")], [_vm(f"v{i}", vcpu=4, ram=8) for i in range(10)])
    assert b["headline"] == "Hạ tầng ổn định, còn chỗ. Kỳ này chưa cần mua thêm máy chủ."
    assert b["recommendations"][0]["title"] == "Còn chỗ, chưa cần mua thêm máy chủ"
    assert b["decision_line"] == "Kỳ này không có đề xuất cần cho ý kiến. Việc còn lại do chủ hệ thống từng cluster xử lý."
    assert b["points"][0].startswith("Capacity: AN TOÀN. CPU dùng ") and b["points"][0].endswith("giới hạn cho phép.")
    assert "{" not in "".join(_texts(b))


def test_brief_has_four_stat_cards_and_no_banned_words():
    hosts = [_host("h1"), _host("h2")]
    vms = [_vm(f"v{i}", vcpu=8, ram=12) for i in range(36)]                       # RAM 432 / 512 = 84 %
    vms += [_vm(f"idle{i}", lastActivityDays=90, vcpu=2, ram=4) for i in range(4)]
    b = _brief(hosts, vms)
    assert [s["label"] for s in b["stats"]] == ["Còn chứa thêm", "Chạm giới hạn", "Dự phòng khi mất một host", "Thu hồi được"]
    ha = next(s for s in b["stats"] if s["label"] == "Dự phòng khi mất một host")
    assert ha["value"] == "1/1 chưa đạt" and ha["sub"] == "chưa cluster nào đạt" and ha["cls"] == "crit"
    titles = [r["title"] for r in b["recommendations"]]
    assert "1/1 cluster không đáp ứng dự phòng khi mất một host (C1)" in titles
    assert "4 VM không dùng vẫn giữ 8 CPU ảo và 16 GB RAM" in titles
    assert not [t for t in _texts(b) if BANNED.search(t)]


def test_brief_fit_stat_when_over_the_limit():
    vms = [_vm(f"v{i}", vcpu=8, ram=12) for i in range(120)]                      # RAM 1.440 / 512 GB
    st = next(s for s in _brief([_host("h1"), _host("h2")], vms)["stats"] if s["label"] == "Còn chứa thêm")
    assert st["value"] == "Đã vượt giới hạn" and st["sub"].endswith("hết trước")


def test_brief_ha_stat_empty_state():
    b = _brief([_host("h1")], [_vm("v1")])
    ha = next(s for s in b["stats"] if s["label"] == "Dự phòng khi mất một host")
    assert ha["value"] == "—" and ha["sub"] == "không có cluster từ 2 host"


def test_runway_phrase():
    assert rp._runway_phrase(0) == "đã chạm giới hạn"
    assert rp._runway_phrase(0.5) == "chưa tới 1 tháng"
    assert rp._runway_phrase(40) == "hơn 3 năm"
    assert rp._runway_phrase(12).startswith("khoảng 12 tháng (≈ Q")


# --- reclaim ---------------------------------------------------------------------------------------
def test_reclaim_matches_vcenter_and_splits_power_state():
    vms = [_vm("web", vc="vc1", on=True, vcpu=4, ram=8), _vm("web", vc="vc2", on=False, vcpu=2, ram=4),
           _vm("db", vc="vc2", on=True, vcpu=8, ram=16)]
    findings = [{"type": "vm_off", "entity": "web", "vcenterKey": "vc2"},
                {"type": "vm_idle", "entity": "db", "vcenterKey": "vc2"}]
    r = rp._reclaimable_from_findings(findings, vms)
    assert r["count"] == 2 and r["vcpu"] == 10 and r["ramGB"] == 20            # vc1 "web" is not counted
    assert r["off"] == {"count": 1, "vcpu": 2, "ramGB": 4, "diskGB": 0}
    assert r["on"] == {"count": 1, "vcpu": 8, "ramGB": 16, "diskGB": 0}


# --- pick_cluster_blocks / cluster_blocks_html ------------------------------------------------------
def _crow(name, vc, pct, cls="ok", hosts=3, vms=20):
    return {"name": name, "label": name, "vcenterKey": vc, "hosts": hosts, "vms": vms,
            "model": {"cpuPct": pct, "ramPct": pct - 5}, "overall": {"cls": cls, "text": cls}}


def test_pick_cluster_blocks_cap_and_rest():
    rows = [_crow(f"ok{i:02d}", "vc1" if i % 2 else "vc2", 10 + i) for i in range(27)]
    rows += [_crow("warn", "vc1", 85, "warn"), _crow("bad", "vc1", 95, "bad"), _crow("crit", "vc2", 110, "crit")]
    p = rp.pick_cluster_blocks(rows, [], cap=8)
    assert [b["name"] for b in p["blocks"][:3]] == ["crit", "bad", "warn"]
    assert [b["name"] for b in p["blocks"][3:]] == ["ok26", "ok25", "ok24", "ok23", "ok22"]
    assert not p["compact"]
    rest = {r["vcenterKey"]: r for r in p["rest"]}
    assert sum(r["count"] for r in rest.values()) == 22
    assert rest["vc1"]["count"] == 11 and rest["vc1"]["maxPct"] == 10 + 21        # ok21 is the busiest collapsed on vc1
    assert rest["vc2"]["count"] == 11 and rest["vc2"]["maxPct"] == 10 + 20


def test_pick_cluster_blocks_ha_failure_and_compact():
    rows = [_crow("a", "vc1", 40), _crow("b", "vc1", 50)]
    ha = [{"cluster": "a", "vcenterKey": "vc1", "eligible": True, "survives": False}]
    p = rp.pick_cluster_blocks(rows, ha)
    assert p["blocks"][0]["name"] == "a" and p["blocks"][0]["haFail"] and p["rest"] == []
    many = [_crow(f"x{i}", "vc1", 90 + i, "bad") for i in range(10)]
    p = rp.pick_cluster_blocks(many, [], cap=8)
    assert p["compact"] and len(p["blocks"]) == 10 and p["rest"] == []
    assert "Không đáp ứng dự phòng khi mất một host" in rp.cluster_blocks_html(rp.pick_cluster_blocks(rows, ha))


# --- usage stack ----------------------------------------------------------------------------------
def test_usage_stack_totals_equal_limit():
    model = capacity.build_capacity_model([_host("h1"), _host("h2")], [_vm(f"v{i}", vcpu=8, ram=12) for i in range(10)], POLICY)
    n = rp.usage_stack_numbers(model, {"count": 2, "vcpu": 16, "ramGB": 24}, POLICY)
    assert n["cpu"] == {"limit": 384, "used": 80, "reclaim": 16, "free": 304}
    assert n["ram"] == {"limit": 512, "used": 120, "reclaim": 24, "free": 392}
    for r in n.values():
        assert r["used"] + r["free"] == r["limit"]
    svg = rp.svg_usage_stack(model, {"count": 2, "vcpu": 16, "ramGB": 24}, POLICY)
    assert "Đang dùng 80" in svg and "Còn trống 304" in svg and "Giới hạn 384" in svg


# --- timeline -------------------------------------------------------------------------------------
def _growth(months10, m5=None, m20=None):
    return {"ram": {"scenarios": [{"growthPct": 5, "months": m5}, {"growthPct": 10, "months": months10},
                                  {"growthPct": 20, "months": m20}]}}


def test_timeline_branches():
    assert "chưa có mốc chạm giới hạn" in rp.svg_capacity_timeline(_growth(None), "RAM")
    assert "RAM đã chạm giới hạn. Cần mở rộng ngay." in rp.svg_capacity_timeline(_growth(0), "RAM")
    far = rp.svg_capacity_timeline(_growth(50, 80, 30), "RAM")
    assert far.startswith("<svg") and "sau 3 năm" in far and "Hạn đặt hàng" not in far
    mid = rp.svg_capacity_timeline(_growth(20, 40, 9), "RAM", "Q4/2026")
    assert mid.startswith("<svg") and "Hạn đặt hàng" in mid and "Chạm giới hạn" in mid and "Hôm nay (Q4/2026)" in mid
    assert "~20 tháng" in mid and "sau 3 năm" in mid and "Tăng vừa (10%/quý)" in mid


# --- N+1 before / after and heat map ---------------------------------------------------------------
def test_ha_before_after_and_heatmap():
    ha = [{"cluster": "A", "vcenterKey": "vc1", "label": "A", "eligible": True, "survives": False,
           "cpuPctAfter": 70.0, "ramPctAfter": 130.0},
          {"cluster": "B", "vcenterKey": "vc1", "label": "B", "eligible": False, "hosts": 1}]
    crow = [{**_crow("A", "vc1", 80), "model": {"cpuPct": 50.0, "ramPct": 90.0}}]
    svg = rp.svg_ha_before_after(rp.ha_with_now(ha, crow))
    assert "90% → 130% Không đạt" in svg and ">B " not in svg
    assert "Không có cluster nào từ 2 host" in rp.svg_ha_before_after([])
    hosts = capacity.build_host_rows([_host("esx01.corp.local")], [_vm("v", vcpu=24, ram=100, host="esx01.corp.local")], POLICY)
    html = rp.host_heatmap_html(hosts)
    assert "esx01" in html and "corp.local" not in html and "RAM 39%" in html
    assert "THEO DÕI" in html and "VƯỢT NGƯỠNG" in html          # legend


# --- escape ---------------------------------------------------------------------------------------
def test_figures_escape_names():
    rows = [{**_crow(XSS, XSS, 90, "bad"), "label": XSS}]
    ha = [{"cluster": XSS, "vcenterKey": XSS, "label": XSS, "eligible": True, "survives": False,
           "cpuPctAfter": 120.0, "ramPctAfter": 90.0}]
    picked = rp.pick_cluster_blocks(rows, ha)
    host = {"host": XSS, "cluster": XSS, "vcenterKey": XSS, "cpuPct": 50.0, "ramPct": 60.0,
            "overall": {"cls": "ok", "text": "AN TOÀN"}}
    outs = [rp.cluster_blocks_html(picked), rp.cluster_blocks_html(rp.pick_cluster_blocks(rows * 10, [], cap=8)),
            rp.svg_ha_before_after(ha), rp.host_heatmap_html([host])]
    for o in outs:
        assert XSS not in o and "&lt;script&gt;" in o


# --- R-03: Executive report layout (three A4 pages) -----------------------------------------------------
import io

import pdfplumber
from pdf_fill import page_fill

from app import ai_tasks


def _fleet(n_clusters, bad=0, name=lambda i: f"CL{i:02d}", vcs=("vc1", "vc2")):
    """3 hosts (16 cores, 256 GB) + 10 small VMs per cluster; the first `bad` clusters get 25 x 40 GB VMs (RAM over the limit)."""
    hosts, vms = [], []
    for i in range(n_clusters):
        c, vc = name(i), vcs[i % len(vcs)]
        hosts += [_host(f"esx{i:02d}-{k}", cluster=c, vc=vc) for k in range(3)]
        n, ram = (25, 40) if i < bad else (10, 8)
        vms += [_vm(f"vm{i:02d}-{k}", cluster=c, vc=vc, vcpu=4, ram=ram, host=f"esx{i:02d}-0", ipAddress=f"10.0.{i}.{k + 1}") for k in range(n)]
    return hosts, vms


def _html(hosts, vms, policy=POLICY, **kw):
    return rp.render_executive_html(hosts, vms, policy, "Toàn bộ", **kw)


def _pages(html):
    return len(pdfplumber.open(io.BytesIO(rp.html_to_pdf_bytes(html))).pages)


def _history(n=30, first="2026-01-01", last="2026-02-02"):
    pts = lambda base: [{"date": f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", "cpuPct": base + i * .3, "ramPct": base + 10 + i * .2,
                         "vmCount": 50, "hostCount": 6} for i in range(n)]
    return {"available": True, "months": 12, "pointCount": n,
            "overall": {"label": "Toàn bộ", "series": pts(30), "summary": {"firstDate": first, "lastDate": last, "delta": {}, "first": {}, "last": {}}},
            "groups": [{"label": "CL00", "series": pts(20)}, {"label": "CL01", "series": pts(40)}]}


def _reclaim_fleet():
    """One 2-host cluster over its RAM limit, N+1 failing, with 3 idle and 3 over-provisioned VMs -> 6 proposals."""
    hosts = [_host("h1"), _host("h2")]
    vms = [_vm(f"v{i}", vcpu=4, ram=40, ipAddress=f"10.1.0.{i}") for i in range(14)]
    vms += [_vm(f"idle{i}", vcpu=4, ram=40, lastActivityDays=90, ipAddress=f"10.1.1.{i}") for i in range(3)]
    vms += [_vm(f"fat{i}", vcpu=8, ram=4, cpuBusyPct=1.0, cpuPeakPct=3.0, cpuDays=30, ipAddress=f"10.1.2.{i}") for i in range(3)]
    return hosts, vms


def test_executive_three_pages_matrix():
    long = "C" * 38 + "01"
    cases = {
        "3 cluster": _fleet(3),
        "12 cluster": _fleet(12),
        "30 cluster, 3 bad": _fleet(30, bad=3),
        "long same name on 2 vCenters": _fleet(2, name=lambda i: long, vcs=("vc1", "vc2")),
        "6 proposals": _reclaim_fleet(),
    }
    for label, (h, v) in cases.items():
        assert _pages(_html(h, v)) == 3, label
    h, v = _fleet(6, bad=1)
    assert _pages(_html(h, v, history=_history())) == 3          # with the 12-month section
    assert _pages(_html(h, v, policy=capacity.Policy(include_storage=True))) == 3
    assert len(_brief(*_reclaim_fleet())["recommendations"]) >= 5


def test_executive_three_pages_with_ai_box():
    box = ai_tasks.box_html({"headline": "Tổng kết ngắn", "points": [{"level": "ok", "text": "Một ý " * 12}] * 5,
                             "decisions": ["Duyệt việc " * 6] * 4})
    h, v = _fleet(8, bad=1)
    rp.AI_BOX.set(box)                                            # the endpoint sets the box before building: the plan allows for it
    html = _html(h, v)
    out = rp._inject_ai_box(html)
    assert _pages(out) == 3
    rp.AI_BOX.set(box)
    out = rp._inject_ai_box(html)
    assert out.count('<div class="exec-brief ') == 2 and out.index("AI soạn") < out.rindex('<div class="exec-brief ')


def test_executive_sections_wording_and_stats():
    h, v = _fleet(4, bad=1)
    html = _html(h, v)
    for title in ("Hạ tầng hôm nay", "Khi nào cần mua thêm", "Cần anh/chị quyết", "Tài nguyên đang được dùng thế nào", "Việc của chủ hệ thống"):
        assert title in html
    assert "12 tháng qua" not in html and "ngày qua" not in html   # hidden without history
    assert "32 ngày qua" in _html(h, v, history=_history()) and "12 tháng qua" not in _html(h, v, history=_history())
    assert "12 tháng qua" in _html(h, v, history=_history(first="2025-11-01", last="2026-11-29"))
    text = re.sub(r"[A-Z]+-[0-9A-F]{4,}", "", re.sub(r"<style.*?</style>|<[^>]+>", " ", html, flags=re.S))
    assert not BANNED.search(text), BANNED.search(text)
    for s in _brief(h, v)["stats"]:                                # C1: numbers of the brief appear unchanged
        assert rp.esc(s["value"]) in html and rp.esc(s["sub"]) in html
    assert "Chỉ số" not in html
    html = _html(*_reclaim_fleet())
    assert html.count('<td class="code-cell">') == 8 and "IP 10.1.1.0" in html      # all 8 findings (the list takes up to 10 rows when the page has room); VM rows carry the IP


def test_executive_empty_states_and_escape():
    h, v = _fleet(2)
    html = _html(h, v)
    assert "Không có điểm cần xử lý." in html      # healthy: info card, no opinion box
    assert 'class="dc-card prio-info"' in html
    assert "Ý kiến" not in html
    hosts = [_host("h1", cluster=XSS, vc=XSS), _host("h2", cluster=XSS, vc=XSS)]
    vms = [_vm(XSS, cluster=XSS, vc=XSS, lastActivityDays=90, vcpu=4, ram=300, ipAddress="10.9.9.9")]
    html = _html(hosts, vms, history=_history())
    assert XSS not in html and "&lt;script&gt;" in html


# --- R-04: Technical report layout ---------------------------------------------------------------------
def _tech(hosts, vms, policy=POLICY, **kw):
    return rp.render_technical_html(hosts, vms, policy, "Toàn bộ", **kw)


def test_technical_sections_numbers_and_appendix_rows():
    h, v = _fleet(4, bad=1)
    html = _tech(h, v)
    for title in ("Đọc báo cáo này", "Theo cluster", "Dự phòng khi mất một host (N+1)", "Bản đồ nhiệt host", "Việc cần làm theo cluster",
                  "Phụ lục A — Host", "Phụ lục B — Findings", "đề xuất cần lãnh đạo cho ý kiến"):
        assert title in html
    assert "12 tháng qua" not in html and "Biến động tài nguyên" not in html          # hidden without history
    for c in capacity.build_cluster_rows(h, v, POLICY):                              # C1: per-cluster numbers unchanged
        m = c["model"]
        assert rp.fmt_num(m["cpuOvercommit"], 2, "x") in html and rp.fmt_pct(m["ramPct"], 0) in html
    body = html[html.index("Phụ lục A — Host"):]
    assert body.count("<tr><td>CL") == len(h)                                      # every host row
    assert "Phụ lục B — VM" not in html and 'Danh sách đầy đủ VM kèm IP: tải Excel "Bảng đang xem" hoặc CSV ở Trung tâm báo cáo.' in html
    heat = html[html.index("Bản đồ nhiệt host"):html.index("Việc cần làm theo cluster")]
    assert heat.count("CPU ") >= len(h) and "%" in heat


def test_technical_empty_and_escape_and_history():
    h, v = _fleet(2)
    assert "Không có cluster nào cần mở rộng." in _tech(h, v)
    hosts = [_host("h1", cluster=XSS, vc=XSS), _host("h2", cluster=XSS, vc=XSS)]
    vms = [_vm(XSS, cluster=XSS, vc=XSS, lastActivityDays=90, vcpu=4, ram=300, ipAddress="10.9.9.9")]
    hist = _history()
    pt = {"cpuPct": 30.0, "ramPct": 40.0, "vmCount": 50, "hostCount": 6}
    summ = lambda label, d: {"label": label, "points": 30, "first": pt, "last": {**pt, "cpuPct": 33.0, "ramPct": 45.0},      # noqa: E731
                             "delta": {"cpuPct": 3.0, "ramPct": 5.0, "vmCount": d, "hostCount": 0}, "peakCpuPct": 35.0, "peakRamPct": 46.0}
    hist["overall"]["summary"].update(summ("Toàn bộ", 2))
    hist["groups"] = [{**g, "summary": summ(XSS, 1)} for g in hist["groups"]]
    html = _tech(hosts, vms, history=hist)
    assert XSS not in html and "&lt;script&gt;" in html and "Biến động tài nguyên" in html


def test_technical_renders_30_clusters_300_hosts():
    hosts, vms = [], []
    for i in range(30):
        hosts += [_host(f"esx{i:02d}-{k}", cluster=f"CL{i:02d}", vc="vc1") for k in range(10)]
        vms += [_vm(f"vm{i:02d}-{k}", cluster=f"CL{i:02d}", vc="vc1", vcpu=4, ram=8, host=f"esx{i:02d}-0", ipAddress=f"10.{i}.0.{k + 1}") for k in range(10)]
    html = _tech(hosts, vms)
    pages = _pages(html)
    print("technical 30 clusters / 300 hosts / 300 VMs pages:", pages)
    assert 5 <= pages <= 40


# --- R-05: leadership wording of the decision cards -----------------------------------------------------
def test_executive_decision_cards_five_lines_and_new_wording():
    html = _html(*_reclaim_fleet())
    for t in ("Tình hình:", "Ảnh hưởng nếu chưa xử lý:", "Đề xuất thực hiện:", "Thời hạn:", "Ý kiến", "Không đáp ứng dự phòng khi mất một host"):
        assert t in html, t
    for t in ("Đề nghị duyệt", "ký duyệt", "chịu được mất", "Chịu được mất"):
        assert t not in html, t
    recs = _brief(*_reclaim_fleet())["recommendations"]
    assert not [r for r in recs if re.match(r"(Duyệt|Đồng ý)", r["decision"])]
    ha = next(r for r in recs if "dự phòng khi mất một host" in r["title"])
    assert ha["action"].startswith("Bổ sung 3 host dự phòng cho cluster: C1.")
    rec = next(r for r in recs if "VM không dùng" in r["title"])
    assert rec["action"].startswith("Gửi danh sách 3 VM cho chủ ứng dụng") and "4 CPU ảo" not in rec["action"]


# --- R-06: Gate 2 fixes ---------------------------------------------------------------------------------
def test_technical_3000_vms_40_clusters_page_budget():
    hosts, vms = _fleet(40)
    for i in range(40):                                              # 3.000 VMs in all, 25 clusters get a RAM-heavy load
        n, ram = (75, 12) if i < 25 else (75, 2)
        vms += [_vm(f"big{i:02d}-{k}", cluster=f"CL{i:02d}", vc=("vc1", "vc2")[i % 2], vcpu=4, ram=ram, host=f"esx{i:02d}-1", ipAddress=f"10.1.{i}.{k + 1}",
                    **({"lastActivityDays": 90} if k < 8 else {})) for k in range(n - 10)]            # 8 idle VMs per cluster -> 320 findings
    assert len(vms) == 3000
    html = _tech(hosts, vms)
    assert "Còn " in html and "điểm — xem Excel / web." in html
    pages = _pages(html)
    print("technical 3000 VM / 40 clusters pages:", pages)
    assert pages <= 20            # measured 19: 25 failing clusters, 120 hosts, 200 finding rows (was 107 pages with the full VM appendix)


def test_appendix_findings_only_critical_warning_capped_at_200():
    f = [{"code": f"C-{i:04X}", "severity": "critical" if i % 2 else "warning", "type": "vm_off", "typeLabel": "VM", "entity": f"v{i}",
          "vcenterKey": "vc1", "ip": f"10.0.0.{i % 250}", "cluster": "C", "metric": "m", "recommendation": "r"} for i in range(260)]
    f += [{**f[0], "code": "I-0001", "severity": "info", "entity": "info-vm"}]
    out = rp._tech_appendix_html([], f)
    assert out.count('<td class="code-cell n">') == 200 and "info-vm" not in out and "Còn 60 điểm — xem Excel / web." in out and "10.0.0.1<" in out


def test_needs_decision_flag_and_decision_line():
    b = _brief(*_reclaim_fleet())
    crit = next(r for r in b["recommendations"] if "điểm vượt ngưỡng" in r["title"])
    over = next(r for r in b["recommendations"] if r["title"] == "RAM vượt giới hạn cho phép")
    reclaim = next(r for r in b["recommendations"] if "VM không dùng" in r["title"])
    overprov = next(r for r in b["recommendations"] if "cấp nhiều hơn" in r["title"])
    assert (over["needsDecision"], reclaim["needsDecision"], crit["needsDecision"], overprov["needsDecision"]) == (True, True, False, False)
    n = sum(r["needsDecision"] for r in b["recommendations"])
    assert b["decision_line"].startswith(f"{n} đề xuất cần lãnh đạo cho ý kiến: ") and b["decision_line"].endswith(".")
    assert ".;" not in b["decision_line"] and ". " not in b["decision_line"].split(": ", 1)[1]
    html = _html(*_reclaim_fleet())
    shown = b["recommendations"][:4]                                               # the page shows 4 cards
    assert html.count('<div class="dc-sign">') == sum(r["needsDecision"] for r in shown)
    assert html.count("Để theo dõi") == sum(not r["needsDecision"] for r in shown)
    healthy = _brief(*_fleet(2))
    assert healthy["recommendations"][0]["needsDecision"] is False and "không có đề xuất cần cho ý kiến" in healthy["decision_line"]


def test_decision_cards_follow_flag():
    recs = [{"priority": "tb", "title": "A", "meaning": "m", "impact": "i", "action": "a", "timeframe": "t", "needsDecision": False},
            {"priority": "cao", "title": "B", "meaning": "m", "impact": "i", "action": "a", "timeframe": "t", "needsDecision": True}]
    out = rp._exec_decision_cards_html(recs)
    assert out.count("Để theo dõi") == 1 and out.count("Ý kiến") == 1 and "Ưu tiên cao" in out and "Ưu tiên trung bình" not in out


def _timeline_label_ys(svg):
    return {m.group(2): float(m.group(1)) for m in re.finditer(r'<text x="[\d.]+" y="([\d.]+)" font-size="7.4" font-weight="700" fill="[^"]+">([^<]+)</text>', svg)}


def test_timeline_labels_on_separate_rows_and_overdue():
    for mid, word in ((5, "Hạn đặt hàng"), (2, "Đã quá hạn đặt hàng")):
        svg = rp.svg_capacity_timeline(_growth(mid, 9, 3), "RAM", "Q4/2026")
        ys = _timeline_label_ys(svg)
        assert len(ys) == 3 and len(set(ys.values())) == 3, (mid, ys)
        assert word in ys and ("Đã quá hạn đặt hàng" in svg) == (mid <= 3)
        lines = re.findall(r'<line x1="[\d.]+" y1="([\d.]+)" x2="[\d.]+" y2="([\d.]+)" stroke="#[0-9A-Fa-f]+" stroke-width="1.4"', svg)
        assert len(lines) == 3 and len({l for l in lines}) == 1 and float(lines[0][1]) - float(lines[0][0]) == 20     # only the 10 %/quarter row


def test_ha_failing_cluster_below_80_pct_gets_action_row():
    hosts = [_host("h1"), _host("h2")]
    vms = [_vm(f"v{i}", vcpu=2, ram=30) for i in range(10)]                         # RAM 300 / 512 = 59 %, after losing a host 117 %
    h = _tech(hosts, vms)
    crows = capacity.build_cluster_rows(hosts, vms, POLICY)
    ha = capacity.evaluate_ha_headroom(hosts, vms, POLICY)
    assert rp._technical_headroom_actions(crows, POLICY) == []
    acts = rp._technical_headroom_actions(crows, POLICY, ha)
    assert len(acts) == 1 and acts[0]["haFail"] and acts[0]["priority"] == "cao"
    sec = h[h.index("Việc cần làm theo cluster"):h.index("Khi nào chạm giới hạn")]
    assert "Thêm 1 host dự phòng" in sec and "Trong 1 quý" in sec and "Đội hạ tầng" in sec and "Không có cluster nào cần mở rộng." not in sec


def test_reclaim_uses_powered_on_vms_only_and_host_equivalent():
    hosts = [_host("h1", ram=384), _host("h2", ram=384)]
    vms = [_vm(f"i{i}", vcpu=2, ram=104, lastActivityDays=90) for i in range(7)]       # 728 GB idle, powered on
    vms += [_vm(f"o{i}", on=False, powerOffDays=90, vcpu=4, ram=64, diskProvGB=500) for i in range(3)]
    b = _brief(hosts, vms)
    rec = next(r for r in b["recommendations"] if "VM không dùng" in r["title"])
    assert rec["title"] == "7 VM không dùng vẫn giữ 14 CPU ảo và 728 GB RAM"          # the 3 powered-off VMs are not in it
    assert "bằng khoảng 1,9 máy chủ" in rec["meaning"] and "≈ 1,9 máy chủ" in rec["action"]
    stat = next(s for s in b["stats"] if s["label"] == "Thu hồi được")
    assert stat["value"] == "7 VM" and stat["sub"].startswith("≈ 1,9 máy chủ · 14 CPU ảo · 728 GB RAM")
    r = rp._reclaimable_from_findings([{"type": "vm_off", "entity": f"o{i}", "vcenterKey": "vc1"} for i in range(3)], vms)
    assert r["off"]["diskGB"] == 1500 and r["on"]["count"] == 0
    html = _html(hosts, vms)
    assert "Thêm 3 VM đã tắt chiếm 1.500 GB ổ đĩa, license và backup — trả lại khi xoá." in html
    big = capacity.Policy(ram_overcommit_max=2.0)                                       # host equivalent scales with the RAM limit
    assert "≈ 0,9 máy chủ" in next(s for s in rp.build_management_brief(hosts, vms, big)["stats"] if s["label"] == "Thu hồi được")["sub"]


def test_headline_hot_wording_and_ha_stat_with_passing_clusters():
    hosts = [_host("a1", cluster="A"), _host("a2", cluster="A"), _host("b1", cluster="B"), _host("b2", cluster="B")]
    vms = [_vm(f"a{i}", cluster="A", vcpu=2, ram=30) for i in range(10)] + [_vm("b0", cluster="B", vcpu=2, ram=20)]
    b = _brief(hosts, vms)
    assert b["health_cls"] in ("ok", "warn")
    lead = "Cần theo dõi, và cần xử lý: " if b["health_cls"] == "warn" else "Nhìn chung an toàn, nhưng cần xử lý: "
    assert b["headline"] == lead + "1/2 cluster không đáp ứng dự phòng khi mất một host (A)."
    ha = next(s for s in b["stats"] if s["label"] == "Dự phòng khi mất một host")
    assert ha["value"] == "1/2 chưa đạt" and ha["sub"] == "1 cluster còn lại đạt" and ha["cls"] == "crit"
    assert rp._one_name("3 cluster đang quá tải: A, B, C …") == "3 cluster đang quá tải: A…"
    assert rp._one_name("2/5 cluster không đáp ứng dự phòng khi mất một host (A, B)") == "2/5 cluster không đáp ứng dự phòng khi mất một host (A…)"
    assert len(b["headline"].split()) <= 24


def test_pick_cluster_blocks_single_leftover_drawn_and_default_cap_9():
    rows = [_crow(f"ok{i:02d}", "vc1", 10 + i) for i in range(10)] + [_crow("solo", "vc2", 5)]
    p = rp.pick_cluster_blocks(rows, [])
    assert len(p["blocks"]) == 11 and p["rest"] == [] and p["blocks"][-1]["name"] == "solo"      # 9 by cap; the lone leftover of each vCenter is drawn too
    p = rp.pick_cluster_blocks([_crow(f"x{i}", "vc1", 10 + i) for i in range(12)], [])
    assert len(p["blocks"]) == 9 and p["rest"] == [{"vcenterKey": "vc1", "count": 3, "maxPct": 10 + 2}]


def test_compact_cluster_list_capped_at_14_rows():
    many = [_crow(f"x{i:02d}", "vc1", 90 + i % 9, "bad") for i in range(40)]
    p = rp.pick_cluster_blocks(many, [])
    assert p["compact"] and len(p["blocks"]) == 14 and p["more"] == 26
    assert "+26 cluster khác ở Báo cáo Kỹ thuật" in rp.cluster_blocks_html(p)
    assert _pages(_html(*_fleet(40, bad=30))) == 3


def test_usage_stack_over_limit_says_over():
    model = capacity.build_capacity_model([_host("h1"), _host("h2")], [_vm(f"v{i}", vcpu=8, ram=40) for i in range(16)], POLICY)    # RAM 640 / 512
    svg = rp.svg_usage_stack(model, {"count": 0, "vcpu": 0, "ramGB": 0}, POLICY)
    assert "Vượt 128 GB" in svg and "Còn trống 0" not in svg and "Còn trống" in svg      # CPU still has room
    model = capacity.build_capacity_model([_host("h1", cores=2)], [_vm("v", vcpu=40, ram=1)], POLICY)                                  # 40 vCPU vs 2 x 2 x 6 = 24
    assert "Vượt 16 CPU ảo" in rp.svg_usage_stack(model, {"count": 0, "vcpu": 0, "ramGB": 0}, POLICY)


def test_owner_table_hosts_before_vms_within_a_level():
    f = [{"code": "V1", "severity": "critical", "type": "vm_off", "entity": "aaa-vm", "cluster": "A"},
         {"code": "H1", "severity": "critical", "type": "host_ram", "entity": "zzz-host", "cluster": "Z"},
         {"code": "W1", "severity": "warning", "type": "host_cpu", "entity": "warn-host", "cluster": "A"}]
    out = rp._exec_owner_html(f)
    assert out.index("H1") < out.index("V1") < out.index("W1")


def test_cluster_finding_dropped_when_same_set_as_over_or_ha():
    b = _brief(*_reclaim_fleet())                                                   # C1 is over the RAM limit and fails N+1
    assert not [r for r in b["recommendations"] if "cluster đang quá tải" in r["title"]]


def test_removed_dead_code():
    for name in ("_exec_summary_html", "_storage_excluded_html", "STORAGE_EXCLUDED_NOTE"):
        assert not hasattr(rp, name), name
    css = rp._base_css("t", "now", frame("capacity")) + rp._exec_visual_css() + rp._exec_compact_css()
    assert ".headroom-" not in css and ".ref-line" not in css and "muted-inline" not in css
    assert css.count(".stat-ico") == 1 and ".stat-ico" in rp._base_css("t", "now", frame("capacity"))          # shared by every report with stat tiles


# --- R-07: before / after figure per proposal -----------------------------------------------------------
def _rec(b, start):
    return next(r for r in b["recommendations"] if r["title"].startswith(start))


def test_visual_numbers_over_ha_reclaim_crit():
    b = _brief(*_reclaim_fleet())                    # C1: 2 x (16 cores, 256 GB), RAM 17 x 40 + 3 x 4 = 692 GB vs 512 GB limit
    over = _rec(b, "RAM vượt")["visual"]
    extra = 692 / 0.79 - 512                                                                                           # sized to 79 % of the limit
    assert over["kind"] == "computed" and over["rows"] == [{"label": "RAM", "now": 692 / 512 * 100, "after": 692 / (512 + extra) * 100}]
    assert round(over["rows"][0]["after"], 1) == 79.0 and extra >= 352
    assert "Bổ sung khoảng +364 GB RAM cho C1 để về dưới 80% giới hạn." in _rec(b, "RAM vượt")["action"]
    ha = _rec(b, "1/1 cluster")["visual"]
    hosts, vms = _reclaim_fleet()
    now = capacity.evaluate_ha_headroom(hosts, vms, POLICY)[0]
    one = capacity.evaluate_ha_headroom(hosts + [_host("x")], vms, POLICY)[0]
    assert not one["survives"]                                                              # 1 host is not enough (135 %)
    two = capacity.evaluate_ha_headroom(hosts + [_host("x"), _host("y")], vms, POLICY)[0]
    assert two["survives"] and max(two["cpuPctAfter"], two["ramPctAfter"]) >= 80              # survives but still THEO DÕI: k = 3
    spare = capacity.evaluate_ha_headroom(hosts + [_host("x"), _host("y"), _host("z")], vms, POLICY)[0]
    assert spare["survives"]
    assert ha["rows"] == [{"label": "C1", "now": max(now["cpuPctAfter"], now["ramPctAfter"]), "after": max(spare["cpuPctAfter"], spare["ramPctAfter"])}]
    assert round(ha["rows"][0]["now"], 1) == 270.3 and round(ha["rows"][0]["after"], 1) == 67.6 and "thêm 3 máy chủ" in ha["caption"]
    assert "Bổ sung 3 host dự phòng cho cluster: C1." in _rec(b, "1/1 cluster")["action"]
    rec = _rec(b, "3 VM không dùng")["visual"]
    assert [r["label"] for r in rec["rows"]] == ["CPU ảo", "RAM"]
    assert round(rec["rows"][1]["now"], 1) == 135.2 and round(rec["rows"][1]["after"], 1) == 111.7      # (692 - 3 x 40) / 512
    assert round(rec["rows"][0]["after"], 1) == 20.8                                                    # (92 - 12) vCPU / (32 cores x 2 x 6)
    assert _rec(b, "5 điểm")["visual"] == {"kind": "target", "now": 5, "caption": "Mục tiêu: xử lý hết 5 điểm vượt ngưỡng."}
    assert _rec(b, "3 VM được cấp")["visual"] is None                      # findings carry no recommended vCPU -> no figure


def test_visual_near_and_cluster_and_healthy():
    hosts, vms = [_host("h1"), _host("h2")], [_vm(f"v{i}", vcpu=4, ram=12) for i in range(37)]       # RAM 444 / 512 = 86.7 %
    near = _rec(_brief(hosts, vms), "RAM đã dùng")["visual"]
    assert round(near["rows"][0]["now"], 1) == 86.7 and round(near["rows"][0]["after"], 1) == 57.8       # 444 / 768
    assert not _brief([_host("h1"), _host("h2")], [_vm("v1")])["recommendations"][0]["visual"]
    assert rp._management_brief.__defaults__ == (None,)                                                 # without hosts the host-based figures are skipped


def test_svg_as_is_to_be_kinds_and_escape():
    svg = rp.svg_as_is_to_be({"kind": "computed", "rows": [{"label": XSS, "now": 135.2, "after": 100.0}]})
    assert "Hiện tại" in svg and "Sau khi thực hiện" in svg and "135%" in svg and "100%" in svg and "giới hạn 100%" in svg
    assert "VƯỢT NGƯỠNG" in svg and "CẢNH BÁO" in svg and XSS not in svg and "&lt;script&gt;" in svg
    t = rp.svg_as_is_to_be({"kind": "target", "now": 7})
    assert "Mục tiêu" in t and ">7 " in t and ">0 " in t and "giới hạn 100%" not in t
    assert rp.svg_as_is_to_be(None) == rp.svg_as_is_to_be({"kind": None}) == rp.svg_as_is_to_be({"kind": "computed", "rows": []}) == ""


def test_proposal_card_with_and_without_figure():
    r = {"priority": "cao", "title": "A", "meaning": "m", "impact": "i", "action": "a", "timeframe": "t", "needsDecision": True}
    assert "dc-fig" not in rp.proposal_card_html(r)
    out = rp.proposal_card_html({**r, "visual": {"kind": "target", "now": 3, "caption": "Mục tiêu <b>"}})
    assert "dc-fig" in out and "Mục tiêu &lt;b&gt;" in out and "<svg" in out


# --- R-08: proposals must be enough to reach AN TOÀN ---------------------------------------------------
def test_headroom_actions_size_to_under_80_percent():
    hosts = [_host("h1", ram=256), _host("h2", ram=256)]
    vms = [_vm(f"v{i}", vcpu=2, ram=34.56) for i in range(20)]                               # RAM 691,2 / 512 = 135 %
    crows = capacity.build_cluster_rows(hosts, vms, POLICY)
    act = rp._technical_headroom_actions(crows, POLICY)[0]
    assert round(act["ramPct"]) == 135 and round(act["extraRamGB"], 1) == round(691.2 / 0.79 - 512, 1) and act["extraRamGB"] >= 352
    after = capacity.build_capacity_model(hosts + [{"host": "", "ramGB": act["extraRamGB"]}], vms, POLICY)["ramPct"]
    assert after < 80 and capacity.get_status_for_pct(after, 80, 100)["cls"] == "ok"


def test_ha_needs_up_to_k_hosts_and_gives_up_after_10():
    hosts, vms = _reclaim_fleet()
    b = _brief(hosts, vms)
    rec = _rec(b, "1/1 cluster")
    assert "Bổ sung 3 host dự phòng cho cluster: C1." in rec["action"] and rec["visual"]["rows"][0]["after"] < 80      # k: survives AND after the loss < 80 %
    assert rp.ha_spare_fit({("vc1", "C1"): (hosts, vms)}, [{"vcenterKey": "vc1", "cluster": "C1"}], POLICY)[("vc1", "C1")][0] == 3
    # the Technical work list uses the same k
    crows, ha = capacity.build_cluster_rows(hosts, vms, POLICY), capacity.evaluate_ha_headroom(hosts, vms, POLICY)
    act = rp._technical_headroom_actions(crows, POLICY, ha, hosts, vms)[0]
    assert act["haK"] == 3 and "Thêm 3 host dự phòng" in rp._tech_actions_html([act])
    big = [_vm(f"b{i}", vcpu=2, ram=100) for i in range(60)]                                 # 6.000 GB on 2 x 256 GB: 11 hosts would not do
    rec = _rec(_brief([_host("h1"), _host("h2")], big), "1/1 cluster")
    assert "Cần thiết kế lại cluster (thêm hơn 10 host không đủ): C1." in rec["action"] and rec["visual"] is None


def test_near_proposal_states_k_hosts():
    hosts, vms = [_host("h1"), _host("h2")], [_vm(f"v{i}", vcpu=4, ram=12) for i in range(37)]
    near = _rec(_brief(hosts, vms), "RAM đã dùng")
    assert "Dự kiến thêm 1 máy chủ" in near["action"] and "Chưa đủ" not in near["action"]


# --- R-09: every sheet is full -------------------------------------------------------------------------
def _render(html):
    return rp._render_pdf(html)


FILL = 0.85


def test_executive_every_page_at_least_85_percent_full():
    for label, (h, v), hist in (("3 clusters", _fleet(3), None), ("3 clusters + history", _fleet(3), _history()),
                                ("12 clusters", _fleet(12), None), ("12 clusters + history", _fleet(12), _history()),
                                ("30 clusters, 3 bad", _fleet(30, bad=3), None), ("30 clusters, 3 bad + history", _fleet(30, bad=3), _history()),
                                ("1 bad of 6", _fleet(6, bad=1), None), ("6 proposals", _reclaim_fleet(), None),
                                ("6 proposals + history", _reclaim_fleet(), _history()), ("healthy", _fleet(2), None)):
        fills = page_fill(_render(_html(h, v, history=hist)))
        assert len(fills) == 3 and min(fills) >= FILL, (label, [round(f, 2) for f in fills])


def test_executive_every_page_full_with_ai_box():
    big = ai_tasks.box_html({"headline": "Tổng kết ngắn", "points": [{"level": "ok", "text": "Một ý " * 12}] * 5, "decisions": ["Duyệt việc " * 6] * 4})
    small = ai_tasks.box_html({"headline": "Tổng kết ngắn", "points": [{"level": "ok", "text": "Một ý ngắn"}] * 2, "decisions": ["Duyệt việc"]})
    for label, (h, v) in (("3 clusters", _fleet(3)), ("8 clusters, 1 bad", _fleet(8, bad=1)), ("12 clusters", _fleet(12)), ("6 proposals", _reclaim_fleet())):
        for box in (big, small):
            rp.AI_BOX.set(box)
            html = _html(h, v)                                    # the plan reads the box ...
            fills = page_fill(_render(rp._inject_ai_box(html)))   # ... and the endpoint path injects it
            assert len(fills) == 3 and min(fills) >= FILL, (label, [round(f, 2) for f in fills])
    rp.AI_BOX.set(None)


def test_technical_pages_before_the_last_are_full():
    pt = {"cpuPct": 30.0, "ramPct": 40.0, "vmCount": 50, "hostCount": 6}
    summ = lambda label, d: {"label": label, "points": 30, "first": pt, "last": {**pt, "cpuPct": 33.0, "ramPct": 45.0},      # noqa: E731
                             "delta": {"cpuPct": 3.0, "ramPct": 5.0, "vmCount": d, "hostCount": 0}, "peakCpuPct": 35.0, "peakRamPct": 46.0}
    hist = _history()
    hist["overall"]["summary"].update(summ("Toàn bộ", 2))
    hist["groups"] = [{**g, "summary": summ(g["label"], 1)} for g in hist["groups"]]
    for label, (h, v), hs in (("3 clusters", _fleet(3), None), ("12 clusters", _fleet(12), None), ("30 clusters, 3 bad", _fleet(30, bad=3), None),
                              ("6 proposals", _reclaim_fleet(), None), ("healthy", _fleet(2), None),
                              ("12 clusters + history", _fleet(12), hist), ("6 proposals + history", _reclaim_fleet(), hist)):
        fills = page_fill(_render(_tech(h, v, history=hs)))
        assert min(fills[:-1], default=1.0) >= FILL, (label, [round(f, 2) for f in fills])


def test_brief_capacity_line_is_not_safe_when_a_cluster_cannot_lose_a_host():
    # 2 hosts x 100 GB, 120 GB used: 60 % now, 120 % after losing one; overcommit itself is fine
    b = _brief([_host("h1", ram=100), _host("h2", ram=100)], [_vm(f"v{i}", ram=12) for i in range(10)])
    assert b["overall"]["cls"] == "ok"
    assert b["capacityReason"].startswith("1 cluster không chịu được mất 1 host")
    ok = _brief([_host("h1"), _host("h2"), _host("h3")], [_vm("v1")])
    assert ok["capacityReason"] == "overcommit an toàn"
    # a VM idle for a year is clean-up work: a critical finding, but not a capacity one
    idle = _brief([_host("h1"), _host("h2"), _host("h3")], [_vm("v1", lastActivityDays=400)])
    assert idle["counts"]["critical"] == 1 and idle["capacityReason"] == "overcommit an toàn"


def test_history_insights_short_span_and_n1():
    short = rp._history_insights(_history(2, "2026-12-24", "2026-12-25"), 2)
    assert short == ["Mới có 2 ngày dữ liệu, chưa đủ để dự báo."]
    flat = _history(30, "2026-01-01", "2026-02-02")
    flat["groups"] = []
    flat["overall"]["summary"]["delta"] = {"cpuPct": 0, "ramPct": 0}
    assert "chưa tạo áp lực đầu tư" in rp._history_insights(flat)[1]
    assert "vẫn có cluster không chịu được mất 1 host" in rp._history_insights(flat, 2)[1]
    assert not any("chưa tạo áp lực" in t for t in rp._history_insights(flat, 2))
