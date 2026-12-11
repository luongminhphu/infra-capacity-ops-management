"""Maintenance notice drafts for owners (fixed template, no schema): one unsent .eml per owner e-mail, nothing is sent.
Built from the prechange report only, so the page and the drafts list the same VMs. The internal verdict never goes into the mail."""
import html
from typing import Any, Dict, List, Tuple

from ..owners import mail_drafts
from ..shared import mailer
from ..timeutil import to_vn_str

MAX_CC = 20
KIND_LABEL = {"host": "host", "cluster": "cluster", "datastore": "datastore"}
IMPACT = {"host": "VM có thể được chuyển sang host khác (vMotion) hoặc phải tắt trong lúc bảo trì.",
          "cluster": "VM có thể được chuyển sang host khác (vMotion) hoặc phải tắt trong lúc bảo trì.",
          "datastore": "VM trên datastore này có thể bị gián đoạn I/O."}


def recipients(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """[{email, name, cc, systems: [{id, code, name}], vms}] by owner e-mail; systems without an owner are skipped."""
    by_sys: Dict[Any, List[Dict[str, Any]]] = {}
    for v in report["vms"]:
        by_sys.setdefault(v["system"], []).append(v)
    groups: Dict[str, Dict[str, Any]] = {}
    for s in report["systems"]:
        email = (s.get("ownerEmail") or "").lower()
        if not email:
            continue
        g = groups.setdefault(email, {"email": email, "name": None, "cc": [], "systems": [], "vms": []})
        g["name"] = g["name"] or s.get("ownerName")
        g["systems"].append({"id": s["id"], "code": s["code"], "name": s["name"]})
        g["vms"] += by_sys.get(s["id"], [])
        for c in [s.get("deputyEmail"), *(s.get("supportEmails") or [])]:
            c = (c or "").lower()
            if c and c != email and c not in g["cc"] and len(g["cc"]) < MAX_CC:
                g["cc"].append(c)
    return sorted(groups.values(), key=lambda g: g["email"])


def render(report: Dict[str, Any], o: Dict[str, Any], sender: str) -> Tuple[str, str, str]:
    """(subject, text, html) of the notice to one owner."""
    t = report["target"]
    kind, name = KIND_LABEL[t["type"]], t["name"]
    lo, hi = (to_vn_str(report[k], "%d/%m/%Y %H:%M") for k in ("from", "to"))
    subject = mailer.header(f"[ICO] Thông báo bảo trì {kind} {name[:120]} — {lo} → {hi}", mail_drafts.MAX_SUBJECT)
    sysname = {s["id"]: f"{s['code']} — {s['name']}" for s in o["systems"]}
    rows = [(v["vm"], v.get("ip") or "—", sysname.get(v["system"], ""), "Bật" if v["powerOn"] else "Tắt") for v in o["vms"]]
    head = ("Tên VM", "IP", "Hệ thống", "Trạng thái nguồn")
    lines = [f"Kính gửi {o['name'] or o['email']},", "",
             f"Đội Hạ tầng sẽ bảo trì {kind} {name} từ {lo} đến {hi} (giờ Việt Nam).",
             f"Tác động: {IMPACT[t['type']]}", "", f"VM của hệ thống anh/chị phụ trách bị ảnh hưởng ({len(rows)}):",
             *(" | ".join(r) for r in [head, *rows]), "",
             "Đề nghị anh/chị lưu ý thời gian trên và báo lại nếu cần dời lịch.", "", "Trân trọng,", sender]
    e = html.escape
    th = "".join(f"<th style='text-align:left;padding:4px 8px;border:1px solid #ccd'>{e(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td style='padding:4px 8px;border:1px solid #ccd'>{e(c)}</td>" for c in r) + "</tr>" for r in rows)
    body = ("<div style='font-family:Arial,sans-serif;font-size:14px;color:#0B2D5C;line-height:1.5'>"
            f"<p>Kính gửi {e(o['name'] or o['email'])},</p>"
            f"<p>Đội Hạ tầng sẽ bảo trì {e(kind)} <b>{e(name)}</b> từ <b>{e(lo)}</b> đến <b>{e(hi)}</b> (giờ Việt Nam).</p>"
            f"<p>Tác động: {e(IMPACT[t['type']])}</p><p>VM của hệ thống anh/chị phụ trách bị ảnh hưởng ({len(rows)}):</p>"
            f"<table style='border-collapse:collapse;font-size:13px'><tr>{th}</tr>{tr}</table>"
            f"<p>Đề nghị anh/chị lưu ý thời gian trên và báo lại nếu cần dời lịch.</p><p>Trân trọng,<br>{e(sender)}</p></div>")
    return subject, "\n".join(lines), body


def eml(report: Dict[str, Any], o: Dict[str, Any], sender: str, smtp=None) -> Tuple[str, bytes]:
    subject, text, body = render(report, o, sender)
    name = f"bao-tri-{mail_drafts._slug(report['target']['name'])}-{mail_drafts._slug(o['email'].split('@')[0])}.eml"
    return name, mail_drafts.build_eml(o["email"], o["cc"], subject, text, body, smtp)
