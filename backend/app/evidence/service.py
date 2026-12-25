"""Gói bằng chứng ISO 27001:2022 (ICO v2 G10d) — one .zip per period (quarter / year), one folder per control.

Every file comes from an existing report builder (DR, capacity, lifecycle, baseline, backup, owner review, annual demand…) or
from the module's own data function written as a plain Excel table; nothing is recomputed here. A control with no data in
the period keeps its folder and says "Không có dữ liệu trong kỳ" in the summary PDF. manifest.json + SHA256SUMS.txt carry the
SHA-256 of every file, so the pack can be checked on a machine without ICO (`sha256sum -c SHA256SUMS.txt`).

Point-in-time controls (A.8.6 capacity, A.8.8, A.8.9, backup coverage) show the state at export time; period controls
(drills, changes, ServiceDesk requests, owner reviews) are filtered to the period."""
import datetime as dt
import hashlib
import io
import json
import logging
import re
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_PERIOD = re.compile(r"^(20\d\d)(?:-Q([1-4]))?$")
NO_DATA = "Không có dữ liệu trong kỳ"
File = Tuple[str, bytes]


def parse_period(period: str) -> Tuple[str, dt.date, dt.date]:
    """'2026' or '2026-Q3' → (label, first day, day after the last) in Vietnam dates."""
    m = _PERIOD.match((period or "").strip())
    if not m:
        raise ValueError("Kỳ theo dạng YYYY (năm) hoặc YYYY-Qn (quý), vd 2026-Q3.")
    y, q = int(m.group(1)), m.group(2)
    if not q:
        return f"Năm {y}", dt.date(y, 1, 1), dt.date(y + 1, 1, 1)
    q = int(q)
    start = dt.date(y, 3 * q - 2, 1)
    end = dt.date(y + (q == 4), (3 * q) % 12 + 1, 1)
    return f"Quý {q}/{y}", start, end


def _utc(d: dt.date) -> dt.datetime:
    return dt.datetime(d.year, d.month, d.day) - dt.timedelta(hours=7)


def _xlsx(title: str, subtitle: str, sheets: List[Tuple[str, List[str], List[List[Any]]]]) -> bytes:
    """Plain workbook (HSC style) for module data that has no Excel export of its own."""
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    from ..excel_style import _sheet_title, _widths, _write_rows, to_bytes
    from ..documents.service import frame
    wb = Workbook()
    wb.remove(wb.active)
    for name, header, rows in sheets:
        ws = wb.create_sheet(name[:31])
        r = _sheet_title(ws, f"{title} — {name}", subtitle, len(header))
        _write_rows(ws, r, header, rows or [[NO_DATA] + [None] * (len(header) - 1)])
        _widths(ws, {get_column_letter(i + 1): min(60, max(10, len(h) + 4)) for i, h in enumerate(header)})
    return to_bytes(wb, frame(None))


# ---------------------------------------------------------------- controls
class Ctx:
    def __init__(self, db: Session, period: str, user: str, today: dt.date):
        self.db, self.user, self.today = db, user, today
        self.label, self.start, self.end = parse_period(period)
        self.period = period
        self._dr = None

    def dr(self) -> Dict[str, Any]:                  # shared by A.5.30 and A.8.13: built once
        if self._dr is None:
            from ..dr import service
            self._dr = service.report(self.db, self.today)
        return self._dr

    def in_period(self, d: Optional[str]) -> bool:
        return bool(d) and self.start.isoformat() <= d[:10] < self.end.isoformat()


def a530(c: Ctx) -> Dict[str, Any]:
    from .. import excel_dr, report_dr
    d = c.dr()
    drills = [x for x in d["drills"] if c.in_period(x["on"])]
    s = d["summary"]
    return {"empty": not (d["systems"] or d["vcsa"] or drills),
            "facts": [("Hệ thống mức quan trọng 1–2", s["critical"]), ("Cần diễn tập (> 12 tháng / không đạt / chưa có)", s["drillDue"]),
                      ("Diễn tập khôi phục trong kỳ", len(drills)), ("vCenter có vấn đề backup VCSA", s["vcsaIssues"])],
            "files": [("Khoi_phuc_DR.pdf", report_dr.build_pdf(d, c.user)), ("Khoi_phuc_DR.xlsx", excel_dr.build_xlsx(d))]}


