"""S-03: the short Sizing proposal ("Bản đề xuất", `report_sizing_brief`): 2-4 sheets for the case matrix, every page >= 85 % full,
nothing cut off a sheet, numbers equal to `sizing_brief`, wording, escaping, and the quantity figure of `svg_as_is_to_be`."""
import io
import os
import re
import sys

import pdfplumber
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from app import report_pdf, report_sizing, sizing  # noqa: E402
from app.report_view import customer_view  # noqa: E402
from app.sizing_brief import sizing_brief  # noqa: E402
from pdf_fill import page_fill  # noqa: E402

pytestmark = pytest.mark.slow       # PDF layout tests: skipped on pull requests (backend/pytest.ini)

LIC = 3.5e6
FULL = (300e6, 450e6, 620e6)
BANNED = re.compile(r"overcommit|headroom|right-size|footprint|finding|pCPU|idle|over-provision|policy", re.I)
# a one-page layout of a state without a proposal (no VM): short by nature
SHORT_OK = {"empty"}


def _vms(n_extra=0, extra=()):
    rows = [sizing.VmSpec(name=r["name"], qty=r["qty"], vcpu=r["vcpu"], ram_gb=r["ramGB"], disk_gb=r["diskGB"], note=r["note"]) for r in sizing.TEMPLATE_ROWS]
    return rows + [sizing.VmSpec(name=f"APP-{i:03d}", qty=1, vcpu=4 + i % 5, ram_gb=16 + 8 * (i % 4), disk_gb=100 + i) for i in range(n_extra)] + list(extra)


def _profiles(prices=FULL, n=3):
    return [sizing.HostProfile(name=p["name"], sockets=p["sockets"], cores_per_socket=p["coresPerSocket"], ram_gb=p["ramGB"], unit_price=u)
            for p, u in list(zip(sizing.DEFAULT_PROFILES, prices))[:n]]


CLUSTERS = [{"name": f"CL-{i}", "hostCount": 4 + i, "cpuBefore": 40.0 + i, "ramBefore": 50.0 + i, "cpuAfter": 55.0 + 5 * i, "ramAfter": 65.0 + 5 * i,
             "n1CpuPct": 70.0 + 5 * i, "n1RamPct": 80.0 + 5 * i, "n1Ok": i < 2, "cls": ("ok", "ok", "warn", "crit", "bad", "ok", "warn", "ok")[i],
             "extraAvgVms": 12 - i} for i in range(8)]
HUGE = sizing.VmSpec(name="HUGE-DB", qty=1, vcpu=400, ram_gb=4000, disk_gb=100)
# name -> (vms, profile prices, profile count, SizingParams kwargs, extra render kwargs)
CASES = {
    "priced": (_vms(), FULL, 3, {"license_price_per_core": LIC}, {}),
    "no_price": (_vms(), (None,) * 3, 3, {}, {}),
    "one_missing_price": (_vms(), (300e6, 450e6, None), 3, {"license_price_per_core": LIC}, {}),
    "license_only": (_vms(), (None,) * 3, 3, {"license_price_per_core": LIC}, {}),
    "one_profile": (_vms(), FULL, 1, {"license_price_per_core": LIC}, {}),
    "proxmox": (_vms(), FULL, 3, {"license_price_per_core": LIC, "platform": "proxmox"}, {}),
    "manual": (_vms(), FULL, 3, {"license_price_per_core": LIC, "pick_profile": "2x16x512", "host_override": 7}, {}),
    "reuse": (_vms(), FULL, 3, {"license_price_per_core": LIC}, {"mode": "reuse", "existing": CLUSTERS}),
    "reuse_only": (_vms(), FULL, 3, {"license_price_per_core": LIC}, {"mode": "reuse", "existing": CLUSTERS[:2], "include_new": False}),
    "no_fit": (_vms(extra=[HUGE]), FULL, 3, {"license_price_per_core": LIC}, {}),
    "300_vm": (_vms(300), FULL, 3, {"license_price_per_core": LIC}, {}),
    "empty": ([sizing.VmSpec(name="X", qty=0, vcpu=1, ram_gb=1, disk_gb=1)], FULL, 3, {}, {}),
    "long_text": (_vms(), FULL, 3, {"license_price_per_core": LIC}, {"report_options": {
        "headline": "Đề xuất cấu hình máy chủ cho dự án chuyển đổi số toàn diện của khách hàng, gồm cụm ảo hoá chính, cụm dự phòng và vùng quản trị riêng biệt theo yêu cầu an toàn thông tin.",
        "note": "Ghi chú dài " + "rất dài " * 25, "extraFindings": [{"severity": "warning", "area": "Khác", "title": f"Rủi ro tự thêm số {i} " + "chữ " * 12,
                                                                       "detail": "Mô tả " + "dài " * 40, "action": "Việc cần làm " + "dài " * 20} for i in range(4)]}}),
    "findings_and_note": (_vms(), FULL, 3, {"license_price_per_core": LIC}, {"report_options": {"note": "Ghi chú một.\nGhi chú hai.", "selectionNote": "Theo yêu cầu của khách."}}),
}
_CACHE = {}


