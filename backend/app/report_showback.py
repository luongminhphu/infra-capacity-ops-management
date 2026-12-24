"""PDF "Chi phí hạ tầng theo hệ thống" (showback, A4, HSC) — ICO v2 G9e. Numbers from showback.service.report.

  Tổng kết → 1 Cơ cấu chi phí → 2 Theo hệ thống → 3 Theo phòng ban → 4 Đơn giá và cách tính"""
from typing import Any, Dict, List

from .pdf_kit import bar_rows_html, base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, now_str, stat_tiles_html, vn as _vn
from .showback.calc import COLUMNS, NO_PRICE, missing_note


def _cell(g: Dict[str, Any], parts: tuple, missing: List[str]) -> str:
    return NO_PRICE if all(p in missing for p in parts) else _vn(sum(g[p] for p in parts))


def _rows(groups, missing):
    return [[esc(g["label"]), _vn(g["vms"]), _vn(g["vcpu"]), _vn(g["ramGB"]), _vn(g["diskGB"]), *[_cell(g, c, missing) for c in COLUMNS],
             f"<b>{_vn(g['total'])}</b>"] for g in groups]


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    t, pr = d["totals"], d["prices"]
    miss = d.get("missing") or []
    gap = f" Tổng {missing_note(miss)} (chưa có đơn giá)." if miss else ""
    head = ["VM", "vCPU", "RAM (GB)", "Disk (GB)", "CPU + RAM", "Disk + backup", "License", "Tổng / tháng"]
    top = d["bySystem"][:3]
    headline = f"Hạ tầng ảo hoá: {_vn(t['total'])} đ / tháng cho {_vn(t['vms'])} VM (năm tài chính {d['year']}, đơn giá nội bộ, chưa VAT).{gap}"
    lst = "".join(f'<li class="rec-sum-item"><span class="rec-num">{i}</span><span class="rec-sum-text">{esc(g["label"])}: {_vn(g["total"])} đ / tháng '
                  f'({_vn(g["vms"])} VM)</span></li>' for i, g in enumerate(top, 1))
    tiles = stat_tiles_html([
        {"label": "Tổng / tháng", "value": _vn(t["total"]), "sub": "đồng, chưa VAT", "cls": "na"},
        {"label": "CPU + RAM", "value": _cell(t, COLUMNS[0], miss), "sub": "VM đang bật", "cls": "na"},
        {"label": "Disk + backup", "value": _cell(t, COLUMNS[1], miss), "sub": "", "cls": "na"},
        {"label": "License Windows", "value": _cell(t, COLUMNS[2], miss), "sub": "", "cls": "na"}])
    ranked = sorted(d["byDepartment"] or d["bySystem"], key=lambda g: -g["total"])[:6]
    kinds = [(n, sum(t[p] for p in c)) for n, c in zip(("CPU + RAM", "Disk + backup", "License Windows"), COLUMNS) if not all(p in miss for p in c)]
    if t["total"]:  # every bar = share of the month total: departments (top 6), then the cost kinds
        bars = [(g["label"], g["total"] / t["total"], f"{_vn(g['total'])} đ", f"{_vn(g['vms'])} VM · {_vn(100 * g['total'] / t['total'])} % tổng") for g in ranked]
        bars += [(n, v / t["total"], f"{_vn(v)} đ", f"{_vn(100 * v / t['total'])} % tổng") for n, v in kinds]
        title = "Cơ cấu chi phí (đồng / tháng)"
    else:  # no price set yet: the same view on the allocated vCPU
        vcpu = sum(g["vcpu"] for g in d["bySystem"])
        bars = [(g["label"], g["vcpu"] / vcpu, f"{_vn(g['vcpu'])} vCPU", f"{_vn(g['vms'])} VM · {_vn(g['ramGB'])} GB RAM · {_vn(g['diskGB'])} GB disk")
                for g in sorted(d["bySystem"], key=lambda g: -g["vcpu"])[:6]] if d["bySystem"] and vcpu else []
        title = "Tài nguyên đang cấp theo hệ thống (chưa có đơn giá)"
    b = d.get("basis") or {}
    prices = _table(["Hạng mục", "Đơn giá (đ / tháng)"],
                    [[name, NO_PRICE if part in miss else _vn(v)] for name, part, v in (
                        ("vCPU", "cpu", pr["vcpu"]), ("GB RAM", "ram", pr["ram_gb"]), ("GB disk (mặc định)", "disk", pr["disk_gb"].get("", 0)),
                        ("GB backup (front-end)", "backup", pr["backup_gb"]), ("VM Windows (license)", "license", pr["win_vm"]))], (1,))
    note = (f"Gợi ý từ chi phí: Opex hạ tầng năm {d['year']} {_vn(b.get('opexYear'))} đ / 12 + Capex 5 năm {_vn(b.get('capex5y'))} đ / 60 = "
            f"{_vn(b.get('monthly'))} đ / tháng, chia vCPU 50 % · RAM 35 % · disk 15 % theo tài nguyên đang cấp. Đơn giá dùng là số người duyệt nhập.") if b else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Chi phí hạ tầng theo hệ thống', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Showback · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Chi phí hạ tầng theo hệ thống — năm {d['year']}</div>
    <div class="meta-row"><span>Showback (không thu tiền)</span>{f'<span>Phạm vi: <b>{esc(d["ownerScope"])}</b></span>' if d.get('ownerScope') else ''}<span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief na">
    <div class="exec-brief-head"><span class="exec-brief-title">Tổng kết</span></div>
    <div class="exec-brief-headline">{esc(headline)}</div>
    {f'<ol class="rec-sum">{lst}</ol>' if lst else ''}
    <div class="stat-row" style="margin-bottom:0;">{tiles}</div>
  </div>
  <div class="section"><div class="section-title">1. {title}</div>{bar_rows_html(bars, min(13, max(8, 66 / len(bars)))) if bars else ''}</div>
  <div class="section"><div class="section-title">2. Theo hệ thống (đồng / tháng)</div>{_table(['Hệ thống'] + head, _rows(d['bySystem'], miss), tuple(range(1, 9)))}</div>
  <div class="section"><div class="section-title">3. Theo phòng ban (đồng / tháng)</div>{_table(['Phòng ban'] + head, _rows(d['byDepartment'], miss), tuple(range(1, 9)))}</div>
  <div class="section"><div class="section-title">4. Đơn giá và cách tính</div>{prices}
    <div class="small-note">VM tắt chỉ tính disk và backup. Backup tính theo dung lượng đã dùng của VM có bản backup trong catalog. {esc(note)}</div></div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