def a82(c: Ctx) -> Dict[str, Any]:
    from .. import excel_vcaccess, report_vcaccess
    from ..vcaccess import service
    from ..vcaccess.models import VcPermReview
    d = service.report(c.db)
    reviews = c.db.query(VcPermReview).filter(VcPermReview.reviewed_at >= _utc(c.start), VcPermReview.reviewed_at < _utc(c.end)).count()
    read = sum(v["read"] for v in d["vcenters"])
    return {"empty": not read,
            "facts": [("vCenter có dữ liệu quyền", read), ("Quyền cần rà soát", len(d["grants"])),
                      ("Quyền đã xác nhận còn hạn", sum(g["review"]["status"] == "confirmed" for g in d["grants"])),
                      ("Lượt xác nhận trong kỳ", reviews)],
            "files": [("Quyen_quan_tri_vCenter.pdf", report_vcaccess.build_pdf(d, c.user)), ("Quyen_quan_tri_vCenter.xlsx", excel_vcaccess.build_xlsx(d))]}


def a86(c: Ctx) -> Dict[str, Any]:
    from .. import data_access, history, report_pdf
    from ..config import get_settings
    from ..contention import service as contention
    files: List[File] = []
    hosts, vms, meta = data_access.get_latest_combined(c.db, None)
    if hosts:
        policy = data_access.get_effective_policy(c.db, get_settings())
        hist = history.get_resource_history(c.db, None, 12, "cluster", policy)
        files.append(("Capacity_Van_hanh.pdf", report_pdf.build_report_pdf("executive", hosts, vms, policy, "Toàn bộ hạ tầng", meta,
                                                                           history=hist)))
    ct = contention.report(c.db)
    if ct["vms"] or ct["hosts"]:
        lv = _level_text
        files.append(("Nghen_tai_nguyen.xlsx", _xlsx("Nghẽn tài nguyên", f"Đo lúc {ct['summary']['capturedAt'] or '—'}", [
            ("VM", ["Mức", "VM", "IP", "vCenter", "Cluster", "CPU ready (%)", "Co-stop (%)", "Balloon (MB)", "Swap (MB)", "Lý do"],
             [[lv(r["level"]), r["name"], r.get("ip"), r.get("vcenterKey"), r.get("cluster"), r.get("readyPct"), r.get("costopPct"),
               r.get("balloonMB"), r.get("swappedMB"), "; ".join(r.get("reasons") or [])] for r in ct["vms"]]),
            ("Host", ["Mức", "Host", "vCenter", "Cluster", "Độ trễ (ms)", "Lý do"],
             [[lv(r["level"]), r["name"], r.get("vcenterKey"), r.get("cluster"), r.get("latencyMs"), "; ".join(r.get("reasons") or [])]
              for r in ct["hosts"]])])))
    from .. import excel_annual
    from ..itsm import annual
    year = c.start.year
    ann = annual.build(c.db, year)
    files.append((f"Nhu_cau_{year}_ke_hoach_{year + 1}.xlsx", excel_annual.build_xlsx(ann)))
    return {"empty": not hosts and not (ct["vms"] or ct["hosts"]),
            "facts": [("Host / VM đang theo dõi", f"{len(hosts)} / {len(vms)}"), ("VM nghẽn tài nguyên", ct["summary"]["hotVms"]),
                      ("Host có độ trễ cao", ct["summary"]["hotHosts"])], "files": files}


def a88(c: Ctx) -> Dict[str, Any]:
    from .. import excel_lifecycle, report_lifecycle
    from ..lifecycle import service
    d = service.report(c.db, c.today)
    s = d["summary"]
    high = lambda k: s[k]["crit"] + s[k]["bad"]  # noqa: E731
    return {"empty": not (d["lifecycle"] or d["vmsa"] or d["certs"]),
            "facts": [("Phiên bản hết / sắp hết hỗ trợ (mức cao)", high("lifecycle")), ("Host thiếu bản vá VMSA (mức cao)", high("vmsa")),
                      ("Chứng chỉ TLS sắp / đã hết hạn (mức cao)", high("certs"))],
            "files": [("Vong_doi_bao_mat.pdf", report_lifecycle.build_pdf(d, c.user)), ("Vong_doi_bao_mat.xlsx", excel_lifecycle.build_xlsx(d))]}


