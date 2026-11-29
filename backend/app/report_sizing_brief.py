"""Short Sizing proposal "Bản đề xuất" (S-03): two to four A4 sheets, every number from `sizing_brief.sizing_brief`.

Blocks (head, conclusion, tiles, "Từ nhu cầu tới số host", architecture, comparison, assumptions, optimisation cards, growth, risks, plan, VM
groups) are planned in mm like the Capacity / Backup Executive reports: blocks go onto a sheet in order (a later one only when the next does not
fit and the room left cannot be filled by growing the blocks), and the room a sheet has left is shared out as extra height. Estimates are
measured by `tests/test_sizing_report.py` (fill per page, nothing cut off a sheet). Wording: .vibe/tasks/R-01-copy.md section 0."""
import re
from typing import Any, Dict, List, Optional

from . import capacity, platforms, sizing
from .pdf_kit import (COLORS, Block, _base_css, _exec_visual_css, _now_str, esc, glyph_word, html_to_pdf_bytes, level_pill, lines, status_pill,
                      table_html)
from .report_pdf import SHEET_MM, _SAFE_MM, _card_mm, _exec_compact_css, _share, _svg_mm, proposal_card_html
from .report_sizing_charts import svg_lines, svg_projection, svg_waterfall
from .report_sizing_full import SEV_PILL, _arch_note, _pick_target, _apply_report_options, build_doc, n1_from_pct, page_css, page_header, svg_architecture
from .report_view import customer_view
from .shared.levels import LEVEL_TEXT
from .shared.text import vn_g, vn_num
from .sizing import money_txt
from .sizing_brief import _res_level, chart_steps, sizing_brief

USABLE = SHEET_MM - _SAFE_MM
SEC = 9.5                            # section title + its top margin, measured (`_SEC_MM` also counts a sub line)
PX_MM = 96 / 25.4
WIDTH_PX = 676                       # print width 180 mm, less a hair so a figure never overflows
SCOPE_SUB = {"Chi phí": "phần cứng, bảo hành, license", "Chỉ license": "chưa có giá phần cứng", "Chỉ phần cứng": "chưa có giá license"}
LEVEL_NA = {"text": "CHƯA CÓ VM", "cls": "na"}
MAX_SHEETS = 4
FILL_GOAL = 0.95                     # estimated fill a sheet should reach before a document uses one sheet fewer
OPTION_LABEL = {"ok": "Hấp thụ được", "warn": "Theo dõi", "bad": "Cảnh báo", "crit": "Vượt ngưỡng"}


def _section(title: str, body: str, sub: str = "") -> str:
    sub = f'<div class="section-sub">{esc(sub)}</div>' if sub else ""
    return f'<div class="section"><div class="section-title">{esc(title)}</div>{sub}{body}</div>'


def _fit(svg: str, extra_mm: float, grow: float) -> str:
    """Show a fixed-size figure `grow` (0..1) smaller than natural, plus what `extra_mm` of height can give back (never above natural)."""
    nat = _svg_mm(svg)
    z = min(1.0, (nat * (1 - grow) + extra_mm) / nat)
    m = re.search(r'width="([\d.]+)"', svg)
    w = float(m.group(1)) if m else WIDTH_PX
    return svg.replace("<svg ", f'<svg style="display:block;margin:0 auto;width:{w * z:.1f}px;height:{nat * z * PX_MM:.1f}px" ', 1)


def _levelled(pct: Optional[float], params: Dict[str, Any]) -> str:
    lv = _res_level(pct, params)
    return "—" if pct is None else f"<b>{vn_num(pct)}%</b> {glyph_word(lv)}"


# ---- blocks -----------------------------------------------------------------------------------------------------------------------------
def _head_block(doc: Dict[str, Any], params: sizing.SizingParams, logo: str) -> Block:
    pf = platforms.get(params)["label"] if getattr(params, "platform", "vmware") != "generic" else ""
    sub = " – ".join(x for x in (params.environment.strip(), doc["customer"]) if x)
    meta = [("Đơn vị lập", doc["org"]), ("Ngày lập", doc["date"]), ("Mã tài liệu", doc["code"]), ("Phiên bản", doc["version"]),
            ("Người lập", doc["preparedBy"]), ("Người duyệt", doc["approvedBy"])]
    meta_html = "".join(f"<span>{esc(k)}: <b>{esc(v)}</b></span>" for k, v in meta if v)
    html = (f'<div class="cover-header"><div><div class="eyebrow">Bản đề xuất · Hạ tầng ảo hoá{(" " + esc(pf)) if pf else ""}</div>'
            f'<div class="cover-title">Đề xuất cấu hình máy chủ</div>{f"<div class=cover-sub>{esc(sub)}</div>" if sub else ""}</div>{logo}</div>'
            f'{f"<div class=meta-row>{meta_html}</div>" if meta_html else ""}')
    return Block(13.0 + 5.5 * bool(sub) + 5.0 * bool(meta_html), 0.0, lambda x: html)