def _html(name):
    vms, prices, n, kw, extra = CASES[name]
    return report_sizing.render_sizing_html(vms, sizing.SizingParams(**kw), _profiles(prices, n), detail="brief", customer_name="Công ty Demo",
                                            prepared_org="ioBox", document_code="SZ-01", **extra)


def _pdf(name):
    if name not in _CACHE:
        _CACHE[name] = report_pdf.html_to_pdf_bytes(_html(name))
    return _CACHE[name]


def _text(pdf):
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return "\n".join(p.extract_text() or "" for p in doc.pages)


def sheet_overflow_mm(html):
    """Largest distance (mm) by which any content of a `.sheet` reaches past its bottom edge (layout boxes, so cut-off content counts)."""
    from weasyprint import HTML
    out = []

    def bottom(box):
        b = box.position_y + box.border_height() if hasattr(box, "border_height") else 0.0
        return max([b] + [bottom(c) for c in getattr(box, "children", []) or []])

    def walk(box):
        el = getattr(box, "element", None)
        if el is not None and el.get("class") == "sheet" and type(box).__name__ == "BlockBox":
            edge = box.content_box_y() + box.height
            out.append((bottom(box) - edge) * 25.4 / 96)
            return
        for c in getattr(box, "children", []) or []:
            walk(c)
    for page in HTML(string=html).render().pages:
        walk(page._page_box)
    return out


@pytest.mark.parametrize("name", list(CASES))
def test_pages_fill_and_nothing_cut_off(name):
    pdf = _pdf(name)
    fills = page_fill(pdf, 18, 16)
    if name in SHORT_OK:
        assert len(fills) == 1
        return
    assert 2 <= len(fills) <= 4 or (name in ("no_fit", "reuse_only") and 1 <= len(fills) <= 4), fills
    assert all(f >= 0.85 for f in fills), fills                                  # the last sheet too: it is not an appendix
    assert max(sheet_overflow_mm(_html(name))) <= 0.5


def test_numbers_match_the_brief():
    vms, prices, n, kw, _ = CASES["priced"]
    r = customer_view(sizing.build_sizing(vms, sizing.SizingParams(**kw), _profiles(prices, n)))
    b = sizing_brief(r, vms)
    text = _text(_pdf("priced"))
    best = r["results"][r["recommendedIndex"]]
    assert b["conclusion"]["sentence"].replace("\n", " ") in text.replace("\n", " ")
    cards = {c["key"]: c for c in b["conclusion"]["cards"]}
    assert cards["hosts"]["value"] == "3 host" and cards["tco"]["value"] == "3,87 tỷ" and "Chi phí 5 năm" in text
    for c in b["conclusion"]["cards"]:
        assert c["value"] in text
    assert f"{best['advisory']['license']['coresTotal']}" in text and "3,44 tỷ" in text         # the cheaper option's cost column
    assert "Rẻ nhất" in text and "Ít license nhất" in text and b["options"]["rule"] in text.replace("\n", " ")
    for s in b["waterfall"]["steps"]:
        assert s["label"].split(" (")[0].split(" ")[0] in text
    assert "Chi tiết từng VM: tải Excel." in text
    assert "Phươngánđềxuất" in text.replace(" ", "") and "Phươngánthaythế" in text.replace(" ", "")      # figure text is extracted without spaces


def test_cost_scope_is_never_printed_as_the_full_cost():
    text = _text(_pdf("license_only"))
    assert "Chỉ license 5 năm" in text and "Chi phí 5 năm" not in text
    assert "Chi phí 5 năm" in _text(_pdf("priced"))
    assert "Chi phí 5 năm" not in _text(_pdf("no_price")) and "Chỉ license" not in _text(_pdf("no_price"))


