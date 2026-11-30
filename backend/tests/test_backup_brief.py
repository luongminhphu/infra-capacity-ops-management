"""B-02: backup_brief — pure function over hand-made `rep` / `dr` dicts (numbers checked by hand)."""
import re

from app.backup import brief as B


def _rep(**kw):
    rep = {"period": {"days": 7},
           "thresholds": {"storage_warn_pct": 80.0, "storage_crit_pct": 90.0, "coverage_days": 7, "success_target_pct": 95.0,
                          "success_crit_pct": 85.0},
           "kpis": {"jobs": 100, "successRate": 90.0, "copyRate": 96.7},
           "daily": [{"date": f"2026-11-2{i}", "success": 9, "partial": 0, "failed": 1} for i in range(3)],
           "failureGroups": [{"group": "snapshot", "count": 8, "clientCount": 3}, {"group": "client", "count": 2, "clientCount": 1}],
           "clients": [], "storage": [],
           "coverage": {"available": True, "total": 8, "protected": 8, "failing": 0, "unprotected": 0, "pct": 100.0,
                        "byCluster": [], "unprotectedVms": []}}
    rep.update(kw)
    return rep


def _sys(name="Core", crit=1, vms=4, prot=4, imm=4, over=0, drill="ok", hours=2.0):
    return {"id": 1, "name": name, "criticality": crit, "rpoHours": 24.0, "vms": vms, "protected": prot, "immutable": imm,
            "overRpo": over, "level": "ok", "drill": {"level": drill},
            "vmRows": [{"vm": "v", "hoursSince": hours if i < prot else None} for i in range(vms)]}


def _dr(*systems, catalog=10, vcsa=()):
    return {"systems": list(systems), "vcsa": list(vcsa), "summary": {"catalogClients": catalog}}


def _keys(b):
    return [c["key"] for c in b["proposals"]]


def test_system_with_half_the_vms_backed_up_is_not_safe():
    b = B.backup_brief(_rep(), _dr(_sys(vms=4, prot=2, imm=2)))
    assert b["systems"]["counts"] == {"rpoOk": 0, "worm": 1, "drill": 1, "n": 1}
    card = b["proposals"][0]
    assert card["key"] == "sys" and card["needsDecision"] and card["visual"] == {"kind": "target", "now": 1, "nowCls": "crit", "caption": card["visual"]["caption"]}
    assert "2 VM chưa có backup" in card["meaning"] and "Đưa 2 VM" in card["action"]
    assert b["level"] == "crit" and b["stats"][1]["value"] == "0/1"


def test_all_good_system_and_ok_headline():
    b = B.backup_brief(_rep(failureGroups=[]), _dr(_sys()))
    assert b["systems"]["counts"] == {"rpoOk": 1, "worm": 1, "drill": 1, "n": 1}
    assert b["proposals"] == [] and b["level"] == "ok" and b["decisionLine"] == "Kỳ này không có đề xuất cần cho ý kiến."


def test_over_rpo_is_not_safe_even_when_all_vms_have_backup():
    b = B.backup_brief(_rep(), _dr(_sys(prot=4, over=1, hours=30.0)))
    assert b["systems"]["counts"]["rpoOk"] == 0 and "vượt RPO 24 giờ" in b["proposals"][0]["meaning"]
    assert "30 giờ" in b["proposals"][0]["impact"]


def test_proposal_order_is_deterministic_and_capped_at_four():
    cov = {"available": True, "total": 100, "protected": 80, "failing": 0, "unprotected": 20, "pct": 80.0, "byCluster": [],
           "unprotectedVms": [{"vm": "a", "diskGB": 512, "ip": "10.0.0.1"}]}
    store = [{"name": "pool", "usedPct": 95.0, "usedTB": 95.0, "totalTB": 100.0, "daysToFull": 12, "status": "crit"}]
    dr = _dr(_sys(vms=4, prot=2, imm=0, drill="bad"))
    b1 = B.backup_brief(_rep(coverage=cov, storage=store), dr, no_system=0)
    b2 = B.backup_brief(_rep(coverage=cov, storage=store), dr, no_system=0)
    assert _keys(b1) == _keys(b2) == ["sys", "store_crit", "cov", "worm"]      # Q3: sys > store crit > coverage > WORM
    assert b1["moreCount"] == 2                                                 # drill + fail not shown
    assert b1["level"] == "crit"