def a89(c: Ctx) -> Dict[str, Any]:
    from .. import excel_baseline, report_baseline
    from ..baseline import service
    d = service.report(c.db, c.today)
    s = d["summary"]
    return {"empty": not (d.get("findings") or d.get("excepted") or s.get("hosts") or s.get("vms")),
            "facts": [("Lệch cấu hình đang mở", s["findings"]), ("Ngoại lệ đã duyệt", s["excepted"])],
            "files": [("Baseline_cau_hinh.pdf", report_baseline.build_pdf(d, c.user)), ("Baseline_cau_hinh.xlsx", excel_baseline.build_xlsx(d))]}


def a813(c: Ctx) -> Dict[str, Any]:
    from .. import report_backup
    from ..backup.service import build_summary
    files: List[File] = []
    res = build_summary(c.db, None, 30)
    has_jobs = bool(res.get("clients"))
    d = c.dr()
    s = d["summary"]
    if has_jobs:
        files.append(("Backup_30_ngay.pdf", report_backup.build_backup_pdf(res, [], "Toàn bộ · 30 ngày gần nhất", dr=d)))
    files.append(("Catalog_immutable.xlsx", _xlsx("Bản backup khôi phục được và bản immutable", "Catalog NetBackup", [
        ("VM", ["Hệ thống", "VM", "IP", "Backup gần nhất", "Số bản", "Immutable"],
         [[x["code"], v["vm"], v.get("ip"), v["lastBackupAt"], v["copies"], "Có" if v["immutable"] else ""]
          for x in d["systems"] for v in x["vmRows"]])])))
    return {"empty": not has_jobs and not s["catalogClients"],
            "facts": [("Client có backup (30 ngày)", len(res.get("clients") or [])), ("Client trong catalog", s["catalogClients"]),
                      ("Hệ thống mức 1–2 thiếu bản immutable", s["noImmutable"])], "files": files}


def a832(c: Ctx) -> Dict[str, Any]:
    from ..events import changes as change_log
    from ..itsm.link import KIND_LABELS as REQ_LABELS
    from ..itsm.models import ItsmRequest, ItsmRequestCi
    from ..cmdb.models import Ci
    lo, hi = _utc(c.start), _utc(c.end)
    changes = change_log.between(c.db, lo, hi)[::-1]
    reqs = c.db.query(ItsmRequest).filter(ItsmRequest.created_at >= lo, ItsmRequest.created_at < hi).order_by(ItsmRequest.created_at).all()
    vms: Dict[int, List[str]] = {}
    for rid, name in (c.db.query(ItsmRequestCi.request_id, Ci.name).join(Ci, Ci.id == ItsmRequestCi.ci_id)
                      .filter(ItsmRequestCi.request_id.in_([r.id for r in reqs] or [-1]))):
        vms.setdefault(rid, []).append(name)
    from ..timeutil import to_vn_str
    book = _xlsx("Quản lý thay đổi", c.label, [
        ("Thay đổi vCenter", ["Thời điểm (giờ VN)", "vCenter", "Loại", "Người thực hiện", "Đối tượng", "IP", "Nội dung"],
         [[to_vn_str(dt.datetime.fromisoformat(x["at"].rstrip("Z"))) if x["at"] else "", x["vcenterKey"], x["kindLabel"], x["user"],
           x["object"], x.get("ip"), x["message"]] for x in changes]),
        ("Yêu cầu ServiceDesk", ["Mã yêu cầu", "Ngày tạo (giờ VN)", "Loại", "Tiêu đề", "Người yêu cầu", "Trạng thái", "Ngày duyệt",
                                 "VM đã ghép"],
         [[r.req_id, to_vn_str(r.created_at), REQ_LABELS.get(r.kind, r.kind), r.subject, r.requester_name, r.status,
           to_vn_str(r.approved_at) if r.approved_at else "", ", ".join(sorted(vms.get(r.id, [])))] for r in reqs])])
    return {"empty": not changes and not reqs,
            "facts": [("Thay đổi ghi nhận trên vCenter", len(changes)), ("Yêu cầu ServiceDesk", len(reqs)),
                      ("Yêu cầu đã ghép được VM", sum(1 for r in reqs if vms.get(r.id)))],
            "files": [("Nhat_ky_thay_doi.xlsx", book)]}