def _conclusion_block(c: Dict[str, Any], why: str, notes: List[str]) -> Block:
    pill = status_pill(LEVEL_NA) if c["level"] == "na" else level_pill(c["level"])
    why_html = f'<div class="exec-brief-decision"><b>Vì sao.</b> {esc(why)}</div>' if why else ""
    extra = "".join(f'<div class="callout note"><b>Ghi chú.</b> {esc(t)}</div>' for t in notes)
    html = (f'<div class="exec-brief {c["level"]}"><div class="exec-brief-head">{pill}</div>'
            f'<div class="exec-brief-headline">{esc(c["sentence"])}</div>{why_html}</div>{extra}')
    mm = 8.0 + 5.8 * lines(c["sentence"], 70) + (3.8 * lines(why, 135) + 3.5 if why else 0.0) + sum(3.6 * lines(t, 140) + 6.0 for t in notes)
    return Block(mm, 0.0, lambda x: html)


def _tiles_block(cards: List[Dict[str, Any]], scope_sub: str) -> Optional[Block]:
    if not cards:
        return None
    per = len(cards) if len(cards) <= 4 else 3
    rows = [cards[i:i + per] for i in range(0, len(cards), per)]

    def tile(c: Dict[str, Any], pad: str) -> str:
        sub = esc(c["sub"] or (scope_sub if c["key"] == "tco" else ""))
        if c["cls"]:
            sub = glyph_word(c["cls"]) + (f' <span class="muted">· {sub}</span>' if sub else "")
        return (f'<div class="stat-tile" style="{pad}"><div class="stat-label">{esc(c["label"])}</div><div class="stat-value">{esc(c["value"])}</div>'
                f'<div class="stat-sub">{sub}</div></div>')

    def draw(x: float) -> str:
        pad = f"padding-top:{x / len(rows) / 2 + 1.4:.1f}mm;padding-bottom:{x / len(rows) / 2 + 1.4:.1f}mm"
        return "".join(f'<div class="stat-row">{"".join(tile(c, pad) for c in r)}</div>' for r in rows)
    return Block(len(rows) * 14.0 + 2.0, len(rows) * 6.0, draw)


def _waterfall_block(w: Dict[str, Any]) -> Block:
    fmt = lambda v: vn_num(v, 0 if abs(v - round(v)) < 1e-9 else 1)                                  # noqa: E731
    steps = chart_steps(w)
    note = (f"Tính theo {w['resource']}, tài nguyên cần nhiều host hơn: cần {vn_num(w['cpuHostsRaw'], 1)} host theo CPU và "
            f"{vn_num(w['ramHostsRaw'], 1)} host theo RAM (đã gồm vùng an toàn). Mọi bước cùng đơn vị là một host.")
    legend = "; ".join(s["label"] for s in w["steps"] if s["key"] in ("safety", "redundancy", "floor", "override"))

    def draw(x: float) -> str:
        svg = svg_waterfall(steps, width=WIDTH_PX, height=int((40 + x) * PX_MM), unit="host", fmt=fmt)
        return _section("Từ nhu cầu tới số host", svg + f'<div class="small-note">{esc(note)} {esc(legend)}.</div>')
    return Block(SEC + 40.0 + 3.7 * lines(note + legend, 170), 60.0, draw)


def _arch_block(best: Dict[str, Any], params: sizing.SizingParams, result: Dict[str, Any]) -> Block:
    svg = svg_architecture(best, params, result)
    note = _arch_note(params)
    nat = _svg_mm(svg)
    return Block(SEC + nat * 0.8 + 3.8 * lines(note, 150), nat * 0.2,
                  lambda x: _section("Kiến trúc đề xuất", _fit(svg, x, 0.2) + f'<div class="small-note" style="text-align:center">{esc(note)}</div>'))