def test_coverage_visual_is_the_coverage_itself_rising_to_100():
    cov = {"available": True, "total": 100, "protected": 84, "failing": 0, "unprotected": 16, "pct": 84.0, "byCluster": [], "unprotectedVms": []}
    card = next(c for c in B.backup_brief(_rep(coverage=cov), _dr(), no_system=0)["proposals"] if c["key"] == "cov")
    assert card["visual"]["better"] == "high" and card["visual"]["rows"] == [{"label": "VM được bảo vệ", "now": 84.0, "after": 100.0, "nowCls": "warn", "afterCls": "ok"}]


def test_store_visual_counts_gb_of_unprotected_vms():
    cov = {"available": True, "total": 100, "protected": 80, "failing": 0, "unprotected": 20, "pct": 80.0, "byCluster": [],
           "unprotectedVms": [{"vm": "a", "diskGB": 1024}]}
    store = [{"name": "pool", "usedPct": 83.4, "usedTB": 83.4, "totalTB": 100.0, "daysToFull": None, "status": "warn"}]
    b = B.backup_brief(_rep(coverage=cov, storage=store), _dr())
    card = next(c for c in b["proposals"] if c["key"] == "store")
    # used = 83.4 + 1.0 = 84.4 TB; to print under 80 % once rounded the share must be <= 79.4 %: total 84.4 / 0.794 = 106.3 -> +6.3 TB (B-C20)
    assert card["visual"]["addTB"] == 6.3 and "6,3 TB" in card["action"] and "1.024 GB" in card["action"]
    row = card["visual"]["rows"][0]
    assert row["now"] == 83.4 and row["after"] == round(84.4 / 106.3 * 100, 1) == 79.4 and round(row["after"]) < 80
    assert (row["nowCls"], row["afterCls"]) == ("warn", "ok") and card["visual"]["mark"] == 80.0 and "ngưỡng cảnh báo 80%" in card["visual"]["markLabel"]
    assert card["scopeAll"] and "ngày" not in card["meaning"]                  # no daysToFull -> the days sentence is replaced
    assert card["meaning"] == "Đã dùng 83% dung lượng, quá ngưỡng cảnh báo 80%."


def test_store_below_warn_has_no_card():
    store = [{"name": "p", "usedPct": 79.0, "usedTB": 79.0, "totalTB": 100.0, "status": "ok"}]
    assert "store" not in "".join(_keys(B.backup_brief(_rep(storage=store), _dr())))


def test_repeated_failure_visual_is_the_max_remaining_rate():
    b = B.backup_brief(_rep(), _dr())
    card = next(c for c in b["proposals"] if c["key"] == "fail")
    assert card["title"] == "Lỗi lặp lại: không chụp được vm (8 lần, 3 máy)"
    assert "Không chụp được VM chiếm 80% số lần lỗi." == card["meaning"]
    # 90 % succeed; removing 8 of the 10 failures leaves at most 2 % failing -> 98 %
    assert card["visual"] == {"kind": "computed", "better": "high", "target": 100, "caption": card["visual"]["caption"],
                              "rows": [{"label": "Job thành công", "now": 90.0, "after": 98.0, "nowCls": "warn", "afterCls": "ok", "afterLabel": "Tối đa"}]}
    assert card["action"] == "Kiểm snapshot cũ và quyền trên vCenter." and not card["needsDecision"]


def test_worm_needs_decision_only_without_a_worm_store():
    no_store = B.backup_brief(_rep(failureGroups=[]), _dr(_sys(imm=0)))
    c = next(c for c in no_store["proposals"] if c["key"] == "worm")
    assert c["needsDecision"] and "Đầu tư kho lưu trữ WORM" in c["action"]
    other = _sys(name="Other", imm=4)                                            # another system proves a WORM store exists
    has = B.backup_brief(_rep(failureGroups=[]), _dr(_sys(imm=0), other))
    c = next(c for c in has["proposals"] if c["key"] == "worm")
    assert not c["needsDecision"] and "Cấu hình sao bản backup sang kho WORM cho 1 hệ thống" in c["action"]
    assert B.backup_brief(_rep(failureGroups=[]), _dr(_sys(imm=0)), has_worm=True)["proposals"][0]["needsDecision"] is False


