"""R-02: Capacity report wording (management brief), reclaim matching and the new report figures."""
import re

from app import capacity, report_pdf as rp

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
    assert b["decision_line"] == "Kỳ này không có quyết định đầu tư. Việc còn lại do chủ hệ thống từng cụm xử lý."
    assert b["points"][0].startswith("Trạng thái: AN TOÀN. CPU dùng ") and b["points"][0].endswith("giới hạn cho phép.")
    assert "{" not in "".join(_texts(b))


def test_brief_has_four_stat_cards_and_no_banned_words():
    hosts = [_host("h1"), _host("h2")]
    vms = [_vm(f"v{i}", vcpu=8, ram=12) for i in range(36)]                       # RAM 432 / 512 = 84 %
    vms += [_vm(f"off{i}", on=False, powerOffDays=90, vcpu=2, ram=4) for i in range(4)]
    b = _brief(hosts, vms)
    assert [s["label"] for s in b["stats"]] == ["Còn chứa thêm", "Chạm giới hạn", "Mất 1 máy chủ", "Thu hồi được"]
    ha = next(s for s in b["stats"] if s["label"] == "Mất 1 máy chủ")
    assert ha["value"] == "0/1 cụm ổn" and ha["sub"] == "1 cụm không đủ chỗ"
    titles = [r["title"] for r in b["recommendations"]]
    assert "1/1 cụm không chịu được mất 1 máy chủ (C1)" in titles
    assert "4 VM không dùng vẫn giữ 8 CPU ảo và 16 GB RAM" in titles
    assert not [t for t in _texts(b) if BANNED.search(t)]


def test_brief_ha_stat_empty_state():
    b = _brief([_host("h1")], [_vm("v1")])
    ha = next(s for s in b["stats"] if s["label"] == "Mất 1 máy chủ")
    assert ha["value"] == "—" and ha["sub"] == "không có cụm từ 2 máy chủ"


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
    assert r["off"] == {"count": 1, "vcpu": 2, "ramGB": 4}
    assert r["on"] == {"count": 1, "vcpu": 8, "ramGB": 16}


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
    assert "Không chịu được mất 1 máy chủ" in rp.cluster_blocks_html(rp.pick_cluster_blocks(rows, ha))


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