def _options_blocks(o: Dict[str, Any], params: Dict[str, Any], red: int, cost_label: str) -> List[Block]:
    cols = o["columns"]
    n = len(cols)
    w = [f"{round(70 / n)}%"] * n
    price = any(c["tco"] is not None for c in cols)
    unit = o["licenseUnit"]
    lost = f"khi mất {red} host" if red else "khi mất host"
    head = ["Chỉ tiêu"] + [f"<b>{esc(c['name'])}</b><br>" + " ".join(f'<span class="tg">{esc(r)}</span>' for r in c["roleLabels"]) for c in cols]
    body = [["Cấu hình mỗi host"] + [esc(c["config"]) for c in cols], ["Số host"] + [f"<b>{vn_num(c['hosts'])}</b>" for c in cols],
            [f"License ({unit})"] + [vn_num(c["licenseTotal"]) for c in cols]]
    if price:
        body.append([esc(cost_label or "Chi phí")] + [money_txt(c["tco"]) if c["tco"] is not None else "—" for c in cols])
    if red:
        body += [[f"CPU {lost}"] + [_levelled(c["cpuFailPct"], params) for c in cols], [f"RAM {lost}"] + [_levelled(c["ramFailPct"], params) for c in cols]]
    body += [["Còn chứa thêm"] + [f"~{vn_num(c['extraVms'])} VM" if c["extraVms"] is not None else "—" for c in cols],
             ["Mức"] + [level_pill("crit" if c["noFit"] else c["level"]) for c in cols]]
    notes = [t for t in (o["basisNote"], o["selectionNote"]) if t]
    note = "".join(f'<div class="small-note">{esc(t)}</div>' for t in notes)
    rule = f'<div class="callout"><b>Cách chọn.</b> {esc(o["rule"])}</div>'

    def table(x: float) -> str:
        return _section("So sánh phương án", table_html(head, body, x, ["30%"] + w) + note)
    tbl = Block(SEC + 10.0 + 5.3 * len(body) + 3.7 * len(notes), 3.6 * len(body), table)

    def bars(rows: List[Dict[str, Any]], title: str) -> str:
        mx = max(r["value"] for r in rows) or 1.0
        trs = "".join(f'<tr><td style="width:38%"><b>{esc(r["name"])}</b></td><td style="width:42%"><div class="trk"><div style="width:{max(2.0, r["value"] / mx * 100):.1f}%;'
                      f'background:{COLORS["series" + str(i % 3 + 1)]}"></div></div></td><td class="n">{esc(r["text"])}</td></tr>' for i, r in enumerate(rows))
        return f'<div class="chart-card-title">{esc(title)}</div><table class="bars"><tbody>{trs}</tbody></table>'
    hosts = bars([{"name": c["name"], "value": c["hosts"], "text": f"{vn_num(c['hosts'])} host"} for c in cols], "Số host")
    if price:
        second = bars([{"name": c["name"], "value": c["tco"] or 0.0, "text": money_txt(c["tco"]) if c["tco"] is not None else "—"} for c in cols],
                      cost_label or "Chi phí")
    else:
        second = bars([{"name": c["name"], "value": c["licenseTotal"], "text": f"{vn_num(c['licenseTotal'])} {unit}"} for c in cols], f"License ({unit})")
    pic = Block(SEC + 4.0 + 3.4 * n, 3.0 * n, lambda x: _section("So sánh bằng hình", f'<table class="cols2"><tr><td>{hosts}</td><td>{second}</td></tr></table>'))
    out = [tbl, Block(5.0 + 3.7 * lines(o["rule"], 125), 0.0, lambda x: rule)]
    return out + [pic] if n > 1 else out


def _assumption_block(rows: List[Dict[str, Any]]) -> Block:
    def rowh(r: Dict[str, Any]) -> float:
        return 3.1 * max(lines(r["value"], 40), lines(r["why"], 38 if r["ifWrong"] else 80), lines(r["ifWrong"] or "", 42)) + 2.4

    def draw(x: float) -> str:
        pad = f'padding-top:{x / len(rows) / 2 + 1.1:.2f}mm;padding-bottom:{x / len(rows) / 2 + 1.1:.2f}mm'
        trs = "".join(f'<tr><td style="{pad}"><b>{esc(r["label"])}</b></td><td style="{pad}">{esc(r["value"])}</td>'
                      + (f'<td style="{pad}">{esc(r["why"])}</td><td style="{pad}">{esc(r["ifWrong"])}</td>' if r["ifWrong"]
                         else f'<td colspan="2" style="{pad}">{esc(r["why"])}</td>') + "</tr>" for r in rows)
        return _section("Giả định chính", '<table style="table-layout:fixed"><thead><tr><th style="width:14%">Giả định</th><th style="width:27%">Giá trị</th>'
                        f'<th style="width:28%">Vì sao</th><th style="width:31%">Nếu sai thì</th></tr></thead><tbody>{trs}</tbody></table>',
                        "Chỉ ba giả định đầu có thử độ nhạy; hai giả định còn lại không đổi số host trong khoảng đã thử.")
    return Block(SEC + 10.0 + sum(rowh(r) for r in rows), 3.0 * len(rows), draw)


