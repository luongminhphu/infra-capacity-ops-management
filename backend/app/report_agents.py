"""PDF "Tuân thủ agent tiêu chuẩn" (A4, HSC): `build_pdf(data, author, view)`, view = technical | executive.
Numbers come from std_agents.compliance.build, the same dict as the page and the Excel.

  Điều hành → kết luận + thẻ số + % đạt theo agent + top hệ thống / cluster thiếu + đề xuất
  Kỹ thuật  → như trên + ma trận VM × agent + VM thiếu theo agent + ô ghép yếu + miễn trừ + nguồn"""
from typing import Any, Dict, List

from .pdf_kit import (bar_rows_html, base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill as _pill,
                      name_ip_cell, now_str, short_date, stat_tiles_html, vn as _vn)
from .report_pdf import _level_glyph        # pdf_kit has no public glyph-only helper (glyph_word adds the level word)

MATRIX_ROWS = 60                      # rows of the matrix in the technical PDF; the rest is in the Excel
GAP_ROWS = 25                         # rows per agent in "VM thiếu"
TOP = 10
STATE = {"ok": "Đạt", "stale": "Mất liên lạc", "missing": "Thiếu", "exempt": "Miễn trừ", "unknown": "Chưa rõ", "na": "Không áp dụng"}
_GLYPH = {"ok": "ok", "stale": "warn", "missing": "bad", "exempt": "na", "unknown": "na", "na": "na"}


def state_text(cell: Dict[str, Any]) -> str:
    """Plain text of one matrix cell, with the weak-match note ("ghép theo tên") and the source-state note."""
    note = (cell.get("detail") or {}).get("note")
    return STATE[cell["state"]] + (" (ghép theo tên)" if cell.get("weak") else "") + (f" · {note}" if note else "")


def owner_text(r: Dict[str, Any]) -> str:
    """Owner cell as the Hệ thống & Owner page shows it: a system has an owner only once it has an owner e-mail."""
    if r.get("ownerEmail"):
        return r.get("ownerName") or r["ownerEmail"]
    return "Chưa có owner" if r.get("system") else ""


