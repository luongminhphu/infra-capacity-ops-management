"""PDF "Mô phỏng sự cố" (A4, HSC) — numbers come from outage.service.run (JSON-ready, as GET /api/outage returns it).

  Trang 1 (một tấm đầy: kết luận, biểu đồ, chuỗi đổ, giả định) → trang 2 bắt đầu bằng 1 Theo hệ thống → 2 Kịch bản phục hồi (có Gantt)
  → 3 Phụ lục VM chảy tiếp ngay sau đó, nên mọi trang trừ trang cuối đầy (test_outage_report đo bằng pdfplumber)."""
import textwrap
from typing import Any, Dict, List, Tuple

from .dr.rules import parse_rpo
from .outage.calc import STATES, parse_target
from .pdf_kit import COLORS, base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, level_pill, now_str, stat_tiles_html, vn as _vn
from .shared.levels import LEVEL_TEXT, worst
from .spend.service import money_vn
from .timeutil import parse_iso_to_vn_str

STATE_TEXT = dict(zip(STATES, ("Tự chạy lại (HA)", "Khôi phục tại site", "Khôi phục sang site dự phòng", "Chờ sửa hạ tầng", "Mất hẳn")))
HAS_ASSUMED = {"assumedRestorePoints": "{} VM dùng bản sao lưu có vị trí giả định", "imagesNoUnitInfo": "{} bản sao lưu không rõ storage unit",
               "unitsUnknownLocation": "{} storage unit chưa khai báo vị trí", "haUnknown": "{} VM thuộc cluster chưa rõ HA",
               "ambiguousClients": "{} VM trùng client backup"}
VM_CAP = 300                                                  # PDF appendix rows; the Excel file carries every VM


TARGET_TEXT = {"host": "Host", "cluster": "Cluster", "datastore": "Datastore", "array": "Mảng", "vcenter": "vCenter", "site": "Site"}


def target_label(t: str) -> str:
    """'datastore:vc-acc:DS1' -> 'Datastore DS1 (vc-acc)'; a string parse_target rejects is shown as is."""
    try:
        p = parse_target(t)
    except ValueError:
        return t
    name = p.get("name") or p.get("key") or p.get("vcenterKey")
    return f"{TARGET_TEXT[p['type']]} {name}" + (f" ({p['vcenterKey']})" if p["type"] in ("host", "cluster", "datastore") else "")


def target_labels(d: Dict[str, Any]) -> str:
    return ", ".join(target_label(t) for t in d["targets"])


def hours(minutes) -> str:
    return "—" if minutes is None else _vn(minutes / 60, 1)


def loss_text(h, lost) -> str:
    return "mất hẳn" if lost else _vn(h, 1)


def _rto(d: Dict[str, Any]) -> Dict[int, float]:
    return parse_rpo(d["params"].get("rto") or "")


def _rpo(d: Dict[str, Any]) -> Dict[int, float]:
    return parse_rpo(d["params"].get("rpo") or "")


def headline(d: Dict[str, Any]) -> str:
    k = d["kpi"]
    over = sum(bool(s.get("overRto")) and s.get("systemId") is not None for s in d["systems"])
    no_owner = "; nhóm VM chưa có owner vượt RTO" if any(s.get("overRto") and s.get("systemId") is None for s in d["systems"]) else ""
    main = f"Mất {_vn(k['recoveryHours'], 1)} giờ để chạy lại toàn bộ"
    if k["lostVms"]:                                            # lost VMs never come back: no "toàn bộ"
        back = [v["downHours"] for v in d["vms"] if v["state"] != "lost"]
        main = (f"Sau {_vn(max(back), 1)} giờ chỉ chạy lại được {_vn(len(back))} / {_vn(len(d['vms']))} VM" if back else "Không VM nào chạy lại được") \
            + f"; {_vn(k['lostVms'])} VM mất hẳn dữ liệu"
    return f"{main}. {_vn(over)} hệ thống vượt RTO{no_owner}."


def kpi_rows(d: Dict[str, Any]) -> List[Tuple[str, str, str]]:
    """(label, value, sub) — one list for the PDF tiles and the Excel summary."""
    k, st = d["kpi"], d["kpi"]["vmStates"]
    return [("VM ngừng", _vn(sum(st.values())), f"{_vn(d['coverage']['poweredOnVms'])} VM đang bật"),
            ("HA tự chạy lại", _vn(st["ha"]), ""),
            ("Khôi phục từ backup", _vn(st["restore_local"] + st["restore_dr"]), "tại site hoặc site dự phòng"),
            ("Chờ sửa hạ tầng", _vn(st["wait_repair"]), ""),
            ("Mất hẳn", _vn(st["lost"]), "không có bản sao lưu"),
            ("Chi phí hạ tầng ước tính", money_vn(int(k["totalCost"])) if k["totalCost"] or not k["costMissing"] else "—", f"{_vn(k['costMissing'])} VM chưa có đơn giá" if k["costMissing"] else "showback, không phải thiệt hại"),
            ("Hệ thống vỡ SLA", _vn(k["slaBreached"]), "trong tháng")]