def _cards_block(opt: Dict[str, Any]) -> Block:
    cards, info = opt["cards"], opt["info"]
    items = "".join(f"<li>{esc(i['text'])}</li>" for i in info if i["text"])
    ul = f'<ul class="tight">{items}</ul>' if items else ""
    empty = "" if cards or items else '<div class="small-note">Không có đề xuất tối ưu nào đủ số liệu cho cấu hình này.</div>'
    sub = "Mỗi thẻ so phương án đề xuất với một phương án thay thế; chọn khi ưu tiên khác nhau."
    mm = SEC + sum(_card_mm(c) - 5.0 + 1.6 for c in cards) + (4.0 + 4.0 * sum(lines(i["text"], 150) for i in info) if items else 0.0) + (6.0 if empty else 0.0)
    return Block(mm, 42.0 * len(cards), lambda x: _section("Đề xuất tối ưu", f'<div class="dc-grid">{"".join(proposal_card_html(c, x / len(cards)) for c in cards)}</div>'
                                                             + ul + empty, sub if cards else ""))


def _growth_block(g: Dict[str, Any], proj: Dict[str, Any], best_name: str) -> Block:
    sens = g["sensitivity"].get("growth")
    text = f"Dự báo tăng {vn_g(g['annualGrowthPct'])}% mỗi năm: " + (f"cần mở rộng từ năm {g['expandYear']}." if g["expandYear"] is not None
                                                                     else f"{g['installed']} host đã lắp đủ trong khoảng dự báo.")

    def draw(x: float) -> str:
        h = int((42 + x) * PX_MM)
        left = svg_projection(proj["points"], g["installed"], width=316, height=h)
        right = ""
        if sens and sens["hosts"] and sens["current"] in sens["x"]:
            right = svg_lines([f"{vn_g(v)}%" for v in sens["x"]], [{"name": best_name, "color": COLORS["series1"], "values": sens["hosts"]}],
                              width=316, height=h, current_idx=sens["x"].index(sens["current"]), y_label="host")
        cells = (f'<td><div class="chart-card-title">Số host cần theo từng năm</div>{left}</td>'
                 + (f'<td><div class="chart-card-title">Số host theo mức tăng trưởng đầu kỳ</div>{right}</td>' if right else ""))
        return _section("Mở rộng theo năm", f'<table class="cols2"><tr>{cells}</tr></table><div class="small-note">{esc(text)}</div>')
    return Block(SEC + 42.0 + 3.7 * lines(text, 150) + 2.0, 40.0, draw)


def _risks_block(a: Dict[str, Any]) -> Block:
    main = [f for f in a["findings"] if f["severity"] in ("critical", "warning") or f.get("custom")][:4]
    rest = len(a["findings"]) - len(main)
    more = f'<div class="small-note">Còn {rest} lưu ý và mục đạt ở bản đầy đủ.</div>' if rest > 0 else ""
    if not main:
        return Block(SEC + 8.0 + 4.0 * bool(more), 0.0, lambda x: _section("Rủi ro cần lưu ý", '<div class="small-note">Không có rủi ro nghiêm trọng hay cảnh báo.</div>' + more))
    rows = [[status_pill({"text": SEV_PILL[f["severity"]][1], "cls": SEV_PILL[f["severity"]][0]}), f"<b>{esc(f['title'])}</b><div class='small-note' style='margin:0'>{esc(f['detail'])}</div>",
             esc(f["action"])] for f in main]
    mm = SEC + 6.0 + sum(3.1 * max(lines(f["title"], 70) + lines(f["detail"], 95), lines(f["action"], 50)) + 2.4 for f in main) + 3.7 * bool(more)
    return Block(mm, 6.0 * len(rows), lambda x: _section("Rủi ro cần lưu ý", table_html(["Mức", "Nhận định", "Việc cần làm"], rows, x, ["14%", "50%", "36%"]) + more))