def test_drill_owner_and_vcsa_cards():
    cov = _rep()["coverage"] | {"total": 100}
    dr = _dr(_sys(drill="bad"), vcsa=[{"vcenterKey": "vc1", "level": "bad"}, {"vcenterKey": "vc2", "level": "ok"}])
    b = B.backup_brief(_rep(coverage=cov, failureGroups=[]), dr, no_system=60)
    assert _keys(b) == ["drill", "vcsa", "owner"]
    assert b["proposals"][1]["title"] == "Sao lưu cấu hình vCenter vc1 đang lỗi"
    assert b["proposals"][2]["title"] == "60 VM chưa thuộc hệ thống nào" and b["proposals"][2]["visual"] is None
    assert b["vmFigure"]["noSystem"] == 60
    assert "owner" not in _keys(B.backup_brief(_rep(coverage=cov, failureGroups=[]), dr, no_system=60, osc_active=True))


def test_five_empty_cases_make_no_proposal_from_zero_denominators():
    assert B.backup_brief(_rep(), None)["emptyReasons"] == [B.NO_DR_TEXT]
    b = B.backup_brief(_rep(failureGroups=[]), _dr(_sys(vms=4, prot=0, imm=0), catalog=0), no_system=0)   # catalog unread: no sys / WORM verdict
    assert b["emptyReasons"] == [B.NO_CATALOG_TEXT] and b["systems"]["empty"] == B.NO_CATALOG_TEXT and b["proposals"] == []
    assert b["stats"][1]["value"] == "—" and b["stats"][2]["value"] == "—"
    b = B.backup_brief(_rep(failureGroups=[]), _dr(_sys(crit=3)))
    assert b["emptyReasons"] == [B.NO_SYSTEMS_TEXT] and b["systems"]["counts"]["n"] == 0 and b["proposals"] == []
    b = B.backup_brief(_rep(failureGroups=[], coverage={"available": False}), _dr(_sys()))
    assert b["emptyReasons"] == [B.NO_VM_TEXT] and b["stats"][0]["value"] == "—" and b["vmFigure"]["total"] is None
    assert not any(c["key"] in ("cov", "owner") for c in b["proposals"])
    b = B.backup_brief(_rep(kpis={"jobs": 0}, failureGroups=[], daily=[]), _dr(_sys()))
    assert b["level"] == "empty" and b["headline"].startswith("Chưa đủ dữ liệu backup để đánh giá (") and b["stats"][3]["value"] == "—"
    assert b["trend"] == []


def test_system_without_vms_is_not_judged():
    b = B.backup_brief(_rep(), _dr(_sys(vms=0, prot=0)))
    assert b["systems"]["counts"]["n"] == 0 and b["emptyReasons"] == [B.NO_SYSTEMS_TEXT]


def test_owner_scope_flags_server_wide_parts():
    store = [{"name": "p", "usedPct": 85.0, "usedTB": 85.0, "totalTB": 100.0, "status": "warn"}]
    b = B.backup_brief(_rep(storage=store), _dr(), osc_active=True)
    assert b["scopeAllLabel"] == "toàn hệ thống backup" and b["details"]["failuresScopeAll"] and b["details"]["storageScopeAll"]
    assert b["stats"][3]["scopeAll"] and not b["stats"][0]["scopeAll"]
    assert all(c["scopeAll"] for c in b["proposals"] if c["key"] in ("store", "fail"))
    assert B.backup_brief(_rep(), _dr())["scopeAllLabel"] is None


def test_trend_needs_three_days_and_counts_partial_as_success():
    b = B.backup_brief(_rep(), _dr())
    assert [t["pct"] for t in b["trend"]] == [90.0] * 3
    assert B.backup_brief(_rep(daily=_rep()["daily"][:2]), _dr())["trend"] == []


def test_details_clusters_lowest_first_and_owner_tasks():
    cov = _rep()["coverage"] | {"byCluster": [{"cluster": "A", "pct": 90.0}, {"cluster": "B", "pct": 50.0}],
                                "unprotectedVms": [{"vm": f"vm{i}", "diskGB": i, "ip": f"10.0.0.{i}"} for i in range(8)]}
    clients = [{"client": "c1", "ip": "10.1.1.1", "status": "crit"}, {"client": "c2", "status": "ok"}]
    b = B.backup_brief(_rep(coverage=cov, clients=clients), _dr())
    assert [c["cluster"] for c in b["details"]["byCluster"]] == ["B", "A"]
    t = b["details"]["ownerTasks"]
    assert [x["name"] for x in t] == ["vm7", "vm6", "vm5", "vm4", "vm3", "c1"] and t[0]["ip"] == "10.0.0.7" and t[-1]["ip"] == "10.1.1.1"
    assert b["details"]["failures"][0] == {"group": "snapshot", "cause": "Không chụp được VM", "action": "Kiểm snapshot cũ và quyền trên vCenter",
                                           "count": 8, "clients": 3, "share": 80.0}


