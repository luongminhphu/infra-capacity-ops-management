"""PDF "Flex Appliance" (A4, HSC) — N0b-2b. Numbers from flex.service.report (the page's source); nothing is recomputed here."""
from typing import Any, Dict, List

from .flex.service import fmt_bytes
from .pdf_kit import base_css, data_table as _table, esc, html_to_pdf_bytes, level_pill, now_str, short_date, stat_tiles_html, vn as _vn
from .report_backup_diagnose import CONF_LABEL
from .report_pdf import COLORS
from .timeutil import parse_iso_to_vn_str as vn_time


def size(v) -> str:
    return "—" if v is None else fmt_bytes(v)


def bad_components(node: Dict[str, Any]):
    """(enclosure, type, component) of every component whose level is not ok, plus the count of the rest."""
    bad, ok = [], 0
    for e in node["enclosures"]:
        for t in e["types"]:
            for c in t["components"]:
                if c["level"] == "ok":
                    ok += 1
                else:
                    bad.append((e, t["type"], c))
    return bad, ok


def _capacity_html(c: Dict[str, Any]) -> str:
    days = c["trend"]["daysToFull"]
    tiles = stat_tiles_html([
        {"label": "Vật lý", "value": size(c["totalBytes"]), "sub": "", "cls": "na"},
        {"label": "Cấp phát", "value": size(c["allocatedBytes"]), "sub": f"{_vn(c['allocatedPct'], 1)} % dung lượng vật lý", "cls": c["level"]},
        {"label": "Còn trống", "value": size(c["availableBytes"]), "sub": "", "cls": "na"},
        {"label": "Dự trữ", "value": size(c["reservedBytes"]), "sub": "", "cls": "na"}])
    fc = f"Dự báo cấp phát đầy sau khoảng {_vn(days)} ngày." if days is not None else "Chưa có dự báo đầy."
    vols = _table(["Instance", "Loại", "Volume", "Mount", "Cấp phát", "Immutable"],
                  [[esc(v["instance"] or "—"), esc(v["type"] or "—"), esc(v["name"] or "—"), esc(v["mount"] or "—"), size(v["sizeBytes"]),
                    "Có" if v["immutable"] else "Không"] for v in c["volumes"]], (4,)) if c["volumes"] else ""
    return f"<div class='stat-row'>{tiles}</div><p class='small-note'>{esc(fc)}</p>{vols}<p class='small-note'>{esc(c['note'])}</p>"


def _nodes_html(s: Dict[str, Any]) -> str:
    out = []
    for n in s["nodes"]:
        bad, ok = bad_components(n)
        h = n["hwError"]
        warn = (f"<div class='warn-box'><b>Không đọc được sức khoẻ phần cứng</b> — mã {esc(h['code'])}"
                f"{' từ ' + esc(vn_time(h['lastFailed'])) if h['lastFailed'] else ''}. Trong thời gian này lỗi quạt / nguồn / ổ đĩa không được báo.</div>") if h else ""
        rows = [[level_pill(c["level"]) if c["level"] else "—", esc(f"{t} {c['id']}"), esc(f"{e['kind']} {e['id']}"), esc(c["state"] or "—"),
                 esc(vn_time(c["since"]) if c["since"] else "—")] for e, t, c in bad]
        tbl = _table(["Mức", "Linh kiện", "Enclosure", "Trạng thái", "Từ khi"], rows) if rows else ""
        out.append(f"<h4>{esc(n['name'])} {level_pill(n['level'])}</h4>{warn}{tbl}<p class='small-note'>{_vn(ok)} linh kiện bình thường.</p>")
    return "".join(out) or "<div class='small-note'>Chưa đọc được node nào.</div>"