def _plan_block(steps: List[Dict[str, str]]) -> Optional[Block]:
    if not steps:
        return None
    rows = [steps[i:i + 3] for i in range(0, len(steps), 3)]

    def draw(x: float) -> str:
        pad = f"padding-top:{x / len(rows) / 2 + 1.5:.1f}mm;padding-bottom:{x / len(rows) / 2 + 1.5:.1f}mm"
        trs = "".join("<tr>" + "".join(f'<td style="{pad}"><b>{esc(s["phase"])}</b><div class="small-note" style="margin:0">{esc(s["when"])}</div></td>' for s in r)
                      + '<td style="border:none"></td>' * (3 - len(r)) + "</tr>" for r in rows)
        return _section("Kế hoạch triển khai", f'<table class="cols3"><tbody>{trs}</tbody></table>', "Chi tiết từng bước ở bản đầy đủ.")
    return Block(SEC + 4.0 + 8.6 * len(rows), 8.0 * len(rows), draw)


def _groups_block(g: Dict[str, Any]) -> Block:
    has_disk = g["total"]["diskGB"] is not None
    head = ["Nhóm VM", "Số VM", "vCPU", "RAM (GB)"] + (["Dung lượng (GB)"] if has_disk else [])
    cell = lambda r: [esc(r["label"]), vn_num(r["count"]), vn_num(r["vcpu"]), vn_num(r["ramGB"])] + ([vn_num(r["diskGB"])] if has_disk else [])   # noqa: E731
    rows = [cell(r) for r in g["rows"]] + [[f"<b>{c}</b>" for c in cell({"label": "Tổng", **g["total"]})]]
    return Block(SEC + 5.5 + 5.4 * len(rows) + 3.7, 5.0 * len(rows),
                  lambda x: _section("Nhu cầu theo nhóm VM", table_html(head, rows, x, ["36%"] + [f"{64 // (len(head) - 1)}%"] * (len(head) - 1)) +
                                     '<div class="small-note">Chi tiết từng VM: tải Excel.</div>'))


def _existing_block(existing: List[Dict[str, Any]], target: Optional[Dict[str, Any]], top: int = 6) -> Optional[Block]:
    if not existing:
        return None
    pick = sorted(existing, key=lambda e: (target is None or e["name"] != target["name"], max(e.get("cpuAfter") or 0, e.get("ramAfter") or 0)))[:top]
    pct = lambda v: "—" if v is None else f"{vn_num(v)}%"                                          # noqa: E731

    def row(e: Dict[str, Any]) -> List[str]:
        n1 = "—"
        if e.get("n1CpuPct") is not None:              # from the stored percentages, not the `n1Ok` flag of the caller (S-C6)
            lv = capacity.get_status_for_pct(max(e["n1CpuPct"], e.get("n1RamPct") or 0), 80, 100)["cls"]
            n1 = f"{pct(e['n1CpuPct'])} / {pct(e.get('n1RamPct'))} {glyph_word(lv)}"
        tag = " " + status_pill({"text": "Tiếp nhận", "cls": "ok"}) if target and e["name"] == target["name"] else ""
        return [f"<b>{esc(e['name'])}</b> · {vn_num(e.get('hostCount') or 0)} host{tag}", f"{pct(e.get('cpuBefore'))} → <b>{pct(e.get('cpuAfter'))}</b>",
                f"{pct(e.get('ramBefore'))} → <b>{pct(e.get('ramAfter'))}</b>", n1,
                status_pill({"text": OPTION_LABEL.get(e.get("cls") or "", "—"), "cls": e.get("cls") or "na"})]
    rows = [row(e) for e in pick]
    more = f'<div class="small-note">Còn {len(existing) - len(pick)} cụm khác ở bản đầy đủ.</div>' if len(existing) > len(pick) else ""
    note = ('<div class="small-note">Giả định đưa toàn bộ nhu cầu (sau tăng trưởng) vào từng cụm; % tính theo mức cho phép của cụm. '
            'Cột "khi mất 1 host" lấy từ số liệu vCenter lúc lập.</div>')
    return Block(SEC + 5.5 + 5.6 * len(rows) + 3.7 * (1 + bool(more)), 4.5 * len(rows),
                  lambda x: _section("Hạ tầng hiện hữu", table_html(["Cụm", "CPU (% mức cho phép)", "RAM (% mức cho phép)", "Khi mất 1 host (CPU / RAM)", "Kết luận"],
                                                                      rows, x, ["24%", "19%", "19%", "22%", "16%"]) + note + more))


def _why(o: Optional[Dict[str, Any]]) -> str:
    """'Lý do chọn' of the engine without its lead-in, then the note on a hand-picked option."""
    if not o:
        return ""
    why = o["why"].removeprefix("Lý do chọn: ")
    return why.rstrip(".") + ". " + o["selectionNote"] if why and o["selectionNote"] else o["selectionNote"] or why