def a524(c: Ctx) -> Dict[str, Any]:
    from .. import excel_incidents
    from ..events import report
    d = report.build(c.db, _utc(c.start), _utc(c.end), c.label)         # no SLA: the period is a quarter / year
    st = d["stats"]
    month = st["byMonth"][-1] if st["byMonth"] else {}
    tag = f" {month['key']}" if len(st["byMonth"]) > 1 else ""            # multi-month period: say which month the MTTA / MTTR is
    val = lambda k: "—" if month.get(k) is None else month[k]  # noqa: E731
    return {"empty": not st["total"] and not d["changes"]["total"],
            "facts": [("Sự cố mở trong kỳ", st["total"]), ("Sự cố chưa đóng (lúc xuất)", st["open"]), (f"MTTA tháng cuối kỳ{tag} (phút)", val("mttaMin")),
                      (f"MTTR tháng cuối kỳ{tag} (phút)", val("mttrMin"))],
            "files": [("Su_co_ATTT.xlsx", excel_incidents.build_xlsx(d))]}


def a59(c: Ctx) -> Dict[str, Any]:
    from .. import excel_review, report_review
    from ..owners import review
    from ..owners.models import ReviewCampaign
    camps = (c.db.query(ReviewCampaign).filter(ReviewCampaign.parent_id.is_(None),
                    ReviewCampaign.opened_at >= _utc(c.start), ReviewCampaign.opened_at < _utc(c.end))
             .order_by(ReviewCampaign.opened_at).all())
    files: List[File] = []
    for camp in camps:
        d = review.summary(c.db, camp)
        safe = re.sub(r"[^A-Za-z0-9_-]+", "_", camp.period_label)
        files += [(f"Ra_soat_owner_{safe}.pdf", report_review.build_pdf(d, c.user)), (f"Ra_soat_owner_{safe}.xlsx", excel_review.build_xlsx(d))]
    return {"empty": not camps, "facts": [("Kỳ rà soát owner mở trong kỳ", len(camps))], "files": files}


def a87(c: Ctx) -> Dict[str, Any]:
    from .. import excel_endpoint, excel_ransomware, report_endpoint
    from ..endpoint import service as endpoint
    from ..ransomware import service as ransomware
    d = endpoint.report(c.db)
    rw = ransomware.report(c.db)
    k = d["kpi"]
    return {"empty": not d["configured"],
            "facts": [("Độ phủ agent trên VM máy chủ (%)", k["coveragePct"] if k["coveragePct"] is not None else "—"),
                      ("VM máy chủ chưa có agent", k["vmsMissing"] if k["vmsMissing"] is not None else "—"), ("Agent không khoẻ / tắt tamper", k["unhealthy"] + k["tamperOff"]),
                      ("Cảnh báo mức cao 30 ngày (gồm đã chặn)", k["alertsHigh"]),
                      ("Cảnh báo chưa xử lý 30 ngày", k["alertsActive"])],
            "files": [("Bao_ve_endpoint.pdf", report_endpoint.build_pdf(d, c.user)), ("Bao_ve_endpoint.xlsx", excel_endpoint.build_xlsx(d)),
                      *([("Ransomware_san_sang.xlsx", excel_ransomware.build_xlsx(rw))] if rw["systems"] else [])]}


def _level_text(lv: str) -> str:
    from ..shared.levels import LEVEL_TEXT
    return LEVEL_TEXT.get(lv, "Không xác định")


