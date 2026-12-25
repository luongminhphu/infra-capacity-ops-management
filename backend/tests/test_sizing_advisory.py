"""Unit tests for the sizing engine + advisory layer (pure Python, no DB)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import sizing  # noqa: E402


def _vms():
    vms = [sizing.VmSpec(name=r["name"], qty=r["qty"], vcpu=r["vcpu"], ram_gb=r["ramGB"], disk_gb=r["diskGB"], note=r["note"])
           for r in sizing.TEMPLATE_ROWS]
    vms.append(sizing.VmSpec(name="DB-BIG", qty=1, vcpu=32, ram_gb=384, disk_gb=4000, note="Oracle"))
    return vms


def _profiles(prices=(300e6, 450e6, 620e6)):
    return [sizing.HostProfile(name=p["name"], sockets=p["sockets"], cores_per_socket=p["coresPerSocket"], ram_gb=p["ramGB"], unit_price=u)
            for p, u in zip(sizing.DEFAULT_PROFILES, prices)]


def test_analysis_shape_and_workload():
    r = sizing.build_sizing(_vms(), sizing.SizingParams(), _profiles())
    a = r["analysis"]
    assert sum(b["count"] for b in a["workload"]["sizeBuckets"]) == r["demand"]["vmCount"]
    assert a["workload"]["character"] == "memory"
    assert a["workload"]["largestVm"]["name"] == "DB-BIG"
    assert "DB-BIG" in a["workload"]["dbLike"]
    assert a["readiness"] in ("ok", "warn", "crit")
    assert a["nextSteps"]
    for res in r["results"]:
        sc = res["advisory"]["scores"]
        assert set(sc) == {ax["key"] for ax in a["scoreAxes"]}
        assert all(0 <= v <= 100 for v in sc.values())


def test_license_minimum_cores_per_socket():
    prof = [sizing.HostProfile(name="2x12C", sockets=2, cores_per_socket=12, ram_gb=512)]
    r = sizing.build_sizing(_vms(), sizing.SizingParams(license_price_per_core=1000.0), prof)
    lic = r["results"][0]["advisory"]["license"]
    hosts = r["results"][0]["hostsTotal"]
    assert lic["coresPerHost"] == 32  # 2 sockets x max(16, 12)
    assert lic["paddedCores"] == 8 * hosts
    assert lic["yearlyCost"] == 1000.0 * 32 * hosts
    assert any(f["area"] == "License" for f in r["analysis"]["findings"])


def test_tco_and_optimize_for_cost():
    params_h = sizing.SizingParams(license_price_per_core=3.5e6)
    params_c = sizing.SizingParams(license_price_per_core=3.5e6, optimize_for="cost")
    rh = sizing.build_sizing(_vms(), params_h, _profiles())
    rc = sizing.build_sizing(_vms(), params_c, _profiles())
    best_h = rh["results"][rh["recommendedIndex"]]
    best_c = rc["results"][rc["recommendedIndex"]]
    assert best_h["hostsTotal"] == min(x["hostsTotal"] for x in rh["results"])
    assert best_c["advisory"]["costs"]["tco"] == min(x["advisory"]["costs"]["tco"] for x in rc["results"])
    c = best_c["advisory"]["costs"]
    assert c["tco"] == c["hardware"] + c["license"]


def test_sensitivity_is_monotonic_in_growth():
    r = sizing.build_sizing(_vms(), sizing.SizingParams(), _profiles())
    for s in r["analysis"]["sensitivity"]["growth"]["series"]:
        assert s["hosts"] == sorted(s["hosts"])


def test_projection_flags_expansion_year():
    r = sizing.build_sizing(_vms(), sizing.SizingParams(annual_growth_pct=40, horizon_years=5), _profiles())
    pr = r["analysis"]["projection"]
    assert len(pr["points"]) == 6
    assert pr["expandYear"] is not None
    assert pr["points"][pr["expandYear"]]["hosts"] > pr["installed"]


def test_no_redundancy_is_critical_and_numa_wide_vm_warned():
    vms = [sizing.VmSpec(name="BIG", qty=2, vcpu=24, ram_gb=256)]
    prof = [sizing.HostProfile(name="2x16C", sockets=2, cores_per_socket=16, ram_gb=512)]
    r = sizing.build_sizing(vms, sizing.SizingParams(redundancy=0), prof)
    sev = {(f["severity"], f["area"]) for f in r["analysis"]["findings"]}
    assert ("critical", "Chịu lỗi") in sev
    assert ("warning", "NUMA") in sev
    assert r["analysis"]["readiness"] == "crit"


def test_empty_request():
    r = sizing.build_sizing([], sizing.SizingParams(), _profiles())
    assert r["recommendedIndex"] is None
    assert r["analysis"]["findings"] == []
    assert r["analysis"]["sensitivity"] is None


def test_pdf_html_renders_all_sections():
    from app import report_sizing
    html = report_sizing.render_sizing_html(_vms(), sizing.SizingParams(license_price_per_core=3.5e6), _profiles(),
                                            customer_name="ACME", prepared_org="Partner", document_code="SZ-1")
    for sec in ("sec-summary", "sec-scope", "sec-demand", "sec-options", "sec-design", "sec-scale", "sec-risks", "sec-plan", "app-vms"):
        assert f'id="{sec}"' in html
    assert "ACME" in html and "Partner" in html and "<svg" in html
    brief = report_sizing.render_sizing_html(_vms(), sizing.SizingParams(), _profiles(), detail="brief")
    # S-03: detail="brief" is the new 2-4 sheet proposal (report_sizing_brief), not the full template with fewer sections
    assert "sec-demand" not in brief and 'class="sheet"' in brief and "sec-summary" not in brief


def test_custom_thresholds_change_findings_and_classification():
    from app.sizing_advisory import AdvisoryThresholds
    base = sizing.build_sizing(_vms(), sizing.SizingParams(), _profiles())
    assert base["analysis"]["workload"]["character"] == "memory"
    assert any(f["area"] == "Cân đối tài nguyên" and f["severity"] == "warning" for f in base["analysis"]["findings"])

    th = {"memory_min_gb_per_vcpu": 10, "stranded_warn_pct": 90, "db_keywords": "oracle"}
    r = sizing.build_sizing(_vms(), sizing.SizingParams(advisory=th), _profiles())
    a = r["analysis"]
    assert a["workload"]["character"] == "balanced"
    assert a["workload"]["dbLike"] == ["DB-BIG"]
    assert not any(f["area"] == "Cân đối tài nguyên" and f["severity"] == "warning" for f in a["findings"])
    assert a["thresholds"]["stranded_warn_pct"] == 90
    assert r["params"]["advisory"]["memory_min_gb_per_vcpu"] == 10
    # unknown keys ignored, dataclass instance accepted
    assert AdvisoryThresholds.from_any({"nope": 1}).stranded_warn_pct == 35
    assert sizing.SizingParams(advisory=AdvisoryThresholds(cluster_info_hosts=2)).advisory.cluster_info_hosts == 2


def test_cluster_size_threshold():
    vms = [sizing.VmSpec(name="APP", qty=10, vcpu=4, ram_gb=16)]
    prof = [sizing.HostProfile(name="small", sockets=1, cores_per_socket=16, ram_gb=64)]
    r = sizing.build_sizing(vms, sizing.SizingParams(advisory={"cluster_info_hosts": 2, "cluster_warn_hosts": 3}), prof)
    assert any(f["area"] == "Kiến trúc" and f["severity"] == "warning" for f in r["analysis"]["findings"])


def test_excel_dashboard_workbook():
    from app import excel_sizing
    rows = [dict(r) for r in sizing.TEMPLATE_ROWS]
    res = sizing.build_sizing(_vms(), sizing.SizingParams(license_price_per_core=3.5e6), _profiles())
    wb = excel_sizing.build_workbook(res, rows, {"customerName": "ACME", "preparedOrg": "Partner"})
    assert wb.sheetnames[0] == "Dashboard" and wb.sheetnames[-1] == "Dữ liệu biểu đồ"
    assert len(wb["Dashboard"]._charts) == 7
    assert "Giả định & ngưỡng" in wb.sheetnames and "Danh sách VM" in wb.sheetnames
    # minimal input (no prices, no analysis extras) must still build
    small = sizing.build_sizing([sizing.VmSpec(name="x", qty=1, vcpu=2, ram_gb=4)], sizing.SizingParams(), _profiles((None, None, None)))
    excel_sizing.build_workbook(small, [{"name": "x", "qty": 1, "vcpu": 2, "ramGB": 4, "diskGB": 0}], {})


# --- Scenario from a real review (AVEVA PI on vSAN): 16 VM · 158 vCPU · 512 GB · 12 100 GB ----------------
def _pi_case(**kw):
    rows = [("PI Data Archive", 2, 16, 64, 2000, "primary/secondary"), ("PI AF Server", 2, 8, 32, 500, ""),
            ("PI Vision", 2, 8, 32, 300, ""), ("PI Interface", 2, 8, 16, 200, ""), ("SETPOINT Connector Node", 1, 8, 32, 300, ""),
            ("Domain Controller", 2, 4, 16, 200, "AD DS"), ("Backup Server", 1, 8, 32, 4000, "Veeam"),
            ("EWS VM", 2, 16, 48, 500, "EWS VM: engineering"), ("Jump Host", 2, 11, 16, 200, "")]
    vms = [sizing.VmSpec(name=a, qty=b, vcpu=c, ram_gb=d, disk_gb=e, note=f) for a, b, c, d, e, f in rows]
    priced = "license_price_per_core" in kw
    profs = [sizing.HostProfile(name="2×32C / 384 GB", sockets=2, cores_per_socket=32, ram_gb=384, disk_gb=12000, unit_price=600e6 if priced else None),
             sizing.HostProfile(name="2×32C / 512 GB", sockets=2, cores_per_socket=32, ram_gb=512, disk_gb=12000, unit_price=650e6 if priced else None)]
    base = dict(cpu_ratio=4, growth_pct=15, storage_mode="local", storage_overhead_pct=15, storage_protection_factor=2.0)
    base.update(kw)
    return sizing.build_sizing(vms, sizing.SizingParams(**base), profs)


def test_tight_option_is_not_recommended_and_flagged():
    r = _pi_case()
    by = {x["profile"]["name"]: x for x in r["results"]}
    tight, roomy = by["2×32C / 384 GB"], by["2×32C / 512 GB"]
    assert tight["failure"]["atLimit"] and round(tight["failure"]["ramPct"]) == 80 and tight["spare"]["extraAvgVms"] == 0
    assert roomy["recommended"] and round(roomy["failure"]["ramPct"]) == 59 and roomy["spare"]["extraAvgVms"] == 6
    assert abs(roomy["vcpuPerCore"] - 158 * 1.15 / 192) < 1e-6
    assert "sát ngưỡng" in r["recommendation"]["why"]


def test_fewer_core_variant_suggested_but_not_recommended():
    r = _pi_case()
    sug = [x for x in r["results"] if x.get("suggested")]
    assert any(x["profile"]["coresPerSocket"] == 16 and x["advisory"]["license"]["coresTotal"] == 96 for x in sug)
    assert all(not x["recommended"] and x["rank"] is None for x in sug)


def test_workload_specific_rules():
    r = _pi_case()
    wl = r["analysis"]["workload"]
    assert "PI Data Archive" in wl["dbLike"]
    assert wl["dcCount"] == 2 and wl["backupVms"] == ["Backup Server"]
    titles = " | ".join(f["title"] for f in r["analysis"]["findings"])
    assert "Domain Controller" in titles and "backup" in titles.lower()
    assert "vSAN 3 host" in titles and "Dự trữ dung lượng vSAN" in titles and "HA cần lưu trữ dùng chung" in titles


def test_expand_text_consistent():
    r = _pi_case(annual_growth_pct=40, horizon_years=4)
    pr = r["analysis"]["projection"]
    assert pr["expandYear"] is not None
    assert f"cần mở rộng trước năm thứ {pr['expandYear']}" in r["analysis"]["expandText"] or "ngay trong năm thứ 1" in r["analysis"]["expandText"]
    assert any(r["analysis"]["expandText"] == f["detail"] for f in r["analysis"]["findings"])


def test_full_report_structure_and_vn_numbers():
    from app import report_sizing_full
    r = _pi_case()
    vms = [sizing.VmSpec(name="PI Data Archive", qty=2, vcpu=16, ram_gb=64, disk_gb=2000)]
    html = report_sizing_full.render_full_html(vms, sizing.SizingParams(storage_mode="local", storage_protection_factor=2.0),
                                               [sizing.HostProfile(name="2×32C / 512 GB", sockets=2, cores_per_socket=32, ram_gb=512, disk_gb=12000)],
                                               customer_name="CMC", customer_contact="Ms. Hung", prepared_org="ioBox Solutions",
                                               version="1.1", approved_by="B", document_code="X-1")
    for sec in ("sec-summary", "sec-scope", "sec-demand", "sec-options", "sec-design", "sec-scale", "sec-risks", "sec-plan",
                "sec-method", "app-vms", "app-glossary"):
        assert f'id="{sec}"' in html
    assert "Ngưỡng đánh giá" not in html and "app-thresholds" not in html
    assert "ioBox Solutions · Đề xuất cấu hình máy chủ – CMC" in html and "Ms. Hung" in html and "Phiên bản 1.1" in html
    assert "radar" not in html.lower() or "svg_radar" not in html
    assert not hasattr(report_sizing_full, "vn")  # engine text is vi-VN already, no separator swap in the report
    assert report_sizing_full._clean_note("EWS VM", "EWS VM: Engineering") == "Engineering"
    assert r["results"]


def test_platform_vocabulary_and_licensing():
    from app import platforms, report_sizing_full
    vms = [sizing.VmSpec(name="APP", qty=6, vcpu=8, ram_gb=32, disk_gb=200), sizing.VmSpec(name="Domain Controller", qty=2, vcpu=2, ram_gb=8)]
    prof = [sizing.HostProfile(name="2×16C / 512 GB", sockets=2, cores_per_socket=16, ram_gb=512, disk_gb=8000)]
    for key in platforms.PLATFORMS:
        pf = platforms.PLATFORMS[key]
        p = sizing.SizingParams(platform=key, storage_mode="local", storage_protection_factor=2.0,
                                license_min_cores_per_socket=pf["license_min_per_socket"], reserve_ram_gb=pf["reserve"]["ram_gb"])
        r = sizing.build_sizing(vms, p, prof)
        best = r["results"][r["recommendedIndex"]]
        lic = best["advisory"]["license"]
        assert lic["unit"] == pf["license_unit"]
        html = report_sizing_full.render_full_html(vms, p, prof, customer_name="X")
        text = " ".join(f["action"] + f["detail"] + f["title"] for f in r["analysis"]["findings"])
        if key != "vmware":
            # no VMware product names leak into other platforms' advice or design section
            assert "vSphere" not in text and "vSAN" not in text and "DRS" not in text.replace("DRS tách", "")
            design = html[html.index('id="sec-design"'):html.index('id="sec-scale"')]
            assert "ESXi" not in design and "vCenter" not in design and "vSAN" not in design
        if key != "generic":
            assert pf["hypervisor"] in html and pf["hci_short"] in html
    # licence units
    hp = sizing.build_sizing(vms, sizing.SizingParams(platform="proxmox"), prof)
    assert hp["results"][0]["advisory"]["license"]["coresTotal"] == 2 * hp["results"][0]["hostsTotal"]  # sockets
    hv = sizing.build_sizing(vms, sizing.SizingParams(platform="hyperv", license_min_cores_per_socket=8),
                             [sizing.HostProfile(name="1×8C", sockets=1, cores_per_socket=8, ram_gb=256)])
    assert hv["results"][0]["advisory"]["license"]["coresPerHost"] == 16  # Windows Server: min 16 core / host
    # Nutanix CVM reserve too low → warning
    nx = sizing.build_sizing(vms, sizing.SizingParams(platform="nutanix", reserve_ram_gb=16), prof)
    assert any(f["area"] == "Nền tảng" for f in nx["analysis"]["findings"])


# --- Adjustments after the calculation ---------------------------------------------------------------------
def test_manual_option_and_host_override():
    auto = _pi_case()
    assert not auto["selection"]["manual"]
    r = _pi_case(pick_profile="2x32x384", host_override=4)
    best = r["results"][r["recommendedIndex"]]
    assert best["profile"]["name"] == "2×32C / 384 GB" and best["hostsTotal"] == 4 and best["hostsComputed"] == 3
    assert best["hostsForced"] and round(best["failure"]["ramPct"]) < 80 and best["spare"]["extraAvgVms"] > 0
    assert r["analysis"]["projection"]["installed"] == 4
    assert r["selection"]["changedOption"] and r["selection"]["changedHosts"]
    assert r["recommendation"]["why"].startswith("Người lập điều chỉnh")
    # host override never lowers the computed count
    low = _pi_case(host_override=1)
    assert low["results"][low["recommendedIndex"]]["hostsTotal"] == 3
    # a suggested option can be promoted
    v = _pi_case(pick_profile="2x16x512")
    vb = v["results"][v["recommendedIndex"]]
    assert vb["profile"]["coresPerSocket"] == 16 and not vb.get("suggested")
    # unknown key falls back to the automatic pick
    u = _pi_case(pick_profile="9x9x9")
    assert u["results"][u["recommendedIndex"]]["profile"]["name"] == "2×32C / 512 GB"


def test_customer_view_hides_preparation_trail():
    """Reports read as one recommendation: no manual-override wording, chosen option ranked #1,
    no "(gợi ý)" suffixes."""
    from app.report_view import customer_view
    raw = _pi_case(pick_profile="2x32x384", host_override=4)
    cv = customer_view(raw)
    assert raw["recommendation"]["why"].startswith("Người lập điều chỉnh")  # UI keeps the trail
    assert cv["recommendation"]["why"] == ""
    best = cv["results"][cv["recommendedIndex"]]
    assert best["rank"] == 1
    ranks = sorted(r["rank"] for r in cv["results"] if r["rank"] is not None)
    assert ranks == list(range(1, len(ranks) + 1))
    assert not any("(gợi ý)" in r["profile"]["name"] for r in cv["results"])


def test_reports_have_no_customisation_wording():
    import io
    from openpyxl import load_workbook
    from app import excel_sizing, report_sizing_full
    vms = [sizing.VmSpec(name="APP", qty=20, vcpu=8, ram_gb=64, disk_gb=200)]
    prof = [sizing.HostProfile(name="2×32C / 384 GB", sockets=2, cores_per_socket=32, ram_gb=384),
            sizing.HostProfile(name="2×32C / 512 GB", sockets=2, cores_per_socket=32, ram_gb=512)]
    params = sizing.SizingParams(pick_profile="2x32x384", host_override=6)
    banned = ["người lập", "Người lập điều chỉnh", "phương án tự động", "gợi ý", "theo lựa chọn", "Đã điều chỉnh"]
    # S-03: the `compact` variant of the full template is gone (the short proposal has its own renderer, tested in test_sizing_report.py,
    # where the hand-picked option is stated on purpose — decision S-C12)
    html = report_sizing_full.render_full_html(vms, params, prof, report_options={"note": "N1", "selectionNote": "Đồng bộ với hạ tầng hiện có."})
    body = html.split("<body", 1)[-1]
    for w in banned:
        assert w not in body, w
    assert "Đồng bộ với hạ tầng hiện có." in body
    wb = excel_sizing.build_workbook(sizing.build_sizing(vms, params, prof), [], {})
    buf = io.BytesIO()
    wb.save(buf)
    text = " ".join(str(c.value) for ws in load_workbook(io.BytesIO(buf.getvalue())).worksheets
                    for row in ws.iter_rows() for c in row if c.value is not None)
    for w in banned:
        assert w not in text, w


def test_report_options_sections_and_content():
    from app import report_sizing_full
    r = _pi_case()
    fid = next(f["id"] for f in r["analysis"]["findings"] if f["area"] == "Sao lưu")
    assert fid == _pi_case(cpu_ratio=3)["analysis"]["findings"][[f["area"] for f in _pi_case(cpu_ratio=3)["analysis"]["findings"]].index("Sao lưu")]["id"]
    vms = [sizing.VmSpec(name="Backup Server", qty=1, vcpu=8, ram_gb=32, disk_gb=4000, note="Veeam"),
           sizing.VmSpec(name="APP", qty=4, vcpu=8, ram_gb=32, disk_gb=200)]
    prof = [sizing.HostProfile(name="2×16C / 512 GB", sockets=2, cores_per_socket=16, ram_gb=512)]
    opts = {"sections": {"scope": False, "bom": False, "glossary": False, "scores": False},
            "headline": "Câu kết luận riêng.", "note": "Ghi chú A\nGhi chú B", "selectionNote": "Theo hợp đồng khung.",
            "hiddenFindings": [fid], "extraFindings": [{"severity": "critical", "area": "Mạng", "title": "Thiếu switch 25GbE"}]}
    html = report_sizing_full.render_full_html(vms, sizing.SizingParams(), prof, report_options=opts)
    assert 'id="sec-scope"' not in html and 'id="app-glossary"' not in html and "BOM sơ bộ" not in html and "Bảng điểm" not in html
    assert "Câu kết luận riêng." in html and "Ghi chú A<br/>Ghi chú B" in html and "Thiếu switch 25GbE" in html
    assert "Máy chủ backup chạy chung cluster" not in html
    assert "CẦN XỬ LÝ RỦI RO" in html  # readiness recomputed from the printed findings (custom critical)
    assert 'Phụ lục A. Danh sách máy ảo' in html and 'id="sec-demand"><div class="section-title"><span class="sec-num">2</span>' in html


# --- 5-year TCO with warranty extension ----------------------------------------------------------------------
def _priced(**kw):
    vms = [sizing.VmSpec(name="APP", qty=10, vcpu=8, ram_gb=32, disk_gb=200)]
    prof = [sizing.HostProfile(name="A", sockets=2, cores_per_socket=16, ram_gb=512, unit_price=500.0)]
    return sizing.build_sizing(vms, sizing.SizingParams(license_price_per_core=10.0, **kw), prof)


def test_tco_yearly_amount_mode():
    r = _priced(warranty_ext_values=[20.0, 25.0])
    c = r["results"][0]["advisory"]["costs"]
    hosts, cores = r["results"][0]["hostsTotal"], r["results"][0]["advisory"]["license"]["coresTotal"]
    assert c["years"] == 5 and c["warrantyIncludedYears"] == 3 and len(c["yearly"]) == 5
    y = c["yearly"]
    assert y[0]["hardware"] == 500.0 * hosts and all(x["hardware"] == 0 for x in y[1:])
    assert [x["warranty"] for x in y] == [0, 0, 0, 20.0 * hosts, 25.0 * hosts]
    assert all(x["license"] == 10.0 * cores for x in y)
    assert c["tco"] == 500.0 * hosts + 45.0 * hosts + 50.0 * cores == y[-1]["cumulative"]
    assert c["warrantyMissingYears"] == []


def test_tco_pct_mode_and_missing_years():
    r = _priced(warranty_ext_mode="pct", warranty_ext_values=[10.0])
    c = r["results"][0]["advisory"]["costs"]
    hosts = r["results"][0]["hostsTotal"]
    assert c["yearly"][3]["warranty"] == 50.0 * hosts and c["yearly"][4]["warranty"] is None
    assert c["warrantyMissingYears"] == [5]
    assert any("chưa gồm gia hạn bảo hành năm 5" in f["title"] for f in r["analysis"]["findings"])
    # custom horizon: 7-year TCO with 5 years included
    c7 = _priced(tco_years=7, warranty_included_years=5, warranty_ext_values=[1.0, 2.0])["results"][0]["advisory"]["costs"]
    assert len(c7["yearly"]) == 7 and c7["yearly"][5]["warranty"] > 0 and c7["yearly"][4]["warranty"] == 0


def test_safety_before_price_when_priced():
    """A cheaper option that sits at the limit must not beat a safe one with the same host count."""
    r = _pi_case(license_price_per_core=3.5e6, warranty_ext_values=[30e6, 35e6])
    best = r["results"][r["recommendedIndex"]]
    assert best["profile"]["name"] == "2×32C / 512 GB"


def test_brief_and_full_share_page_format_and_header():
    from app import report_sizing
    vms = [sizing.VmSpec(name="APP", qty=10, vcpu=8, ram_gb=32, disk_gb=200)]
    prof = [sizing.HostProfile(name="2×16C / 512 GB", sockets=2, cores_per_socket=16, ram_gb=512, unit_price=500e6)]
    p = sizing.SizingParams(license_price_per_core=3.5e6, warranty_ext_values=[20e6, 25e6])
    brief = report_sizing.render_sizing_html(vms, p, prof, detail="brief", customer_name="CMC", prepared_org="ioBox Solutions")
    full = report_sizing.render_sizing_html(vms, p, prof, detail="full", customer_name="CMC", prepared_org="ioBox Solutions")
    # same page format (header text, @page margins) in both
    for html in (brief, full):
        assert "ioBox Solutions · Đề xuất cấu hình máy chủ – CMC" in html and "margin: 18mm 15mm 16mm 15mm" in html
    # "Kết luận BOM." and the cover page belong to the full report only; the new proposal has no BOM section and no cover page
    assert "Kết luận BOM." in full and 'class="cover-page"' in full and 'id="sec-scope"' in full
    assert "Kết luận BOM." not in brief and 'class="cover-page"' not in brief and "Bản đề xuất" in brief
    # numbers in Vietnamese format, no double conversion of money
    assert "1,000,000,000" not in brief and "1,000,000,000" not in full
    # the section switches of the customisation panel belong to the full report; the proposal ignores them
    off = report_sizing.render_sizing_html(vms, p, prof, detail="brief", report_options={"sections": {"tco": False, "glossary": True}})
    assert off.count('class="sheet"') == brief.count('class="sheet"') and "Giả định chính" in off


def test_engine_text_is_vi_vn():
    """Decision Q7: engine sentences (recommendation, findings, assumptions, expandText) use `.` thousands and
    `,` decimals; values are unchanged and identifiers (profile key) stay plain."""
    import html as _html
    import re
    from app import report_sizing_full
    vms = [sizing.VmSpec(name="APP", qty=120, vcpu=8, ram_gb=48, disk_gb=250.5),
           sizing.VmSpec(name="DB", qty=12, vcpu=24, ram_gb=256, disk_gb=2048)]
    prof = [sizing.HostProfile(name="2×32C / 1 TB", sockets=2, cores_per_socket=32, ram_gb=1024, unit_price=820.5e6)]
    p = sizing.SizingParams(cpu_ratio=1.5, ram_ratio=1.25, growth_pct=17.5, annual_growth_pct=22.5,
                            license_price_per_core=3.85e6, warranty_ext_values=[45.5e6, None])
    r = sizing.build_sizing(vms, p, prof)
    d = r["demand"]
    assert (d["vcpu"], d["ramGB"]) == (1248, 8832)
    head = r["recommendation"]["headline"]
    # 120×8 + 12×24 = 1248 vCPU · 120×48 + 12×256 = 8832 GB RAM · (30060 + 24576) GB / 1024 = 53.36 TiB of data
    assert "(1.248 vCPU · 8.832 GB RAM · 53,4 TiB dữ liệu)" in head and "1.024 GB RAM mỗi host" in head
    assert r["results"][0]["key"] == "2x32x1024"                     # identifier stays plain
    assum = " ".join(r["assumptions"])
    assert "1,5 vCPU / thread (≈ 3 vCPU / core)" in assum and "Tỷ lệ chia sẻ RAM: 1,25 : 1" in assum
    assert "+17,5%" in assum and "22,5% / năm" in assum
    assert "năm 4: 45.500.000 / host / năm; năm 5: chưa nhập" in assum and "3.850.000 / core / năm" in assum
    assert "22,5%/năm" in r["analysis"]["expandText"]
    assert any(f["title"] == "Cấp RAM vượt dung lượng thật (1,25 : 1)" for f in r["analysis"]["findings"])
    # no English grouping (1,248) or English decimal (1.5) anywhere in engine text
    eng = re.compile(r"(?<![\d.,\w])(\d{1,3}(?:,\d{3})+|\d+\.(?:\d{1,2}|\d{4,}))(?![\d])")
    texts = [head, r["recommendation"]["detail"], r["analysis"]["expandText"], *r["assumptions"],
             *[f[k] for f in r["analysis"]["findings"] for k in ("title", "detail", "action")],
             *[s["what"] for s in r["analysis"]["nextSteps"]],
             *[s["label"] for s in r["analysis"]["waterfall"]["cpu"]]]
    assert [t for t in texts if eng.search(t)] == []
    # the PDF prints them as they are (no double swap: 1.248 must not become 1,248)
    page = report_sizing_full.render_full_html(vms, p, prof)
    page = _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", " ", page, flags=re.S)))
    assert "1.248 vCPU" in page and "1,248" not in page and "3.850.000 / core / năm" in page


def test_profile_with_no_usable_cpu_is_not_a_candidate():
    """Audit: 1×2 cores with 2 reserved cores counted CPU demand as 0 hosts and was recommended for 100 vCPU."""
    tiny = sizing.HostProfile(name="tiny", sockets=1, cores_per_socket=2, ram_gb=1024)
    ok = sizing.HostProfile(name="2x16C", sockets=2, cores_per_socket=16, ram_gb=512)
    r = sizing.build_sizing([sizing.VmSpec(name="app", qty=1, vcpu=100, ram_gb=64)],
                            sizing.SizingParams(reserve_cores=2, optimize_for="cost"), [tiny, ok])
    rows = {x["profile"]["name"]: x for x in r["results"]}
    assert rows["tiny"]["hostsTotal"] == 0 and rows["tiny"]["recommended"] is False
    assert rows["2x16C"]["recommended"] is True


# --- T-29: hand-worked size_profile, no-fit profiles, TCO wording --------------------------------------------------

def test_size_profile_hand_worked():
    # 40 VM x 8 vCPU / 32 GB, +20 % growth -> 384 vCPU / 1536 GB planned. Host 2x16C / 512 GB, reserve 2 cores + 16 GB, HT 2,
    # cpu_ratio 3, util 80 %: 30 cores x 2 x 3 x 0.8 = 144 vCPU / host; 496 GB x 1 x 0.8 = 396.8 GB / host.
    vms = [sizing.VmSpec(name="app", qty=40, vcpu=8, ram_gb=32, disk_gb=100)]
    params = sizing.SizingParams()
    demand = sizing.summarize_demand(vms, params)
    r = sizing.size_profile(sizing.HostProfile(name="2x16C", sockets=2, cores_per_socket=16, ram_gb=512), demand, params)
    assert demand["vcpuPlanned"] == 384 and demand["ramPlannedGB"] == 1536
    assert (r["hostsForCpu"], r["hostsForRam"], r["hostsBase"], r["hostsTotal"], r["binding"]) == (3, 4, 4, 5, "RAM")


def test_profile_that_cannot_hold_biggest_vm_is_not_recommended():
    vms = [sizing.VmSpec(name="small", qty=10, vcpu=4, ram_gb=16, disk_gb=50),
           sizing.VmSpec(name="HUGE", qty=1, vcpu=96, ram_gb=1536, disk_gb=500)]
    small_host = sizing.HostProfile(name="small-host", sockets=2, cores_per_socket=16, ram_gb=512, unit_price=100e6)
    big_host = sizing.HostProfile(name="big-host", sockets=2, cores_per_socket=32, ram_gb=2048, unit_price=900e6)
    r = sizing.build_sizing(vms, sizing.SizingParams(), [small_host, big_host])
    byname = {x["profile"]["name"]: x for x in r["results"]}
    assert byname["small-host"]["advisory"]["numa"]["noFit"] == ["HUGE"]
    assert byname["big-host"]["recommended"] and not byname["small-host"]["recommended"]
    # every profile too small: still ranked, but the headline says so
    r2 = sizing.build_sizing(vms, sizing.SizingParams(), [small_host])
    assert r2["recommendation"]["headline"].startswith("Không profile nào chứa được VM lớn nhất")
    # a hand-picked profile that does not fit while another does: say it is the chosen one
    key = next(x["key"] for x in r["results"] if x["profile"]["name"] == "small-host")
    r3 = sizing.build_sizing(vms, sizing.SizingParams(pick_profile=key), [small_host, big_host])
    assert r3["recommendation"]["headline"].startswith("Cấu hình đã chọn không chứa được VM lớn nhất")


def test_next_steps_use_tco_years():
    params = sizing.SizingParams(tco_years=7, horizon_years=3)
    r = sizing.build_sizing(_vms(), params, _profiles())
    step = next(s for s in r["analysis"]["nextSteps"] if s["phase"].startswith("2."))
    assert "TCO 7 năm" in step["what"]


def test_next_steps_are_numbered_in_order_with_the_risk_step_second():
    crit = sizing.build_sizing(_vms(), sizing.SizingParams(redundancy=0), _profiles())["analysis"]
    assert crit["findingCounts"]["critical"] >= 1
    phases = [s["phase"] for s in crit["nextSteps"]]
    assert [x.split(".")[0] for x in phases] == [str(i) for i in range(1, 8)]
    assert phases[1] == "2. Xử lý rủi ro" and phases[2] == "3. Chốt cấu hình & báo giá"
    ok = sizing.build_sizing(_vms(), sizing.SizingParams(), _profiles())["analysis"]
    assert [s["phase"].split(".")[0] for s in ok["nextSteps"]] == [str(i) for i in range(1, 7)]
    assert ok["findingCounts"]["critical"] == 0


def test_no_recommended_mark_when_a_vm_does_not_fit_one_host():
    from app.report_sizing_full import _row_status
    base = {"recommended": True, "failure": {"ok": True}, "advisory": {"numa": {"noFit": []}}}
    assert "Đề xuất" in _row_status(base)
    bad = {**base, "rank": 2, "advisory": {"numa": {"noFit": ["big-vm"]}}}
    assert "Đề xuất" not in _row_status(bad)