def test_missing_one_price_claims_no_cheapest():
    text = _text(_pdf("one_missing_price"))
    assert "Rẻ nhất" not in text and "xếp theo số host / core, không theo TCO" in text


def test_one_profile_has_one_column_and_no_roles():
    text = _text(_pdf("one_profile"))
    assert "Rẻ nhất" not in text and "Ít license nhất" not in text and "So sánh bằng hình" not in text


def test_proxmox_licence_unit_is_socket():
    text = _text(_pdf("proxmox"))
    assert "License (socket)" in text and "License (core)" not in text


def test_manual_and_findings_and_notes():
    text = _text(_pdf("manual"))
    assert "Phương án đã được chọn theo yêu cầu" in text and "Phương án được chọn theo yêu cầu" in text
    note = _text(_pdf("findings_and_note"))
    assert "Ghi chú một." in note and "Ghi chú hai." in note and "Theo yêu cầu của khách." in note


def test_reuse_lists_clusters_top_six_with_n1_from_percentages():
    text = _text(_pdf("reuse"))
    assert "Hạ tầng hiện hữu" in text and "Còn 2 cụm khác ở bản đầy đủ." in text and "CL-0" in text and "CL-7" not in text
    only = _text(_pdf("reuse_only"))
    assert "Hạ tầng hiện hữu" in only and "Từ nhu cầu tới số host" not in only and "Giả định chính" not in only
    # the pill of "khi mất 1 host" follows the stored percentages: 70 / 80 % AN TOÀN is not what the caller's n1Ok flag says for i >= 2
    assert "VƯỢT NGƯỠNG" in text or "CẢNH BÁO" in text


def test_no_fit_names_the_vm_and_what_to_do():
    text = _text(_pdf("no_fit"))
    assert "VM không vừa một host" in text and "HUGE-DB" in text and "Hướng xử lý" in text and "Từ nhu cầu tới số host" not in text
    assert "VƯỢT NGƯỠNG" in text


def test_empty_request_says_so():
    assert "Chưa có VM nào trong danh sách yêu cầu." in _text(_pdf("empty"))


@pytest.mark.parametrize("name", [n for n in CASES if n not in ("empty", "no_fit")])
def test_no_banned_words_in_what_the_report_writes(name):
    text = _text(_pdf(name))
    hit = BANNED.search(text)
    assert not hit, (name, text[max(0, hit.start() - 60):hit.end() + 40])


def test_user_text_is_escaped():
    evil = "</style><img src=http://x/y><b>X"
    vms = _vms(extra=[sizing.VmSpec(name="HUGE-" + evil, qty=1, vcpu=400, ram_gb=4000, disk_gb=100)])
    for v, kw in ((_vms(), {}), (vms, {})):
        html = report_sizing.render_sizing_html(v, sizing.SizingParams(environment=evil), _profiles(), detail="brief", customer_name=evil, prepared_org=evil,
                                                report_options={"note": evil, "selectionNote": evil}, **kw)
        body = html.split("<body", 1)[-1]
        assert "<img src=http" not in body and "</style><img" not in html and "<b>X" not in body


def test_quantity_figure_has_no_level_and_labels_stay_inside():
    v = {"kind": "computed", "unit": "core", "labels": ["Phương án đề xuất", "Phương án thay thế"], "rows": [{"label": "License (core)", "now": 144, "after": 96}]}
    svg = report_pdf.svg_as_is_to_be(v)
    assert not re.search(r"AN TOÀN|THEO DÕI|CẢNH BÁO|VƯỢT NGƯỠNG", svg) and "144 core" in svg and "96 core" in svg
    pad_l = float(re.search(r'<rect x="([\d.]+)"', svg).group(1))
    assert pad_l >= 3.75 * len("Phương án thay thế") + 3                     # the longest bar name fits left of the bars
    pct = report_pdf.svg_as_is_to_be({"kind": "computed", "rows": [{"label": "x", "now": 84.0, "after": 70.0}]})
    assert "THEO DÕI" in pct and "AN TOÀN" in pct and 'x="61"' in pct          # the % figure is unchanged