# (folder, control, title, what it shows, builder)
CONTROLS: List[Tuple[str, str, str, str, Callable[[Ctx], Dict[str, Any]]]] = [
    ("A.5.24-A.5.27", "A.5.24 – A.5.27", "Quản lý sự cố an toàn thông tin",
     "Sự cố hạ tầng mở trong kỳ (MTTA / MTTR theo tháng, theo nguồn, đối tượng nhiều sự cố) và thay đổi vCenter; trạng thái sự cố lúc xuất.", a524),
    ("A.5.30", "A.5.30", "Sẵn sàng ICT cho liên tục kinh doanh",
     "RPO theo mức quan trọng, bản immutable, diễn tập khôi phục, backup và sức khoẻ VCSA.", a530),
    ("A.8.2", "A.8.2", "Quyền truy cập đặc quyền",
     "Ai có quyền quản trị trên từng vCenter (role, phạm vi, lan xuống), tài khoản ICO có thừa quyền không, xác nhận định kỳ (trạng thái lúc xuất; số lượt xác nhận trong kỳ).", a82),
    ("A.8.6", "A.8.6", "Quản lý năng lực (capacity)",
     "Capacity theo cluster (báo cáo Vận hành), nghẽn tài nguyên, nhu cầu năm và kế hoạch năm sau.", a86),
    ("A.8.7", "A.8.7", "Chống mã độc",
     "Độ phủ agent Sophos trên VM máy chủ, sức khoẻ agent, tamper protection, cảnh báo mã độc 30 ngày (trạng thái lúc xuất).", a87),
    ("A.8.8", "A.8.8", "Quản lý lỗ hổng kỹ thuật",
     "Phiên bản hết hỗ trợ, bản vá VMSA còn thiếu, chứng chỉ TLS sắp hết hạn.", a88),
    ("A.8.9", "A.8.9", "Quản lý cấu hình",
     "Baseline cấu hình host / VM, lệch đang mở, ngoại lệ đã duyệt.", a89),
    ("A.8.13", "A.8.13", "Sao lưu thông tin",
     "Kết quả backup 30 ngày, bản khôi phục được trong catalog, bản immutable (WORM).", a813),
    ("A.8.32", "A.8.32", "Quản lý thay đổi",
     "Nhật ký thay đổi vCenter và yêu cầu ServiceDesk Plus ghép với VM trong kỳ.", a832),
    ("A.5.9-A.5.18", "A.5.9 / A.5.18", "Kiểm kê tài sản, quyền truy cập",
     "Kết quả rà soát owner hệ thống / VM của các kỳ mở trong kỳ báo cáo.", a59),
]


def build(db: Session, period: str, user: str, today: Optional[dt.date] = None) -> Dict[str, Any]:
    """{period, label, controls: [{folder, control, title, what, empty, error, facts, files: [{path, sha256, bytes}]}], files: {path: bytes}}"""
    from ..spend.fiscal import today_vn
    c = Ctx(db, period, user, today or today_vn())
    controls, blobs = [], {}
    for folder, control, title, what, fn in CONTROLS:
        try:
            r = fn(c)
            err = None
        except Exception:  # noqa: BLE001 — one module failing keeps the control's section, marked unreadable
            logger.exception("Evidence %s failed", control)
            r, err = {"empty": True, "facts": [], "files": []}, "Không lập được phần này — xem log máy chủ."
        listed = []
        if not r["files"]:                       # the control keeps its folder even without data
            r["files"] = [("KHONG_CO_DU_LIEU.txt", f"{control} — {title}: {err or NO_DATA} ({c.label}).\n".encode())]
        for name, data in r["files"]:
            path = f"{folder}/{name}"
            blobs[path] = data
            listed.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        controls.append({"folder": folder, "control": control, "title": title, "what": what, "empty": r["empty"], "error": err,
                         "facts": [[k, v] for k, v in r["facts"]], "files": listed})
    return {"period": period, "label": c.label, "from": c.start.isoformat(), "to": (c.end - dt.timedelta(days=1)).isoformat(),
            "generatedBy": user, "generatedAt": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "controls": controls, "files": blobs}


SUMMARY = "00_Tong_hop.pdf"


def pack(d: Dict[str, Any], summary_pdf: bytes) -> bytes:
    """The .zip: summary PDF + every control file + manifest.json + SHA256SUMS.txt (hashes of every file but the two manifests)."""
    files = {SUMMARY: summary_pdf, **d["files"]}
    sums = {p: hashlib.sha256(b).hexdigest() for p, b in files.items()}
    manifest = {k: d[k] for k in ("period", "label", "from", "to", "generatedBy", "generatedAt")}
    manifest["controls"] = [{k: c[k] for k in ("control", "title", "empty", "error", "facts")} | {"files": [f["path"] for f in c["files"]]}
                            for c in d["controls"]]
    manifest["files"] = [{"path": p, "sha256": sums[p], "bytes": len(b)} for p, b in files.items()]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p, b in files.items():
            z.writestr(p, b)
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2, default=str))
        z.writestr("SHA256SUMS.txt", "".join(f"{h}  {p}\n" for p, h in sums.items()))
    return buf.getvalue()


def filename(period: str, ext: str) -> str:
    return f"ICO_Bang_chung_ISO27001_{period}.{ext}"