def _reuse_conclusion(target: Optional[Dict[str, Any]], d: Dict[str, Any], project: str, n_new: int, include_new: bool) -> Dict[str, Any]:
    vm = vn_num(d["vmCount"])
    alt = f" Phương án trang bị mới: {n_new} host." if include_new and n_new else ""
    after = lambda e: f"CPU {vn_num(e.get('cpuAfter') or 0)}% · RAM {vn_num(e.get('ramAfter') or 0)}% mức cho phép"       # noqa: E731
    if target is None:
        return {"sentence": f"Không cụm hiện hữu nào tiếp nhận được toàn bộ {vm} VM của {project} mà vẫn an toàn." + alt, "level": "crit", "noFit": False, "cards": []}
    ok = target.get("cls") == "ok" and target.get("n1Ok") is not False
    level = "ok" if ok else "crit" if target.get("cls") == "crit" else "warn"
    verdict = "không cần mua host mới" if ok else "cần bổ sung host hoặc chọn cụm khác"
    cards = [{"key": "hosts", "label": "Cụm tiếp nhận", "value": target["name"], "sub": f"{vn_num(target.get('hostCount') or 0)} host", "cls": None},
             {"key": "cpuAfter", "label": "CPU sau tiếp nhận", "value": f"{vn_num(target.get('cpuAfter') or 0)}%", "sub": "",
              "cls": capacity.get_status_for_pct(target.get("cpuAfter"), 80, 100)["cls"]},
             {"key": "ramAfter", "label": "RAM sau tiếp nhận", "value": f"{vn_num(target.get('ramAfter') or 0)}%", "sub": "",
              "cls": capacity.get_status_for_pct(target.get("ramAfter"), 80, 100)["cls"]}]
    if target.get("n1CpuPct") is not None:
        worst = max(target["n1CpuPct"], target.get("n1RamPct") or 0)
        cards.append({"key": "n1", "label": "Khi mất 1 host", "value": f"{vn_num(target['n1CpuPct'])}% · {vn_num(target.get('n1RamPct') or 0)}%", "sub": "CPU · RAM",
                      "cls": capacity.get_status_for_pct(worst, 80, 100)["cls"]})
    if target.get("extraAvgVms") is not None:
        cards.append({"key": "extraVms", "label": "Còn chứa thêm", "value": f"~{vn_num(target['extraAvgVms'])} VM", "sub": "sau tiếp nhận", "cls": None})
    return {"sentence": f"Triển khai {vm} VM của {project} trên cụm {target['name']} hiện hữu: {after(target)}, {verdict}." + alt,
            "level": level, "noFit": False, "cards": cards}


def _no_fit_blocks(best: Dict[str, Any], params: sizing.SizingParams, vms: List[sizing.VmSpec]) -> List[Block]:
    prof = best["profile"]
    cpu_cap = max(0.0, prof["cores"] - params.reserve_cores) * max(1.0, params.ht_factor)
    ram_cap = max(0.0, prof["ramGB"] - params.reserve_ram_gb)
    names = set(best["advisory"]["numa"]["noFit"])
    big = [v for v in vms if v.name in names and v.qty > 0]
    rows = [[esc(v.name), vn_num(v.qty), vn_num(v.vcpu), vn_num(v.ram_gb), status_pill({"text": LEVEL_TEXT["crit"], "cls": "crit"})] for v in big]
    need_cpu, need_ram = max((v.vcpu for v in big), default=0), max((v.ram_gb for v in big), default=0)
    acts = [f"Chọn host có ít nhất {vn_num(need_cpu)} luồng CPU khả dụng và {vn_num(need_ram)} GB RAM khả dụng cho VM lớn nhất.",
            "Hoặc giảm cấu hình VM lớn nhất, hay tách thành nhiều VM nhỏ hơn.", "Sau khi đổi, lập lại đề xuất để tính số host và chi phí."]
    cap_txt = (f"Cấu hình gần nhất ({prof['name']}) cho mỗi host tối đa {vn_num(cpu_cap)} luồng CPU và {vn_num(ram_cap)} GB RAM "
               "(đã trừ phần dành cho hệ điều hành ảo hoá).")
    table = Block(SEC + 5.5 + 6.0 * len(rows) + 3.7 * lines(cap_txt, 170), 3.0 * len(rows) + 10.0, lambda x: _section(
        "VM không vừa một host", table_html(["VM", "Số lượng", "vCPU", "RAM (GB)", "Mức"], rows, x, ["38%", "13%", "13%", "16%", "20%"], (1, 2, 3))
        + f'<div class="small-note">{esc(cap_txt)}</div>'))
    todo = Block(SEC + 3.1 * len(acts) + 1.0, 16.0, lambda x: _section("Hướng xử lý", "<ol>" + "".join(f"<li>{esc(t)}</li>" for t in acts) + "</ol>"))
    return [table, todo]