def test_unknown_failure_group_falls_back_to_other():
    b = B.backup_brief(_rep(failureGroups=[{"group": "zzz", "count": 5, "clientCount": 2}]), _dr())
    assert b["details"]["failures"][0]["cause"] == "Lỗi khác"


def test_no_forbidden_word_in_template_strings():
    """Template text (not data) must not use the NetBackup vocabulary of B-01 §0 (RPO / RTO / WORM / job stay)."""
    bad = re.compile(r"\b(client|policy|schedule|storage unit|disk pool|HWM|high-water|status code|SLP|bpcd|vnetd|1556)\b", re.I)
    cov = {"available": True, "total": 100, "protected": 50, "failing": 0, "unprotected": 50, "pct": 50.0, "byCluster": [],
           "unprotectedVms": [{"vm": "a", "diskGB": 100}]}
    store = [{"name": "p", "usedPct": 95.0, "usedTB": 95.0, "totalTB": 100.0, "daysToFull": 5, "status": "crit"}]
    dr = _dr(_sys(vms=4, prot=2, imm=0, drill="bad"), vcsa=[{"vcenterKey": "vc1", "level": "crit"}])
    b = B.backup_brief(_rep(coverage=cov, storage=store, failureGroups=[{"group": g, "count": 1, "clientCount": 1} for g in B.CAUSE]), dr,
                       no_system=90)
    texts = [b["headline"], b["decisionLine"]]
    for c in B.CAUSE.values():
        texts += list(c)
    for g in B.CAUSE:
        texts += [x["action"] + x["cause"] for x in B.backup_brief(_rep(failureGroups=[{"group": g, "count": 1, "clientCount": 1}]), _dr())["details"]["failures"]]
    for c in b["proposals"] + B.backup_brief(_rep(coverage=cov), dr, no_system=90)["proposals"]:
        texts += [c["title"].replace("vCenter vc1", ""), c["meaning"], c["impact"], c["action"], c["timeframe"]]
    texts += [B.NO_SYSTEMS_TEXT, B.NO_CATALOG_TEXT, B.NO_VM_TEXT, B.NO_DR_TEXT]
    for t in texts:
        assert not bad.search(t), t


# ---------------------------------------------------------------------------
# B-06 (Gate 2): B-C10, B-C12, B-C13, B-C14, B-C16..B-C20
# ---------------------------------------------------------------------------
def _cov(total=100, failing=0, unprot=0, disk=100):
    prot = total - failing - unprot
    return {"available": True, "total": total, "protected": prot, "failing": failing, "unprotected": unprot, "pct": round(prot * 100.0 / total, 1),
            "byCluster": [], "unprotectedVms": [{"vm": f"u{i}", "diskGB": disk} for i in range(unprot)],
            "failingVms": [{"vm": f"f{i}", "diskGB": disk} for i in range(failing)]}


def test_failing_vms_join_the_coverage_card_and_figure_counts_both():                    # B-C10
    b = B.backup_brief(_rep(coverage=_cov(100, failing=12, unprot=5)), _dr(), no_system=0)
    card = next(c for c in b["proposals"] if c["key"] == "cov")
    assert card["title"] == "17 VM đang chạy chưa có bản backup dùng được: 5 chưa có lịch, 12 đang lỗi"
    assert "5 VM" in card["meaning"] and "12 VM có job nhưng chưa backup thành công" in card["meaning"] and "xử lý lỗi của 12 VM" in card["action"]
    assert card["visual"]["rows"][0]["now"] == 83.0 and card["visual"]["rows"][0]["after"] == 100.0       # 100 % needs both groups fixed
    assert b["vmFigure"]["failing"] == 12 and b["vmFigure"]["unprotected"] == 5 and b["stats"][0]["sub"].endswith("12 đang lỗi")
    only_fail = B.backup_brief(_rep(coverage=_cov(100, failing=3)), _dr(), no_system=0)["proposals"]
    assert "3 VM đang chạy chưa có bản backup dùng được: 0 chưa có lịch, 3 đang lỗi" in only_fail[0]["title"]   # a card exists with failing alone