def param_rows(d: Dict[str, Any]) -> List[Tuple[str, str]]:
    p = d["params"]
    rto, rpo = _rto(d), _rpo(d)
    ha = {"assume_on": "coi là bật HA", "assume_off": "coi là tắt HA"}.get(p.get("haUnknown"), "theo dữ liệu")
    return [("Thời điểm sự cố", parse_iso_to_vn_str(d["at"])),
            ("HA khởi động lại", f"{_vn(p['haRestartMin'], 1)} phút (cluster chưa rõ HA: {ha})"),
            ("Tốc độ khôi phục", f"{_vn(p['restoreMBps'], 1)} MB/s ({p['restoreMBpsSource']})"),
            ("Luồng khôi phục song song", _vn(p["streams"])),
            ("Thời gian sửa phần cứng", f"{_vn(p['repairHours'], 1)} giờ"),
            ("RTO mức 1 / 2 / 3 / 4", " / ".join(_vn(rto[i], 1) for i in range(1, 5)) + " giờ"),
            ("RPO mức 1 / 2 / 3 / 4", " / ".join(_vn(rpo[i], 1) for i in range(1, 5)) + " giờ"),
            ("Dữ liệu vCenter lúc", parse_iso_to_vn_str(d["dataAt"]) + (f" (cũ nhất {parse_iso_to_vn_str(d['dataOldestAt'])})"
                                                                          if d["dataOldestAt"] != d["dataAt"] else "")),
            ("VM bật có hệ thống / có backup", f"{_vn(d['coverage']['withSystem'])} / {_vn(d['coverage']['withBackup'])} trên {_vn(d['coverage']['poweredOnVms'])}")]


def _dead_parts(d: Dict[str, Any]) -> List[str]:
    """"3 host", "2 datastore"… of the infrastructure that stops (empty when nothing does)."""
    return [f"{_vn(len(d[k]))} {w}" for k, w in (("deadHosts", "host"), ("deadDatastores", "datastore"), ("deadArrays", "mảng storage"),
                                                  ("deadUnits", "storage unit")) if d[k]]


def scope_line(d: Dict[str, Any]) -> str:
    return "Phạm vi sự cố: " + (", ".join(_dead_parts(d)) or "không có thiết bị nào ngừng") + ". Mục tiêu: " + target_labels(d)


def note_lines(d: Dict[str, Any]) -> List[str]:
    a = d["kpi"]["assumptions"]
    return [HAS_ASSUMED[k].format(_vn(v)) for k, v in a.items() if v and k in HAS_ASSUMED] + list(d["assumptions"]) + list(d["warnings"])


def timeline_svg(d: Dict[str, Any], width: int = 680, height: int = 190) -> str:
    """Step chart: % of stopped VMs running again by hour; dashed marks = RTO of criticality 1 and 2."""
    total = sum(d["kpi"]["vmStates"].values())
    rto = _rto(d)
    pts = [(t["minute"] / 60, 100.0 * t["running"] / total) for t in d["timeline"]] if total else []
    if not pts:
        return ""
    repair = d["params"]["repairHours"] if any(d["kpi"]["vmStates"][k] for k in ("wait_repair", "lost")) else 0
    xmax = max(pts[-1][0], rto[1], rto[2], repair) * 1.05 or 1
    l, r, t, b = 36, 10, 10, 24
    px = lambda h: l + (width - l - r) * h / xmax          # noqa: E731
    py = lambda v: t + (height - t - b) * (1 - v / 100)   # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           f'<rect x="{l}" y="{t}" width="{width - l - r}" height="{height - t - b}" fill="{COLORS["surface"]}"/>']
    for v in (0, 25, 50, 75, 100):
        out.append(f'<line x1="{l}" x2="{width - r}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="#FFFFFF" stroke-width="1"/>'
                   f'<text x="{l - 4}" y="{py(v) + 3:.1f}" font-size="8" text-anchor="end" fill="{COLORS["muted"]}">{v}%</text>')
    step = next(s for s in (1, 2, 4, 6, 12, 24, 48, 72, 168, 336, 720, 2160) if xmax / s <= 8 or s == 2160)
    for h in range(0, int(xmax) + 1, step):
        out.append(f'<text x="{px(h):.1f}" y="{height - 8}" font-size="8" text-anchor="middle" fill="{COLORS["muted"]}">{h} giờ</text>')
    for crit in (1, 2):
        x = px(rto[crit])
        end = x - l > 90                                       # label left of the line, or right of it when too close to the axis
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{t}" y2="{height - b}" stroke="{COLORS["bad"]}" stroke-width="1" stroke-dasharray="4 3"/>'
                   f'<text x="{x + (-2 if end else 3):.1f}" y="{t + 9 + 10 * (crit - 1)}" font-size="8" text-anchor="{"end" if end else "start"}" fill="{COLORS["bad"]}">RTO mức {crit}: {_vn(rto[crit], 1)} giờ</text>')
    if repair:
        x = px(repair)
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{t}" y2="{height - b}" stroke="{COLORS["muted"]}" stroke-width="1" stroke-dasharray="2 3"/>'
                   f'<text x="{x - 2:.1f}" y="{height - b - 4}" font-size="8" text-anchor="end" fill="{COLORS["muted"]}">Chờ sửa: {_vn(repair, 1)} giờ</text>')
    path = f"M{px(pts[0][0]):.1f},{py(pts[0][1]):.1f}" + "".join(f" H{px(x):.1f} V{py(y):.1f}" for x, y in pts[1:]) + f" H{px(xmax):.1f}"
    out.append(f'<path d="{path}" fill="none" stroke="{COLORS["primary"]}" stroke-width="2"/></svg>')
    return "".join(out)