# ---- page --------------------------------------------------------------------------------------------------------------------------------
def _paginate(blocks: List[Block]) -> List[List[Block]]:
    """Share the blocks out over the fewest sheets whose estimated fill (natural height plus what the blocks can grow) reaches `FILL_GOAL`,
    so a short document is spread over two sheets instead of leaving a half-empty third one. Per sheet count: the in-order split whose
    emptiest sheet is fullest, then single blocks moved or swapped between sheets while that improves the emptiest sheet (head and
    conclusion stay on the first sheet; each sheet keeps the document order)."""
    m = len(blocks)

    def fills(assign: List[int], k: int) -> List[float]:
        nat, cap = [0.0] * k, [0.0] * k
        for b, p in zip(blocks, assign):
            nat[p] += b.nat
            cap[p] += b.cap
        single = [assign.count(p) == 1 for p in range(k)]
        return [0.0 if nat[p] > USABLE and not single[p] else min(1.0, (nat[p] + cap[p]) / USABLE) for p in range(k)]

    def in_order(k: int) -> Optional[List[int]]:
        best: Dict[tuple, tuple] = {(0, 0): (1.0, [])}
        for n in range(1, k + 1):
            for j in range(1, m + 1):
                cand = []
                for i in range(j):
                    if (n - 1, i) in best:
                        f = fills([0] * i + [1] * (j - i), 2)[1] if j - i else 0.0
                        cand.append((min(best[(n - 1, i)][0], f), best[(n - 1, i)][1] + [n - 1] * (j - i)))
                if cand:
                    best[(n, j)] = max(cand, key=lambda c: c[0])
        return best[(k, m)][1] if (k, m) in best else None

    def improve(assign: List[int], k: int) -> List[int]:
        cur = min(fills(assign, k))
        while True:
            top = None
            for i in range(2, m):
                for p in range(k):
                    if p == assign[i]:
                        continue
                    for j in [None] + [x for x in range(2, m) if assign[x] == p]:
                        trial = list(assign)
                        trial[i] = p
                        if j is not None:
                            trial[j] = assign[i]
                        if len(set(trial)) < k:
                            continue
                        f = min(fills(trial, k))
                        if f > cur + 0.005 and (top is None or f > top[0]):
                            top = (f, trial)
            if top is None:
                return assign
            cur, assign = top

    options = []
    for k in range(1, min(MAX_SHEETS, m) + 1):
        assign = in_order(k)
        if assign is not None:
            assign = improve(assign, k) if k > 1 else assign
            options.append((min(fills(assign, k)), k, assign))
    if not options:
        return [list(blocks)]
    _, k, assign = next((o for o in options if o[0] >= FILL_GOAL), max(options, key=lambda o: (o[0], -o[1])))
    return [[b for b, p in zip(blocks, assign) if p == n] for n in range(k)]


def _sheet(page: List[Block]) -> str:
    extra = _share(USABLE - sum(b.nat for b in page), [b.cap for b in page])
    return "".join(b.draw(e) for b, e in zip(page, extra))


def _css() -> str:
    c = COLORS
    return f"""
.sheet + .sheet {{ break-before:page; page-break-before:always; }}
.cover-sub {{ margin-bottom:4px; }}
.meta-row {{ gap:14px; margin-bottom:6px; }}
.stat-tile.sized {{ box-sizing:border-box; }}
.stat-row {{ margin:4px 0; }}
.stat-value {{ font-size:12.5px; }}
.tg {{ display:inline-block; border:1px solid {c['border']}; border-radius:3px; padding:0 4px; font-size:7px; color:{c['muted']}; font-weight:600; }}
table.cols2, table.cols3 {{ border-collapse:separate; border-spacing:0; }}
table.cols2 td, table.cols3 td {{ border:none; vertical-align:top; padding:0 3px; background:none; }}
table.cols2 td:first-child {{ padding:0 14px 0 0; }} table.cols2 td:last-child {{ padding:0 0 0 14px; }}
table.cols2 tr, table.cols3 tr {{ background:none; }}
table.cols3 td {{ width:33.3%; border:1px solid {c['border']}; border-radius:4px; background:#fff; }}
table.bars td {{ border:none; padding:2px 4px 2px 0; vertical-align:middle; }}
table.bars tr {{ background:none; }}
table.bars td.n {{ white-space:nowrap; font-weight:700; width:20%; }}
.trk {{ height:7px; background:{c['track_bg']}; border-radius:3px; }} .trk div {{ height:7px; border-radius:3px; }}
td {{ overflow-wrap:anywhere; }}
td.n {{ text-align:right; }}
ul.tight, ol {{ margin:3px 0 0; padding-left:15px; font-size:8.6px; }} ul.tight li, ol li {{ margin:1.5px 0; }}
.callout {{ background:{c['surface']}; border:1px solid {c['border']}; border-left:3px solid {c['accent']}; border-radius:0 5px 5px 0; padding:5px 9px; margin-top:6px; font-size:8.8px; }}
.callout b {{ color:{c['primary_dark']}; }}
.callout.note {{ border-left-color:{c['primary_dark']}; }}
"""