def test_job_rate_82_has_one_level_on_tile_and_figure():                                  # B-C12
    b = B.backup_brief(_rep(kpis={"jobs": 100, "successRate": 82.0, "copyRate": None}), _dr(), no_system=0)
    card = next(c for c in b["proposals"] if c["key"] == "fail")
    tile = next(s for s in b["stats"] if s["key"] == "ok")
    row = card["visual"]["rows"][0]
    assert tile["level"] == row["nowCls"] == "bad"                                        # 82 < 85 (crit line): same level everywhere
    assert B._rate_level(87.0, {"success_target_pct": 95.0, "success_crit_pct": 85.0}) == row["afterCls"] == "warn" or row["afterCls"] in ("ok", "warn")
    from app.report_pdf import svg_as_is_to_be
    assert re.search(r"82%\s*<tspan[^>]*>CẢNH BÁO", svg_as_is_to_be(card["visual"]))


def test_store_at_90_percent_is_drawn_over_the_limit_with_the_warn_mark():                # B-C12
    store = [{"name": "pool", "usedPct": 90.0, "usedTB": 90.0, "totalTB": 100.0, "daysToFull": 20, "status": "crit"}]
    card = next(c for c in B.backup_brief(_rep(storage=store), _dr())["proposals"] if c["key"] == "store_crit")
    assert card["visual"]["rows"][0]["nowCls"] == "crit"
    from app.report_pdf import svg_as_is_to_be
    svg = svg_as_is_to_be(card["visual"])
    assert re.search(r"90%\s*<tspan[^>]*>VƯỢT NGƯỠNG", svg) and "ngưỡng cảnh báo 80%" in svg


def test_target_figure_level_follows_the_card_not_always_over_the_limit():                # B-C20
    sys_ = [_sys(vms=4, prot=4, imm=0, drill="bad")]
    b = B.backup_brief(_rep(), _dr(*sys_))
    drill = next(c for c in b["allProposals"] if c["key"] == "drill")
    worm = next(c for c in b["allProposals"] if c["key"] == "worm")
    assert drill["visual"]["nowCls"] == "warn" and not drill["needsDecision"]
    assert worm["visual"]["nowCls"] == "bad" and worm["needsDecision"]                    # no WORM store anywhere: an investment decision


def test_system_wording_never_says_safe_and_impact_names_the_vms():                       # B-C13 / B-C20
    b = B.backup_brief(_rep(), _dr(_sys(vms=4, prot=2, imm=2)))
    card = b["proposals"][0]
    assert "chưa đạt RPO" in card["title"] and "an toàn" not in card["title"].lower() and "an toàn" not in b["headline"]
    assert card["impact"] == "Sự cố lúc này sẽ mất toàn bộ dữ liệu của 2 VM chưa có backup."


def test_without_dr_data_the_brief_has_no_system_tiles_and_no_dr_reason():               # B-C14
    b = B.backup_brief(_rep(), None, with_dr=False)
    assert [s["key"] for s in b["stats"]] == ["cov", "ok"] and b["emptyReasons"] == [] and b["systems"]["empty"] is None and not b["systems"]["read"]
    failed = B.backup_brief(_rep(), None)                                                   # a failed read says so
    assert [s["key"] for s in failed["stats"]] == ["cov", "sys", "worm", "ok"] and B.NO_DR_TEXT in failed["emptyReasons"]
    assert failed["stats"][1]["sub"] == "chưa đọc được dữ liệu khôi phục" and failed["systems"]["empty"] == B.NO_DR_TEXT
    assert B.backup_brief(_rep(), _dr(catalog=0))["stats"][1]["sub"] == "chưa đọc được danh mục backup"
    assert B.backup_brief(_rep(), _dr())["stats"][1]["sub"] == "chưa khai hệ thống mức 1–2"


def test_coverage_days_reach_the_vm_figure():                                            # B-C16
    rep = _rep()
    rep["thresholds"]["coverage_days"] = 14
    assert B.backup_brief(rep, _dr())["vmFigure"]["days"] == 14
    assert "14 ngày" in B.backup_brief(rep, _dr())["stats"][0]["sub"]


def test_store_now_level_is_the_status_of_the_storage_table():
    store = [{"name": "p", "usedPct": 85.0, "usedTB": 85.0, "totalTB": 100.0, "daysToFull": 5, "status": "crit"}]   # short forecast: crit in the table
    card = next(c for c in B.backup_brief(_rep(storage=store), _dr())["proposals"] if c["key"] == "store")
    assert card["visual"]["rows"][0]["nowCls"] == "crit"