STATE_FILL = dict(zip(STATES, ("ok", "primary", "accent", "warn", "bad")))


def cascade_svg(d: Dict[str, Any], width: int = 680) -> str:
    """Target -> stopped infrastructure -> the five VM outcomes (as the web page shows the cascade)."""
    st = d["kpi"]["vmStates"]
    bh, gap = 24, 5
    height = len(STATES) * (bh + gap) - gap

    def box(x, w, y, h, lines, bold=False, fill=COLORS["surface"]):
        ty = y + (h - 12 * len(lines)) / 2 + 9
        return (f'<rect x="{x}" y="{y:.1f}" width="{w}" height="{h:.1f}" rx="4" fill="{fill}" stroke="{COLORS["border"]}"/>'
                + "".join(f'<text x="{x + 8}" y="{ty + 12 * i:.1f}" font-size="9" font-weight="{700 if bold else 400}" fill="{COLORS["ink"]}">{esc(ln)}</text>'
                          for i, ln in enumerate(lines)))

    tgt = textwrap.wrap(target_labels(d), 26)[:9] or ["—"]
    infra = _dead_parts(d) or ["Không có thiết bị ngừng"]
    infra.append(f"{_vn(sum(st.values()))} VM ngừng")
    mid_y = (height - 14 * len(infra) - 8) / 2
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           box(0, 170, (height - 12 * len(tgt) - 12) / 2, 12 * len(tgt) + 12, tgt, True),
           box(215, 150, mid_y, 14 * len(infra) + 8, infra)]
    cy = height / 2
    out.append(f'<line x1="170" x2="215" y1="{cy}" y2="{cy}" stroke="{COLORS["muted"]}" stroke-width="1.5"/>')
    for i, k in enumerate(STATES):
        y = i * (bh + gap)
        out.append(f'<line x1="365" x2="410" y1="{cy}" y2="{y + bh / 2}" stroke="{COLORS["muted"]}" stroke-width="1"/>'
                   + box(410, width - 410, y, bh, [STATE_TEXT[k]]) + f'<rect x="410" y="{y}" width="5" height="{bh}" rx="2" fill="{COLORS[STATE_FILL[k]]}"/>'
                   f'<text x="{width - 8}" y="{y + bh / 2 + 4}" font-size="11" font-weight="800" text-anchor="end" fill="{COLORS["ink"]}">{_vn(st[k])} VM</text>')
    return "".join(out) + "</svg>"