def render_sizing_brief(vms: List[sizing.VmSpec], params: sizing.SizingParams, profiles: List[sizing.HostProfile],
                        existing: Optional[List[Dict[str, Any]]] = None, currency: str = "VND", logo_data_url: Optional[str] = None,
                        mode: str = "new", target_cluster: Optional[str] = None, include_new: bool = True,
                        report_options: Optional[Dict[str, Any]] = None, **doc_fields) -> str:
    """Same arguments as `report_sizing_full.render_full_html`; `report_options` applies headline / hidden / extra findings and the note
    (the section switches belong to the full report)."""
    opts = dict(report_options or {})
    result = customer_view(sizing.build_sizing(vms, params, profiles))
    _apply_report_options(result, opts)
    generated = _now_str()
    date_txt = generated.split(" ")[-1] if " " in generated else generated
    doc = build_doc(date_txt, **doc_fields)
    brief = sizing_brief(result, vms)
    reuse = mode == "reuse"
    existing = n1_from_pct(existing or [])
    target = _pick_target(existing, target_cluster) if reuse else None
    a, p = result["analysis"], result["params"]
    idx = result["recommendedIndex"]
    best = result["results"][idx] if idx is not None else None
    logo = f'<img class="cover-logo" src="{esc(logo_data_url)}"/>' if logo_data_url else ""
    notes = [x for x in (opts.get("note") or "").splitlines() if x.strip()][:3]
    c, nofit, empty = brief["conclusion"], brief["conclusion"]["noFit"], brief["empty"]
    why = result["recommendation"]["detail"] if nofit else _why(brief.get("options"))
    if opts.get("selectionNote") and not nofit:                  # the note the person preparing the report wrote, as in the full report
        why = (why.rstrip(".") + ". " if why else "") + opts["selectionNote"].strip()
    if reuse and not empty:
        c, why = _reuse_conclusion(target, result["demand"], params.environment.strip() or "dự án mới", best["hostsTotal"], include_new and not nofit), ""
    scope = brief.get("costScope") or ""
    blocks: List[Optional[Block]] = [_head_block(doc, params, logo), _conclusion_block(c, why, notes),
                                      _tiles_block(c["cards"], next((v for k, v in SCOPE_SUB.items() if scope.startswith(k)), ""))]
    if reuse:
        blocks.append(_existing_block(existing, target))
    if nofit and not reuse:
        blocks += _no_fit_blocks(best, params, vms)
    elif not empty and not nofit and (not reuse or include_new):
        blocks += [_waterfall_block(brief["waterfall"]) if brief["waterfall"] else None, _arch_block(best, params, result)]
        blocks += _options_blocks(brief["options"], p, best["redundancy"], scope)
        blocks += [_assumption_block(brief["assumptions"]), _cards_block(brief["optimizations"])]
        if brief["growth"]:
            blocks.append(_growth_block(brief["growth"], a["projection"], best["profile"]["name"]))
    if not empty:
        blocks += [_risks_block(a), _plan_block(a["nextSteps"]), _groups_block(brief["groups"])]
    sheets = "".join(f'<div class="sheet">{_sheet(pg)}</div>' for pg in _paginate([b for b in blocks if b]))
    css = _base_css("Đề xuất cấu hình máy chủ", date_txt) + _exec_visual_css() + _exec_compact_css() + page_css(*page_header(doc, "Bản đề xuất"), date_txt) + _css()
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"/><title>Đề xuất cấu hình máy chủ</title><style>{css}</style></head>'
            f'<body class="exec-compact">{sheets}</body></html>')


def build_sizing_brief_pdf(*args, **kwargs) -> bytes:
    return html_to_pdf_bytes(render_sizing_brief(*args, **kwargs))