def test_brief_report_is_not_the_full_one():
    html = report_sizing.render_sizing_html(_vms(), sizing.SizingParams(), _profiles(), detail="brief")
    assert 'class="sheet"' in html and "sec-summary" not in html and 'class="brief-head"' not in html
    assert "Báo cáo tư vấn rút gọn" not in html


# ---- S-04: the full report ("Bản đầy đủ") ----------------------------------------------------------------------------------------------
def _full(name, **over):
    vms, prices, n, kw, extra = CASES[name]
    return report_sizing.render_sizing_html(vms, sizing.SizingParams(**{**kw, **over}), _profiles(prices, n), detail="full", customer_name="Công ty Demo",
                                            prepared_org="ioBox", document_code="SZ-01", **extra)


def test_full_waterfall_has_every_step_in_host_units():
    html = _full("priced")
    text = " ".join(re.sub(r"<[^>]+>", " ", html.split("Từ yêu cầu đến số host lắp đặt", 1)[1].split("So sánh phương án", 1)[0]).split())    # figure labels wrap onto several <text> lines
    for label in ("Nhu cầu hiện tại", "tăng trưởng", "Vùng an toàn", "Làm tròn lên", "host dự phòng", "Lắp đặt"):
        assert label in text, label
    assert "Mẫu số: số host" in html and "mỗi host chỉ dùng tối đa 80% năng lực khả dụng" in html
    assert "Mẫu số của “Mất 1 host”" in html


def test_full_host_chart_axis_follows_the_data():
    chart = _full("priced").split("Số host cần theo từng phương án", 1)[1].split("</svg>", 1)[0]
    ticks = re.findall(r'text-anchor="end" font-size="7.8" fill="[^"]+">(\d+)</text>', chart)
    assert ticks == ["0", "1", "2", "3", "4"]                      # most hosts of an option is 4: whole-host ticks, not 0 - 10


def test_full_projection_legend_names_the_excess_only_when_there_is_one():
    assert "Vượt số host đề xuất" not in _full("priced")           # the proposed 3 hosts cover every forecast year
    assert "Vượt số host đề xuất" in _full("priced", annual_growth_pct=60.0, horizon_years=5)


def test_full_report_does_not_promise_a_quote_when_there_is_no_price():
    html = _full("no_price")
    assert "báo giá chi tiết gửi kèm" not in html and "báo giá chi tiết lập sau khi chốt cấu hình" in html


def test_full_ranking_rule_is_the_one_the_engine_used():
    assert "Thứ tự chọn: ít host nhất → không sát ngưỡng → TCO 5 năm thấp nhất → điểm tổng hợp cao nhất." in _full("priced")
    assert "Thứ tự chọn: TCO 5 năm thấp nhất → ít host nhất" in _full("priced", optimize_for="cost")
    assert "Thứ tự chọn" not in _full("manual")                     # a hand-picked option was not ranked


def test_architecture_names_what_n_plus_one_means():
    for html in (_full("priced"), _html("priced")):
        assert "dự phòng N+1 (mất một host)" in html


def test_full_reuse_trusts_the_stored_percentages_not_the_n1_flag():
    html = _full("reuse")
    # CL-2: 80 / 90 % after losing a host is within the limit although the caller said n1Ok = False
    row = html.split("<b>CL-2</b>", 1)[1].split("</tr>", 1)[0]
    assert "Không đạt" not in row and "Đạt" in row
    assert "mức chia sẻ" in html                                    # overcommit is explained once, in the note under the table


def test_full_appendix_has_no_forced_page_break():
    assert "appendix {" not in _full("priced") and "class=\"section appendix" not in _full("priced")


def test_host_waterfall_axis_has_whole_hosts():
    from app.report_sizing_charts import svg_waterfall
    steps = [{"label": "a", "value": 1.5}, {"label": "b", "value": 2.3}, {"label": "c", "value": 4}]
    ticks = lambda svg: re.findall(r'text-anchor="end" font-size="7" fill="[^"]+">([\d,]+)</text>', svg)       # noqa: E731
    assert ticks(svg_waterfall(steps, unit="host")) == ["0", "1", "2", "3", "4", "5"]
    big = svg_waterfall([{"label": "a", "value": 10.0}, {"label": "b", "value": 21.0}], unit="host")
    assert ticks(big) == ["0", "6", "12", "18", "24"]
    assert ticks(svg_waterfall(steps, unit="GB")) != ticks(svg_waterfall(steps, unit="host"))                # other units keep the nice-number axis