def _analysis_html(a: Dict[str, Any]) -> str:
    out = []
    for n in a["nodes"]:
        recs = "".join(f"<li>{level_pill(r['level'])} <b>{esc(r['title'])}</b> — {esc(r['action'])}<br><span class='small-note'>{esc(r['why'])}</span></li>"
                       for r in n["recommendations"]) or "<li class='small-note'>Chưa có việc nào cần làm theo dữ liệu hiện có.</li>"
        groups = _table(["Nhóm", "Phạm vi", "7 ngày", "7 ngày trước", "Client", "Mã chính", "Nguyên nhân khả dĩ", "Ngày đỉnh"],
                        [[f"{level_pill(g['level'])} {esc(g['groupLabel'])}", esc(g["scope"]), _vn(g["jobs7"]), _vn(g["jobsPrev7"]), _vn(g["clients7"]),
                          "<br>".join(f"{esc(c['code'])} {esc(c['desc'])} ({_vn(c['jobs'])})" for c in g["topCodes"]),
                          f"{esc(g['cause'])} <span class='small-note'>({esc(CONF_LABEL.get(g['confidence'], g['confidence']))})</span>", esc(short_date(g["peakDay"]))]
                         for g in n["groups"]], (2, 3, 4)) if n["groups"] else "<div class='small-note'>Không có job lỗi trên media server của node trong 14 ngày.</div>"
        pools = _table(["Disk pool", "Đã dùng %", "HWM %", "Trạng thái", "Ngày tới HWM"],
                       [[esc(p["name"]), _vn(p["usedPct"], 1), _vn(p["highWaterPct"], 0), esc(p["state"] or "—"),
                         "Đã vượt" if p["overHwm"]
                         else "—" if (p.get("fill") or {}).get("daysToHwm") is None else _vn(p["fill"]["daysToHwm"])] for p in n["pools"]], (1, 2, 4)) if n["pools"] else ""
        out.append(f"<h4>{esc(n['node'])}</h4><p class='small-note'>{esc(n['trend']['text'])}</p><ul>{recs}</ul>{groups}{pools}")
    limits = "".join(f"<li>{esc(x)}</li>" for x in a["limits"])
    return ("<p><b>Phân tích &amp; đề xuất</b></p><p class='small-note'>Phần cứng là bằng chứng đi kèm, không phải nguyên nhân đã chứng minh.</p>"
            f"{''.join(out)}<ul class='small-note'>{limits}</ul>")


def _source_html(s: Dict[str, Any]) -> str:
    insights = "".join(f"<li>{level_pill(i['level']) if i['level'] != 'info' else ''} {esc(i['text'])}</li>" for i in s["insights"])
    issues = _table(["Mức", "Vấn đề", "Node", "Từ khi"],
                    [[level_pill(i["level"]), f"<b>{esc(i['title'])}</b><br><span class='small-note'>{esc(i['summary'])}</span>", esc(i["node"] or "—"),
                      esc(short_date(i["since"]) if i["since"] else "—")] for i in s["issues"]]) if s["issues"] else "<div class='small-note'>Không có vấn đề.</div>"
    inst = _table(["Instance", "IP", "Ứng dụng", "Phiên bản", "Node", "Trạng thái"],
                  [[esc(i.get("name") or "—"), esc(", ".join(i.get("ips") or []) or "—"), esc(i.get("application") or "—"), esc(i.get("version") or "—"),
                    esc(", ".join(i.get("nodes") or []) or "—"), esc(", ".join(sorted({x.get("status") or "—" for x in i.get("states") or []})) or "—")]
                   for i in s["instances"]]) if s["instances"] else "<div class='small-note'>Không có instance.</div>"
    if s["nbuPools"] is None:
        pools = f"<div class='small-note'>{esc(s['nbuNote'] or '')}</div>"
    else:
        pools = _table(["Disk pool", "Loại", "Tổng", "Đã dùng", "Đã dùng %", "Trạng thái"],
                       [[esc(p["name"]), esc(p["type"] or "—"), size(p["totalBytes"]), size(p["usedBytes"]), _vn(p["usedPct"], 1), esc(p["state"] or "—")]
                        for p in s["nbuPools"]], (2, 3, 4)) if s["nbuPools"] else "<div class='small-note'>NetBackup chưa có disk pool.</div>"
    read = f"đọc lúc {esc(vn_time(s['lastOkAt']))}" if s["lastOkAt"] else "chưa đọc được"
    err = f"<div class='warn-box'>Lỗi đọc: {esc((s['lastError'] or '')[:200])}</div>" if s["state"] == "error" else ""
    cap = _capacity_html(s["capacity"]) if s["capacity"] else "<div class='small-note'>Chưa có số dung lượng.</div>"
    return f"""<div class="section"><div class="section-title">{level_pill(s['level'])} {esc(s['name'])} <span class="small-note">· {read}</span></div>{err}
  <p><b>Nhận định</b></p><ul>{insights}</ul>
  {_analysis_html(s['analysis']) if s.get('analysis') else ''}
  <p><b>Dung lượng</b></p>{cap}
  <p><b>Vấn đề</b></p>{issues}
  <p><b>Linh kiện không bình thường</b></p>{_nodes_html(s)}
  <p><b>Instance</b></p>{inst}
  <p><b>Disk pool NetBackup</b></p>{pools}</div>"""


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    srcs: List[Dict[str, Any]] = d["sources"]
    body = "".join(_source_html(s) for s in srcs) or '<div class="section"><div class="small-note">Chưa khai nguồn Flex Appliance.</div></div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Flex Appliance', generated)}
.warn-box{{border:1px solid {COLORS['warn']};background:{COLORS['warn_bg']};padding:4px 8px;margin:4px 0;}}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Backup · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Flex Appliance — phần cứng và dung lượng</div>
    <div class="meta-row"><span>Lập bởi: <b>{esc(username)}</b></span><span>{_vn(len(srcs))} nguồn</span></div>
  </div></div>
  {body}
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