def gantt_svg(start, done, top, width: int = 110) -> str:
    """One scenario step as a bar on a 0..top minutes track; empty string when the step has no time."""
    if start is None or done is None or not top:
        return "—"
    x, w = width * start / top, max(2.0, width * (done - start) / top)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="10" viewBox="0 0 {width} 10"><rect width="{width}" height="10" rx="2" fill="{COLORS["surface2"]}"/>'
            f'<rect x="{x:.1f}" width="{min(w, width - x):.1f}" height="10" rx="2" fill="{COLORS["primary"]}"/></svg>')


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = now_str()
    lv = worst("ok", *[s["level"] for s in d["systems"] if s["level"]])
    rto, rpo = _rto(d), _rpo(d)
    tiles = [{"label": a, "value": b, "sub": c, "cls": "na"}
             for a, b, c in kpi_rows(d) + [("Chạy lại toàn bộ", _vn(d["kpi"]["recoveryHours"], 1) + " giờ", "đến khi VM cuối chạy lại")]]   # 8 tiles = an even 4 x 2 grid
    notes = "".join(f"<li>{esc(x)}</li>" for x in note_lines(d))
    params = "".join(f"<tr><td>{esc(a)}</td><td><b>{esc(b)}</b></td></tr>" for a, b in param_rows(d))
    sysrows = _table(["Hệ thống", "Mức QT", "VM", "Chạy lại sau (giờ)", "Mất dữ liệu (giờ)", "RTO / RPO mục tiêu (giờ)", "Kết luận", "Lý do",
                      "Diễn tập gần nhất (RTO đo)"],
                     [[esc(s["system"]), s["criticality"] or "—", _vn(s["vms"]), _vn(s["recoveryHours"], 1), loss_text(s["dataLossHours"], s["dataLossHours"] is None),
                       f"{_vn(rto[s['criticality'] or 3], 1)} / {_vn(rpo[s['criticality'] or 3], 1)}", level_pill(s["level"]) if s["level"] else "—",
                       esc("; ".join(s["reasons"]) or "—"), f"{hours(s['drillRtoMin'])} giờ" if s.get("drillRtoMin") is not None else "—"]
                      for s in d["systems"]], (2, 3, 4))
    top = max((s["doneMin"] or 0 for s in d["scenario"]), default=0)
    scen = _table(["Bước", "Việc", "Mục tiêu", "Bắt đầu (giờ)", "Xong (giờ)", "Thời gian", "Ghi chú"],
                  [[s["step"], esc(s["task"]), esc(s["target"]), hours(s["startMin"]), hours(s["doneMin"]), gantt_svg(s["startMin"], s["doneMin"], top),
                    esc(s["note"] or "—")] for s in d["scenario"]], (0, 3, 4))
    vms = d["vms"][:VM_CAP]
    vmrows = _table(["VM", "IP", "Hệ thống", "Trạng thái", "Lý do", "Đích", "Chạy lại sau (giờ)", "Mất dữ liệu (giờ)"],
                    [[esc(v["vm"]), esc(v["ip"] or "—"), esc(v["system"] or "—"), esc(STATE_TEXT[v["state"]]), esc(v["reason"] or "—"),
                      esc(f"{v['target']['cluster']} · {v['target']['dsName']}" if v.get("target") else "—"), hours(v["doneMin"]),
                      loss_text(v["dataLossHours"], v.get("lostData"))] for v in vms], (6, 7))
    more = f'<div class="small-note">Hiển thị {_vn(len(vms))} / {_vn(len(d["vms"]))} VM đầu; đủ danh sách trong file Excel.</div>' if len(d["vms"]) > VM_CAP else ""
    empty = '<div class="small-note">Không có.</div>'
    chart = timeline_svg(d)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Mô phỏng sự cố', generated)}{exec_visual_css()}
.outage-params td{{padding:2px 10px 2px 0;font-size:9px;vertical-align:top}} .outage-notes{{margin:4px 0 0 14px;padding:0;font-size:9px}}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Mô phỏng sự cố · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Nếu {esc(target_labels(d))} ngừng hoạt động</div>
    <div class="meta-row">{f'<span>Phạm vi: <b>{esc(d["ownerScope"])}</b></span>' if d.get('ownerScope') else ''}<span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="exec-brief {lv}">
    <div class="exec-brief-head"><span class="status-pill {lv}">{esc(LEVEL_TEXT[lv])}</span><span class="exec-brief-title">Kết luận</span></div>
    <div class="exec-brief-headline">{esc(headline(d))}</div>
    <div class="stat-row" style="margin-bottom:0;">{stat_tiles_html(tiles[:4])}</div>
    <div class="stat-row" style="margin-bottom:0;">{stat_tiles_html(tiles[4:])}</div>
  </div>
  <div class="small-note" style="margin:6px 0;">{esc(scope_line(d))}</div>
  <div class="section"><div class="section-title">% VM đã chạy lại theo thời gian</div>{chart or empty}</div>
  <div class="section"><div class="section-title">Chuỗi đổ: từ mục tiêu đến VM</div>{cascade_svg(d)}</div>
  <div class="section"><div class="section-title">Giả định</div><table class="outage-params">{params}</table>
    <ul class="outage-notes">{notes}</ul></div>
  <div class="section" style="break-before:page;margin-top:0;"><div class="section-title">1. Theo hệ thống</div>{sysrows if d['systems'] else empty}</div>
  <div class="section"><div class="section-title">2. Kịch bản phục hồi</div>{scen if d['scenario'] else empty}</div>
  <div class="section"><div class="section-title">3. Phụ lục VM</div>{vmrows if vms else empty}{more}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
