"""S-02: sizing engine cost basis + "Lý do chọn" wording, `sizing_brief` data, and the parameterised figure / card helpers."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import sizing  # noqa: E402
from app.report_pdf import proposal_card_html, svg_as_is_to_be  # noqa: E402
from app.report_sizing_full import _apply_report_options  # noqa: E402
from app.report_view import customer_view  # noqa: E402
from app.sizing_brief import sizing_brief  # noqa: E402

LIC = 3.5e6
FULL = (300e6, 450e6, 620e6)


def _vms(extra=()):
    rows = [sizing.VmSpec(name=r["name"], qty=r["qty"], vcpu=r["vcpu"], ram_gb=r["ramGB"], disk_gb=r["diskGB"], note=r["note"])
            for r in sizing.TEMPLATE_ROWS]
    return rows + list(extra)


def _profiles(prices=FULL, n=3):
    return [sizing.HostProfile(name=p["name"], sockets=p["sockets"], cores_per_socket=p["coresPerSocket"], ram_gb=p["ramGB"], unit_price=u)
            for p, u in list(zip(sizing.DEFAULT_PROFILES, prices))[:n]]


def _build(prices=FULL, n=3, vms=None, opts=None, **kw):
    r = customer_view(sizing.build_sizing(vms or _vms(), sizing.SizingParams(**kw), _profiles(prices, n)))
    _apply_report_options(r, opts or {})
    return r


def _best(r):
    return r["results"][r["recommendedIndex"]]


# ---- engine: cost basis (S-C1) and wording (S-C4) ---------------------------------------------------------------
def test_missing_hardware_price_is_not_ranked_by_tco():
    r = _build(prices=(300e6, 450e6, None), license_price_per_core=LIC)
    assert r["costBasis"] == "cores"
    assert r["costBasisNote"] == "Có phương án chưa có giá phần cứng — xếp theo số host / core, không theo TCO."
    best = _best(r)
    # before the fix 2×32C / 1 TB (no price, licence-only "TCO" 3,36 tỷ) won; now 144 core beats 192 core
    assert best["profile"]["name"] == "2×24C / 768 GB" and best["advisory"]["license"]["coresTotal"] == 144


def test_all_priced_uses_tco_and_no_note():
    r = _build(license_price_per_core=LIC)
    assert r["costBasis"] == "tco" and r["costBasisNote"] == ""
    assert [x["advisory"]["costs"]["tco"] for x in r["results"][:3]] == [3.44e9, 3.87e9, 5.22e9]


def test_no_prices_at_all_has_no_note():
    r = _build(prices=(None, None, None))
    assert r["costBasis"] == "cores" and r["costBasisNote"] == ""


def test_why_names_the_deciding_criteria_with_numbers_and_the_trade_off():
    r = _build(license_price_per_core=LIC)
    why = r["recommendation"]["why"]
    assert why == ("Lý do chọn: ít host nhất (3 host; 2×16C / 512 GB cần 4 host); cùng số host, TCO 5 năm thấp nhất (3,87 tỷ). "
                   "Ưu tiên ít host (ít rack, điện, cổng mạng, công vận hành); chấp nhận chi phí 5 năm cao hơn 430 triệu "
                   "so với phương án rẻ nhất (2×16C / 512 GB).")
    assert "điểm tổng hợp cao hơn" not in why


def test_why_without_prices_uses_licence_units_and_no_trade_off():
    why = _build(prices=(None, None, None))["recommendation"]["why"]
    assert why == "Lý do chọn: ít host nhất (3 host; 2×16C / 512 GB cần 4 host); cùng số host, số core license thấp nhất (144 core)."


def test_optimize_for_cost_has_no_trade_off():
    why = _build(license_price_per_core=LIC, optimize_for="cost")["recommendation"]["why"]
    assert why.startswith("Lý do chọn: TCO 5 năm thấp nhất (3,44 tỷ)") and "Ưu tiên ít host" not in why


def test_money_txt():
    assert [sizing.money_txt(v) for v in (4.14e9, 3.87e9, 450e6, 1.35e9, 5000)] == ["4,14 tỷ", "3,87 tỷ", "450 triệu", "1,35 tỷ", "5.000"]


# ---- sizing_brief -----------------------------------------------------------------------------------------------
def test_conclusion_cards_match_engine():
    r = _build(license_price_per_core=LIC)
    b = sizing_brief(r, _vms())
    best, c = _best(r), b["conclusion"]
    cards = {x["key"]: x for x in c["cards"]}
    assert c["sentence"] == r["recommendation"]["headline"] and c["level"] == "ok" and not c["noFit"]
    assert cards["hosts"]["raw"] == 3 == best["hostsTotal"] and cards["perHost"]["value"] == "48 core · 768 GB"
    assert round(cards["cpuFail"]["raw"], 1) == round(best["failure"]["cpuPct"], 1) == 27.0
    assert cards["ramFail"]["value"] == "61%" and cards["extraVms"]["raw"] == best["spare"]["extraAvgVms"] == 7
    assert cards["tco"]["raw"] == 3.87e9 and cards["tco"]["value"] == "3,87 tỷ"
    assert "tco" not in {x["key"] for x in sizing_brief(_build(prices=(None, None, None)), _vms())["conclusion"]["cards"]}


def test_waterfall_follows_engine_order():
    r = _build()
    w = sizing_brief(r)["waterfall"]
    assert w["resource"] == "RAM" and w["hosts"] == 3
    steps = {s["key"]: s["value"] for s in w["steps"]}
    assert [s["key"] for s in w["steps"]] == ["demand", "growth", "safety", "round", "redundancy"]
    assert round(steps["demand"], 3) == 1.021 and round(steps["growth"], 3) == 1.226
    assert round(steps["safety"], 3) == round(_best(r)["calc"]["ramHostsRaw"], 3) == 1.532
    assert (steps["round"], steps["redundancy"]) == (2, 3)
    # min_hosts floor and a forced count each add a step
    floor = sizing_brief(_build(min_hosts=5))["waterfall"]["steps"]
    assert [s["key"] for s in floor][-1] == "floor" and floor[-1]["value"] == 5
    forced = sizing_brief(_build(pick_profile="2x24x768", host_override=4))["waterfall"]["steps"]
    assert forced[-1] == {"key": "override", "label": "Người lập chọn thêm host", "value": 4}


def test_options_three_roles_and_merged_columns():
    r = _build(license_price_per_core=LIC)
    o = sizing_brief(r)["options"]
    assert o["basis"] == "tco" and o["cheapestShown"]
    # cheapest (min TCO) and fewest licence (128 core) are the same 4-host option: one column with both labels
    assert [(c["name"], c["roleLabels"]) for c in o["columns"]] == [("2×24C / 768 GB", ["Đề xuất"]), ("2×16C / 512 GB", ["Rẻ nhất", "Ít license nhất"])]
    cheap = o["columns"][1]
    assert (cheap["tco"], cheap["licenseTotal"], cheap["licenseUnit"], cheap["hosts"]) == (3.44e9, 128, "core", 4)
    assert o["why"] == r["recommendation"]["why"] and o["rule"].startswith("Thứ tự chọn: ít host nhất")
    # the suggested (reference) option never becomes a column
    assert all("gợi ý" not in c["name"] and c["name"] in {"2×24C / 768 GB", "2×16C / 512 GB"} for c in o["columns"])


def test_options_without_price_or_with_one_missing_do_not_claim_cheapest():
    for prices, lic in (((None, None, None), None), ((300e6, 450e6, None), LIC)):
        o = sizing_brief(_build(prices=prices, license_price_per_core=lic))["options"]
        assert not o["cheapestShown"] and all("cheapest" not in c["roles"] for c in o["columns"])
        assert o["basis"] == "cores" and o["basisLabel"] == "số core license" and o["basisNote"]
    assert "Có phương án chưa có giá phần cứng" in sizing_brief(_build(prices=(300e6, 450e6, None), license_price_per_core=LIC))["options"]["basisNote"]


def test_single_profile_has_one_column_and_no_cheapest():
    o = sizing_brief(_build(n=1))["options"]
    assert [c["roles"] for c in o["columns"]] == [["recommended"]] and not o["cheapestShown"]


def test_tie_goes_to_recommended_then_name():
    # two identical profiles with the same name-independent numbers: the recommended one holds every role
    profs = [sizing.HostProfile(name="B", sockets=2, cores_per_socket=24, ram_gb=768, unit_price=400e6),
             sizing.HostProfile(name="A", sockets=2, cores_per_socket=32, ram_gb=768, unit_price=400e6)]
    r = customer_view(sizing.build_sizing(_vms(), sizing.SizingParams(), profs))
    o = sizing_brief(r)["options"]
    best = _best(r)["profile"]["name"]
    assert o["columns"][0]["name"] == best and "recommended" in o["columns"][0]["roles"]


def test_socket_licence_unit_proxmox():
    r = _build(prices=(None, None, None), platform="proxmox")
    o = sizing_brief(r)["options"]
    assert o["licenseUnit"] == "socket" and o["columns"][0]["licenseUnit"] == "socket"
    assert o["columns"][0]["licenseTotal"] == 2 * _best(r)["hostsTotal"] and o["basisLabel"] == "số socket license"
    assert "cùng số socket license, điểm tổng hợp cao hơn (90,2 so với 85,9)" in r["recommendation"]["why"]


def test_manual_selection_note():
    b = sizing_brief(_build(pick_profile="2x32x1024", host_override=5))
    o = b["options"]
    assert o["columns"][0]["name"] == "2×32C / 1 TB" and o["columns"][0]["hosts"] == 5
    assert o["selectionNote"] == "Phương án do người lập chọn: 2×32C / 1 TB, 5 host (tính toán 3 host, thêm dư địa)"
    assert sizing_brief(_build())["options"]["selectionNote"] is None


def test_no_fit_and_empty():
    big = sizing.VmSpec(name="HUGE", qty=1, vcpu=500, ram_gb=4000, disk_gb=10)
    b = sizing_brief(_build(vms=_vms([big])))
    assert b["conclusion"]["noFit"] and b["conclusion"]["level"] == "crit" and b["conclusion"]["cards"] == []
    assert b["options"] is None and b["optimizations"] is None and b["waterfall"] is None
    assert "VM lớn nhất" in b["conclusion"]["sentence"]
    e = sizing_brief(_build(vms=[sizing.VmSpec(name="x", qty=0, vcpu=1, ram_gb=1)]))
    assert e["empty"] and e["conclusion"]["sentence"].startswith("Chưa có VM")


def test_assumptions_why_and_if_wrong_only_for_swept_parameters():
    a = {x["key"]: x for x in sizing_brief(_build())["assumptions"]}
    assert list(a) == ["growth", "cpuShare", "ramShare", "redundancy", "safety"] and all(x["why"] for x in a.values())
    assert a["growth"]["ifWrong"] == "Nếu tăng trưởng đạt 75% (thay vì 20%): cần 4 host."
    assert a["cpuShare"]["ifWrong"] == "Nếu chỉ chia sẻ 1 vCPU / thread (thay vì 3): cần 4 host."
    assert a["safety"]["ifWrong"] == "Nếu chỉ dùng tối đa 60% mỗi host (thay vì 80%): cần 4 host."
    assert a["ramShare"]["ifWrong"] is None and a["redundancy"]["ifWrong"] is None
    assert a["cpuShare"]["value"] == "3 vCPU / thread (≈ 6 vCPU / core)"


def test_groups_and_growth():
    b = sizing_brief(_build(), _vms())
    g = b["groups"]
    assert g["total"] == {"count": 20, "vcpu": 124.0, "ramGB": 768.0, "diskGB": 7696.0}
    assert [(x["key"], x["count"]) for x in g["rows"]] == [("S", 2), ("M", 7), ("L", 9), ("XL", 2)]
    assert sizing_brief(_build())["groups"]["total"]["diskGB"] is None
    gr = b["growth"]
    assert gr["installed"] == 3 and gr["points"][0] == {"year": 0, "hosts": 3} and gr["sensitivity"]["growth"]["hosts"][-1] == 4


# ---- optimisation cards (S-C3, S-C5) ----------------------------------------------------------------------------
def _cards(r):
    return {c["key"]: c for c in sizing_brief(r)["optimizations"]["cards"]}


def test_optimisation_cards_have_numbers_and_figures():
    cards = _cards(_build(license_price_per_core=LIC))
    fc, alt = cards["fewer_cores"], cards["cheaper_alt"]
    assert "144 → 96 core" in fc["impact"] and "504 triệu → 336 triệu mỗi năm" in fc["impact"] and "840 triệu sau 5 năm" in fc["impact"]
    assert "chưa gồm chênh lệch phần cứng" in fc["impact"]
    assert fc["visual"] == {"kind": "computed", "unit": "core", "labels": ["Phương án đề xuất", "Phương án thay thế"],
                            "rows": [{"label": "License (core)", "now": 144, "after": 96}], "caption": "2×16C / 768 GB"}
    assert alt["visual"]["unit"] == "đ" and alt["visual"]["rows"][0]["after"] == 3.44e9 and "11%" in alt["meaning"]
    assert svg_as_is_to_be(fc["visual"]) and svg_as_is_to_be(alt["visual"])
    assert "more_ram" not in cards                                   # the pick is not at the limit: no RAM card


def test_no_cheaper_alt_card_without_a_valid_tco_basis():
    assert "cheaper_alt" not in _cards(_build(prices=(300e6, 450e6, None), license_price_per_core=LIC))


def test_more_ram_card_when_at_limit():
    rows = [("PI Data Archive", 2, 16, 64, 2000), ("PI AF Server", 2, 8, 32, 500), ("PI Vision", 2, 8, 32, 300), ("PI Interface", 2, 8, 16, 200),
            ("SETPOINT", 1, 8, 32, 300), ("DC", 2, 4, 16, 200), ("EWS", 2, 16, 48, 500), ("Jump", 2, 11, 16, 200)]
    vms = [sizing.VmSpec(name=a, qty=b, vcpu=c, ram_gb=d, disk_gb=e) for a, b, c, d, e in rows]
    profs = [sizing.HostProfile(name="2×32C / 384 GB", sockets=2, cores_per_socket=32, ram_gb=384, disk_gb=12000)]
    r = customer_view(sizing.build_sizing(vms, sizing.SizingParams(cpu_ratio=4, storage_mode="local", storage_protection_factor=2.0), profs))
    mr = {c["key"]: c for c in sizing_brief(r)["optimizations"]["cards"]}.get("more_ram")
    assert mr and mr["visual"]["unit"] == "%" and mr["visual"]["rows"][0]["now"] > mr["visual"]["rows"][0]["after"]
    assert sizing_brief(r)["conclusion"]["level"] == "warn"            # A3: at the limit = THEO DÕI, not AN TOÀN


def test_hidden_finding_leaves_no_card_and_info_lines_need_numbers():
    r = _build(license_price_per_core=LIC)
    fid = next(f["id"] for f in r["analysis"]["findings"] if "giam-license" in f["id"])
    hidden = _build(license_price_per_core=LIC, opts={"hiddenFindings": [fid]})
    assert "fewer_cores" in _cards(r) and "fewer_cores" not in _cards(hidden) and "cheaper_alt" in _cards(hidden)
    info = {i["key"]: i for i in sizing_brief(_build(license_price_per_core=LIC, license_min_cores_per_socket=32))["optimizations"]["info"]}
    assert info["paddedCores"]["value"] > 0 and "core license không dùng tới" in info["paddedCores"]["text"]
    assert "paddedCores" not in {i["key"] for i in sizing_brief(r)["optimizations"]["info"]}


# ---- shared figure / card helpers (S-C3) ------------------------------------------------------------------------
def test_svg_labels_and_units():
    v = {"kind": "computed", "rows": [{"label": "License", "now": 144, "after": 96}]}
    base = svg_as_is_to_be(v)
    assert "Hiện tại" in base and "Sau khi thực hiện" in base and "giới hạn 100%" in base       # default unchanged
    q = svg_as_is_to_be({**v, "unit": "core", "labels": ["Phương án đề xuất", "Phương án thay thế"]})
    assert "Phương án đề xuất" in q and "Phương án thay thế" in q and "144 core" in q and "96 core" in q and "giới hạn 100%" not in q
    assert "AN TOÀN" in q and "THEO DÕI" in q
    assert "3,87 tỷ" in svg_as_is_to_be({"kind": "computed", "unit": "đ", "rows": [{"label": "", "now": 3.87e9, "after": 3.44e9}]}, labels=("A", "B"))
    assert "4 host" in svg_as_is_to_be({"kind": "computed", "unit": "host", "rows": [{"label": "", "now": 3, "after": 4}]})
    assert svg_as_is_to_be({"kind": "computed", "unit": "core", "rows": [{"label": "", "now": 0, "after": 0}]}) == ""


def test_proposal_card_labels_default_and_custom():
    card = {"priority": "tb", "needsDecision": True, "title": "T", "meaning": "M", "impact": "I", "action": "A", "timeframe": "Q1"}
    d = proposal_card_html(card)
    assert "<b>Tình hình:</b>M" in d and "<b>Ảnh hưởng nếu chưa xử lý:</b>I" in d and "<b>Thời hạn:</b>Q1" in d
    c = proposal_card_html(card, labels={"impact": "Lợi ích", "timeframe": None})
    assert "<b>Lợi ích:</b>I" in c and "Thời hạn" not in c and "<b>Tình hình:</b>M" in c