def gap_lines(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One line per VM × agent that is missing / out of contact (shared with the Excel)."""
    agents = {a["code"]: a for a in d["agents"]}
    out = []
    for r in d["rows"]:
        for code, c in r["cells"].items():
            if c["state"] in ("missing", "stale"):
                det = c.get("detail") or {}
                out.append({"vm": r["name"], "ip": r.get("ip"), "owner": owner_text(r), "agent": agents[code]["label"], "code": code, "state": state_text(c),
                            "lastCheckin": det.get("lastCheckin"), "source": det.get("source")})
    return out


def unmatched_lines(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Agents no VM was matched to (shared with the Excel); empty unless the caller built the dict with reverse=True or an owner filter is off."""
    label = {a["code"]: a["label"] for a in d["agents"]}
    return [{"agent": label.get(u.get("agent"), u.get("agent")), "source": u.get("source"), "hostname": u.get("hostname"),
             "ips": ", ".join(u.get("ips") or []), "os": u.get("os"), "lastCheckin": u.get("lastCheckin"), "state": u.get("state"),
             "reason": u.get("reason")} for u in d.get("unmatched") or []]


def exempt_lines(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One line per exempted VM × agent (shared with the Excel)."""
    label = {a["code"]: a["label"] for a in d["agents"]}
    return [{"vm": r["name"], "ip": r.get("ip"), "agent": label[code], "reason": c["detail"]["reason"], "by": c["detail"].get("by"),
             "expiresOn": c["detail"].get("expiresOn")}
            for r in d["rows"] for code, c in r["cells"].items() if c["state"] == "exempt"]


def _capped(n: int) -> str:
    """Suffix of a list cut at GAP_ROWS lines."""
    return f" (hiển thị {GAP_ROWS}, xem Excel)" if n > GAP_ROWS else ""


def na_lines(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """VMs whose every cell is "Không áp dụng" with the reason (appliance rule / marked / out-of-scope OS / new VM); shared with the Excel."""
    out = []
    for r in d["rows"]:
        why = [(c.get("detail") or {}).get("reason") for c in r["cells"].values()]
        if all(c["state"] == "na" for c in r["cells"].values()) and any(why):
            out.append({"vm": r["name"], "ip": r.get("ip"), "reason": next(w for w in why if w)})
    return out


def _top_groups(d: Dict[str, Any]) -> List[tuple]:
    """(name, kind, VMs with a gap) ranked, system first and the cluster when the VM has no system."""
    n: Dict[tuple, int] = {}
    for r in d["rows"]:
        if any(c["state"] in ("missing", "stale") for c in r["cells"].values()):
            key = (r["system"], "hệ thống") if r.get("system") else (r.get("cluster") or "—", "cluster")
            n[key] = n.get(key, 0) + 1
    return sorted(((k[0], k[1], v) for k, v in n.items()), key=lambda t: (-t[2], t[0]))[:TOP]


def _cell_html(c: Dict[str, Any]) -> str:
    return f'{_level_glyph(_GLYPH[c["state"]], 8)} <span style="font-size:7px">{esc(STATE[c["state"]])}{"*" if c.get("weak") else ""}</span>'


def _actions(d: Dict[str, Any]) -> List[str]:
    out = []
    for s in sorted((s for s in d["stats"] if s["pct"] is not None and (s["missing"] or s["stale"])), key=lambda s: s["pct"])[:3]:
        parts = ([f"cài cho {_vn(s['missing'])} VM thiếu"] if s["missing"] else []) + ([f"kiểm tra {_vn(s['stale'])} VM mất liên lạc"] if s["stale"] else [])
        out.append(f"{s['label']} ({_vn(s['pct'], 1)} %): " + ", ".join(parts) + ".")
    return out


def _exec_part(d: Dict[str, Any], bar_mm: float) -> str:
    t = d["total"]
    worst = t["level"] or "na"
    tiles = [{"label": "VM đạt đủ agent", "value": "—" if t["pct"] is None else f"{_vn(t['pct'], 1)} %",
              "sub": f"{_vn(t['full'])} / {_vn(t['den'])} VM", "cls": worst}]
    tiles += [{"label": s["label"], "value": "—" if s["pct"] is None else f"{_vn(s['pct'], 1)} %",
               "sub": "Chưa có nguồn" if not s["configured"] else f"{_vn(s['missing'])} thiếu · {_vn(s['stale'])} mất liên lạc", "cls": s["level"] or "na"}
              for s in d["stats"]]
    bars = [(s["label"], s["pct"] / 100, f"{_vn(s['pct'], 1)} %", f"{_vn(s['ok'])} / {_vn(s['den'])} VM · {s['desc']}")
            for s in d["stats"] if s["pct"] is not None]
    top = _top_groups(d)
    top_html = _table(["Hệ thống / cluster", "Loại", "VM thiếu agent"], [[esc(n), k, _vn(v)] for n, k, v in top], num=(2,)) \
        if top else '<div class="small-note">Không có VM nào thiếu agent.</div>'
    acts = _actions(d)
    acts_html = "<ul>" + "".join(f"<li>{esc(a)}</li>" for a in acts) + "</ul>" if acts else '<div class="small-note">Không cần xử lý thêm.</div>'
    return f"""<div class="exec-brief {worst}">
    <div class="exec-brief-head">{_pill(worst) if t['level'] else ''}<span class="exec-brief-title">Tổng kết — VM có đủ agent tiêu chuẩn</span></div>
    <div class="exec-brief-headline">{esc(d['conclusion'])}</div>
    <div class="stat-row" style="margin-bottom:0;">{stat_tiles_html(tiles, 5)}</div>
  </div>
  <div class="section"><div class="section-title">1. Tỷ lệ đạt theo agent</div>{bar_rows_html(bars, min(45, bar_mm * 4 / len(bars))) if bars else '<div class="small-note">Chưa có nguồn agent nào đồng bộ được.</div>'}</div>
  <div class="section"><div class="section-title">2. Hệ thống / cluster thiếu agent nhiều nhất</div>{top_html}</div>
  <div class="section"><div class="section-title">3. Đề xuất hành động</div>{acts_html}</div>"""


def _tech_part(d: Dict[str, Any]) -> str:
    agents = d["agents"]
    rows = d["rows"]
    shown = rows[:MATRIX_ROWS]
    cut = f'<div class="small-note">Hiển thị {_vn(len(shown))} / {_vn(len(rows))} VM (xem Excel để có đủ). * = ghép theo tên, độ tin cậy vừa.</div>' \
        if len(rows) > len(shown) else '<div class="small-note">* = ghép theo tên, độ tin cậy vừa.</div>'
    matrix = _table(["VM", "Cluster", "Hệ thống"] + [a["label"] for a in agents] + ["Đạt"],
                    [[name_ip_cell(r["name"], r.get("ip")), esc(r.get("cluster") or "—"), esc(r.get("system") or "—")]
                     + [_cell_html(r["cells"][a["code"]]) for a in agents] + [f"{r['okCount']}/{r['applicable']}"] for r in shown], num=(3 + len(agents),)) \
        if rows else '<div class="small-note">Chưa có VM trong phạm vi.</div>'
    gaps = gap_lines(d)
    gap_html = ""
    for a in agents:
        g = [x for x in gaps if x["code"] == a["code"]]
        if g:
            gap_html += f'<div class="small-note"><b>{esc(a["label"])}</b> — {_vn(len(g))} VM' + _capped(len(g)) + "</div>" + \
                _table(["VM", "Trạng thái", "Liên lạc cuối", "Nguồn"],
                       [[name_ip_cell(x["vm"], x["ip"]), esc(x["state"]), esc(short_date(x["lastCheckin"])), esc(x["source"] or "—")] for x in g[:GAP_ROWS]])
    weak = _table(["Agent", "Ghép yếu (đang đạt)"], [[esc(s["label"]), _vn(s["weak"])] for s in d["stats"]], num=(1,))
    exm = [[name_ip_cell(x["vm"], x["ip"]), esc(x["agent"]), esc(x["reason"]), esc(x["by"] or "—"),
            esc(short_date(x["expiresOn"]) if x["expiresOn"] else "Không hạn")] for x in exempt_lines(d)]
    exm_html = _table(["VM", "Agent", "Lý do", "Người đặt", "Hết hạn"], exm) if exm else '<div class="small-note">Không có miễn trừ còn hạn.</div>'
    src = _table(["Agent", "Nguồn", "Chưa rõ", "Không áp dụng"], [[esc(s["label"]), "Đã khai báo" if s["configured"] else "Chưa khai báo", _vn(s["unknown"]), _vn(s["na"])]
                                                                for s in d["stats"]], num=(2, 3))
    um = unmatched_lines(d)
    um_html = (f'<div class="small-note">{_vn(len(um))} agent' + _capped(len(um)) + "</div>" +
               _table(["Agent", "Máy", "IP", "Trạng thái", "Liên lạc cuối", "Lý do"],
                      [[esc(u["agent"]), esc(u["hostname"] or "—"), esc(u["ips"] or "—"), esc(u["state"] or "—"), esc(short_date(u["lastCheckin"])), esc(u["reason"] or "—")]
                       for u in um[:GAP_ROWS]])) if um else '<div class="small-note">Mọi agent đã ghép được với một VM.</div>'
    na = na_lines(d)
    na_html = (f'<div class="small-note">{_vn(len(na))} VM' + _capped(len(na)) + "</div>" +
               _table(["VM", "Lý do"], [[name_ip_cell(x["vm"], x["ip"]), esc(x["reason"])] for x in na[:GAP_ROWS]])) \
        if na else '<div class="small-note">Không có VM nào bị loại khỏi phạm vi agent.</div>'
    return f"""<div class="section"><div class="section-title">4. Ma trận VM × agent</div>{matrix}{cut}</div>
  <div class="section"><div class="section-title">5. VM thiếu hoặc mất liên lạc theo agent</div>{gap_html or '<div class="small-note">Không có.</div>'}</div>
  <div class="section"><div class="section-title">6. Ô ghép yếu</div>{weak}</div>
  <div class="section"><div class="section-title">7. Miễn trừ</div>{exm_html}</div>
  <div class="section"><div class="section-title">8. Trạng thái nguồn dữ liệu</div>{src}</div>
  <div class="section"><div class="section-title">9. Agent không khớp VM</div>{um_html}</div>
  <div class="section"><div class="section-title">10. VM không áp dụng agent</div>{na_html}</div>"""


def render_html(d: Dict[str, Any], author: str, view: str = "technical") -> str:
    generated = now_str()
    title = "Tuân thủ agent tiêu chuẩn — " + ("điều hành" if view == "executive" else "kỹ thuật")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Tuân thủ agent', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Tuân thủ agent · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">{esc(title)}</div>
    <div class="meta-row"><span>VM: <b>{_vn(d['total']['vms'])}</b></span><span>Phạm vi: <b>{esc(d.get('ownerScope') or 'toàn bộ')}</b></span>
      <span>Lập bởi: <b>{esc(author)}</b></span></div>
  </div></div>
  {_exec_part(d, 22 if view == "executive" else 11)}   <!-- bar height fills the one-page executive sheet -->
  {_tech_part(d) if view == "technical" else ''}
</body></html>"""


def build_pdf(d: Dict[str, Any], author: str, view: str = "technical") -> bytes:
    return html_to_pdf_bytes(render_html(d, author, view))
