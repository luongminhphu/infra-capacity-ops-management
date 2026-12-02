"""PDF "Tổng hợp tài sản & license" (A4, HSC) — numbers from licensing.summary.build, the same as the page and the Excel.

  Thẻ số → Nhu cầu license → Phần cứng → Ảo hoá & HĐH → Endpoint (VM thiếu agent) → Phần mềm"""
from typing import Any, Dict

from .licensing.os_classify import CATEGORY_LABEL
from .pdf_kit import base_css, data_table as _table, esc, exec_visual_css, html_to_pdf_bytes, name_ip_cell, stat_tiles_html, status_pill, vn as _vn
from .report_license import STATUS_TXT
from .timeutil import parse_iso_to_vn_str

MAX_MISSING = 200
CONF = {"high": "Cao", "medium": "Trung bình", "low": "Thấp"}


def _pill(status) -> str:
    if status not in STATUS_TXT:
        return "—"
    txt, cls = STATUS_TXT[status]
    return status_pill({"text": txt, "cls": cls})


def _license_table(d: Dict[str, Any]) -> str:
    on = d["licenseOn"]
    head = ["Sản phẩm", "Đơn vị", "Nhu cầu"] + (["Đang có", "Thiếu", "Trạng thái"] if on else []) + ["Độ tin cậy"]
    rows = [[esc(r["label"]), esc(r["unit"]), _vn(r["demand"])]
            + ([_vn(r["entitled"]), _vn(r["shortfall"]), _pill(r["status"])] if on else [])
            + [esc(CONF.get(r["confidence"], r["confidence"]))] for r in d["licenses"]]
    gaps = "".join(f"<li><b>{esc(r['label'])}</b>: {esc(g)}</li>" for r in d["licenses"] for g in r["gaps"])
    return _table(head, rows, num=(2, 3, 4) if on else (2,)) + (f'<ul class="small-note">{gaps}</ul>' if gaps else "")


def render_html(d: Dict[str, Any], username: str) -> str:
    generated = parse_iso_to_vn_str(d["generatedAt"])
    hw, vt, ep, sw = d["hardware"], d["virtual"], d["endpoint"], d["software"]
    phys = hw["physicalServers"]
    hosts = sum(p["count"] for p in hw["hosts"].values())
    cov = "—" if ep["coveragePct"] is None else f"{_vn(ep['coveragePct'], 1)} %"
    wait = "chưa đồng bộ" if ep.get("notSynced") else "chờ ghép agent ↔ VM"
    tiles = stat_tiles_html([
        {"label": "Máy chủ vật lý", "value": _vn(phys["total"]), "sub": f"{_vn(phys['bareMetal'])} chạy trực tiếp", "cls": "na"},
        {"label": "Host ảo hoá", "value": _vn(hosts), "sub": "ESXi · Proxmox · Nutanix", "cls": "na"},
        {"label": "VM", "value": _vn(vt["total"]), "sub": f"{_vn(vt['poweredOn'])} bật", "cls": "na"},
        {"label": "Độ phủ Sophos", "value": cov, "sub": wait if ep.get("pending") else f"{_vn(len(ep['missing']))} VM máy chủ đang bật chưa ghép agent" + (f" · {_vn(ep['pendingAgents'])} agent chờ ghép" if ep.get("pendingAgents") else ""),
         "cls": "na" if ep.get("pending") else "bad" if ep["missing"] else "ok"}])

    hw_rows = [["Máy chủ vật lý", _vn(phys["total"]), f"{_vn(phys['virtualization'])} làm host ảo hoá, {_vn(phys['bareMetal'])} chạy trực tiếp"]]
    hw_rows += [[esc(f"Host {k}"), _vn(p["count"]), f"{_vn(p['sockets'])} socket · {_vn(p['cores'])} core"] for k, p in sorted(hw["hosts"].items())]
    hw_rows += [["Mảng lưu trữ", _vn(hw["storageArrays"]), ""],
                ["Thiết bị Dell OME", _vn(hw["ome"]["devices"]), "" if hw["ome"]["configured"] else "Chưa khai nguồn"]]
    hw_rows += [[esc(f"Nhà sản xuất {v['name']}"), _vn(v["count"]), ""] for v in phys["byVendor"]]
    cat_rows = [[esc(CATEGORY_LABEL.get(c, c)), _vn(n["count"])] for c, n in sorted(vt["byCategory"].items())]
    ver_rows = [[esc(k), _vn(n)] for k, n in vt["windowsVersions"].items()] \
        + [[esc(v["name"]), _vn(v["count"])] for v in vt["linuxVersions"]]

    miss = ep["missing"][:MAX_MISSING]
    cut = len(ep["missing"]) - len(miss)
    miss_html = f'<div class="small-note">Chưa đánh giá thiếu agent: {esc(wait)}.</div>' if ep.get("pending") else _table(["VM", "vCenter", "HĐH"], [[name_ip_cell(m["vm"], m["ip"]), esc(m["vcenterKey"] or "—"), esc(CATEGORY_LABEL.get(m["category"], m["category"]))]
                                                    for m in miss]) if miss else '<div class="small-note">Mọi VM máy chủ đang chạy đều có agent.</div>'
    if cut > 0:
        miss_html += f'<div class="small-note">… còn {_vn(cut)} dòng.</div>'
    ep_html = (_table(["Loại", "Nền tảng", "Hoạt động", "Mất liên lạc"], [[esc(r["type"]), esc(r["platform"]), _vn(r["alive"]), _vn(r["stale"])]
                                                                       for r in ep["byTypePlatform"]], num=(2, 3))
               if ep["configured"] else '<div class="small-note">Chưa khai nguồn Sophos Central.</div>')
    sw_html = (f'<div>{_vn(sw["reported"])} / {_vn(ep["alive"])} máy có dữ liệu phần mềm.</div>' if sw["available"]
               else '<div class="small-note">Chưa có dữ liệu phần mềm từ Sophos XDR.</div>') + (f'<div class="small-note">{esc(sw["note"])}</div>' if sw["note"] else "")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>{base_css('Tổng hợp tài sản', generated)}{exec_visual_css()}</style></head>
<body>
  <div class="cover-header"><div>
    <div class="eyebrow">Infrastructure Capacity Ops · Tổng hợp tài sản &amp; license · {esc(generated.split(' ')[-1])}</div>
    <div class="cover-title" style="margin-bottom:6px;">Tổng hợp tài sản &amp; license</div>
    <div class="meta-row"><span>Lập bởi: <b>{esc(username)}</b></span></div>
  </div></div>
  <div class="stat-row">{tiles}</div>
  <div class="section"><div class="section-title">1. Nhu cầu license</div>{_license_table(d)}</div>
  <div class="section"><div class="section-title">2. Phần cứng</div>{_table(["Hạng mục", "Số lượng", "Ghi chú"], hw_rows, num=(1,))}</div>
  <div class="section"><div class="section-title">3. Ảo hoá &amp; HĐH</div>
    {_table(["Nhóm HĐH", "VM"], cat_rows, num=(1,))}{_table(["Phiên bản", "VM"], ver_rows, num=(1,)) if ver_rows else ""}</div>
  <div class="section"><div class="section-title">4. Endpoint — VM máy chủ thiếu agent</div>{ep_html}{miss_html}</div>
  <div class="section"><div class="section-title">5. Phần mềm</div>{sw_html}</div>
</body></html>"""


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
