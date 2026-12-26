"""Builders of the evidence pack: one per control. Each returns {empty, missing, facts, files}; `files` is a function, so the
overview reads the facts without building any PDF / Excel. Data only the files need is read inside it."""
import datetime as dt
import math
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import and_
from sqlalchemy.orm import Session

from ..shared.text import login_name
from ..timeutil import to_vn_str, vn_to_utc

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


class Ctx:
    def __init__(self, db: Session, period: str, user: str, today: dt.date):
        self.db, self.user, self.today = db, user, today
        self.label, self.start, self.end = parse_period(period)
        if self.start > today:
            raise ValueError("Kỳ chưa bắt đầu.")
        self.period = period
        self.lo, self.hi = vn_to_utc(self.start), vn_to_utc(self.end)      # [lo, hi) in UTC
        self._memo: Dict[str, Any] = {}

    def within(self, col):
        """The rows of the period, by a UTC column."""
        return and_(col >= self.lo, col < self.hi)

    def _once(self, key: str, fn: Callable[[], Any]) -> Any:
        if key not in self._memo:
            self._memo[key] = fn()
        return self._memo[key]

    def dr(self) -> Dict[str, Any]:                  # shared by A.5.30 and A.8.13: built once
        def read():
            from ..dr import service
            return service.full_report(self.db, today=self.today)
        return self._once("dr", read)

    def inventory(self) -> Tuple[list, list, list]:  # A.8.6 and A.8.14
        from .. import data_access
        return self._once("inventory", lambda: data_access.get_latest_combined(self.db, None))

    def policy(self):
        from .. import data_access
        from ..config import get_settings
        return self._once("policy", lambda: data_access.get_effective_policy(self.db, get_settings()))

    def racks(self) -> Dict[str, Any]:               # A.7.8 and A.7.11
        from ..racks import service
        return self._once("racks", lambda: service.report(self.db, dt.datetime.utcnow()))

    def statuses(self) -> List[Dict[str, Any]]:
        from .. import source_status
        return self._once("statuses", lambda: source_status.status_all(self.db))

    def in_period(self, d: Optional[str]) -> bool:
        return bool(d) and self.start.isoformat() <= d[:10] < self.end.isoformat()


def a530(c: Ctx) -> Dict[str, Any]:
    from .. import excel_dr, report_dr
    d = c.dr()
    drills = [x for x in d["drills"] if c.in_period(x["on"])]
    s = d["summary"]
    gaps = []
    if not drills:
        gaps.append("Chưa có diễn tập khôi phục nào trong kỳ" if s["critical"] else "Chưa khai hệ thống mức quan trọng 1–2")
    if s["drillDue"]:
        gaps.append(f"{s['drillDue']} hệ thống mức 1–2 cần diễn tập")
    return {"empty": not (d["systems"] or d["vcsa"] or drills), "missing": "; ".join(gaps) or None,
            "facts": [("Hệ thống mức quan trọng 1–2", s["critical"]), ("Cần diễn tập (> 12 tháng / không đạt / chưa có)", s["drillDue"]),
                      ("Diễn tập khôi phục trong kỳ", len(drills)), ("vCenter có vấn đề backup VCSA", s["vcsaIssues"])],
            "files": lambda: [("Khoi_phuc_DR.pdf", report_dr.build_pdf(d, c.user)), ("Khoi_phuc_DR.xlsx", excel_dr.build_xlsx(d))]}


def a82(c: Ctx) -> Dict[str, Any]:
    from .. import excel_vcaccess, report_vcaccess
    from ..vcaccess import service
    from ..vcaccess.models import VcPermReview
    d = service.report(c.db)
    reviews = c.db.query(VcPermReview).filter(c.within(VcPermReview.reviewed_at)).count()
    read = sum(v["read"] for v in d["vcenters"])
    confirmed = sum(g["review"]["status"] == "confirmed" for g in d["grants"])
    gaps = []
    if not reviews:
        gaps.append("Không có lượt xác nhận quyền nào trong kỳ")
    if len(d["grants"]) > confirmed:
        gaps.append(f"{len(d['grants']) - confirmed} quyền chưa xác nhận hoặc quá hạn")
    if not read:
        gaps.append("Chưa đọc được quyền trên vCenter nào")
    elif d["summary"]["unread"]:
        gaps.append(f"{d['summary']['unread']} vCenter chưa đọc được quyền")
    return {"empty": not read, "missing": "; ".join(gaps) or None,
            "facts": [("vCenter có dữ liệu quyền", read), ("Quyền cần rà soát", len(d["grants"])),
                      ("Quyền đã xác nhận còn hạn", confirmed),
                      ("Lượt xác nhận trong kỳ", reviews)],
            "files": lambda: [("Quyen_quan_tri_vCenter.pdf", report_vcaccess.build_pdf(d, c.user)), ("Quyen_quan_tri_vCenter.xlsx", excel_vcaccess.build_xlsx(d))]}


def a86(c: Ctx) -> Dict[str, Any]:
    from ..contention import service as contention
    hosts, vms, meta = c.inventory()
    ct = contention.report(c.db)
    empty = not hosts and not (ct["vms"] or ct["hosts"])

    def files() -> List[File]:
        from .. import excel_annual, history, report_pdf
        from ..itsm import annual
        out: List[File] = []
        if hosts:
            hist = history.get_resource_history(c.db, None, 12, "cluster", c.policy())
            out.append(("Capacity_Van_hanh.pdf", report_pdf.build_report_pdf("executive", hosts, vms, c.policy(), "Toàn bộ hạ tầng", meta,
                                                                             history=hist)))
        if ct["vms"] or ct["hosts"]:
            lv = _level_text
            out.append(("Nghen_tai_nguyen.xlsx", _xlsx("Nghẽn tài nguyên", f"Đo lúc {ct['summary']['capturedAt'] or '—'}", [
                ("VM", ["Mức", "VM", "IP", "vCenter", "Cluster", "CPU ready (%)", "Co-stop (%)", "Balloon (MB)", "Swap (MB)", "Lý do"],
                 [[lv(r["level"]), r["name"], r.get("ip"), r.get("vcenterKey"), r.get("cluster"), r.get("readyPct"), r.get("costopPct"),
                   r.get("balloonMB"), r.get("swappedMB"), "; ".join(r.get("reasons") or [])] for r in ct["vms"]]),
                ("Host", ["Mức", "Host", "vCenter", "Cluster", "Độ trễ (ms)", "Lý do"],
                 [[lv(r["level"]), r["name"], r.get("vcenterKey"), r.get("cluster"), r.get("latencyMs"), "; ".join(r.get("reasons") or [])]
                  for r in ct["hosts"]])])))
        year = c.start.year
        out.append((f"Nhu_cau_{year}_ke_hoach_{year + 1}.xlsx", excel_annual.build_xlsx(annual.build(c.db, year))))
        return out
    return {"empty": empty, "missing": "Chưa có dữ liệu capacity" if empty else None,
            "facts": [("Host / VM đang theo dõi", f"{len(hosts)} / {len(vms)}"), ("VM nghẽn tài nguyên", ct["summary"]["hotVms"]),
                      ("Host có độ trễ cao", ct["summary"]["hotHosts"])], "files": files}


def a88(c: Ctx) -> Dict[str, Any]:
    from .. import excel_lifecycle, report_lifecycle
    from ..lifecycle import service
    d = service.report(c.db, c.today)
    s = d["summary"]
    high = lambda k: s[k]["crit"] + s[k]["bad"]  # noqa: E731
    empty = not (d["lifecycle"] or d["vmsa"] or d["certs"])
    return {"empty": empty, "missing": "Chưa có dữ liệu vòng đời, VMSA hay chứng chỉ" if empty else None,
            "facts": [("Phiên bản hết / sắp hết hỗ trợ (mức cao)", high("lifecycle")), ("Host thiếu bản vá VMSA (mức cao)", high("vmsa")),
                      ("Chứng chỉ TLS sắp / đã hết hạn (mức cao)", high("certs"))],
            "files": lambda: [("Vong_doi_bao_mat.pdf", report_lifecycle.build_pdf(d, c.user)), ("Vong_doi_bao_mat.xlsx", excel_lifecycle.build_xlsx(d))]}


def a89(c: Ctx) -> Dict[str, Any]:
    from .. import excel_baseline, report_baseline
    from ..baseline import service
    d = service.report(c.db, c.today)
    s = d["summary"]
    empty = not (d.get("findings") or d.get("excepted") or s.get("hosts") or s.get("vms"))
    return {"empty": empty, "missing": "Chưa có dữ liệu cấu hình host / VM" if empty else None,
            "facts": [("Lệch cấu hình đang mở", s["findings"]), ("Ngoại lệ đã duyệt", s["excepted"])],
            "files": lambda: [("Baseline_cau_hinh.pdf", report_baseline.build_pdf(d, c.user)), ("Baseline_cau_hinh.xlsx", excel_baseline.build_xlsx(d))]}


def a813(c: Ctx) -> Dict[str, Any]:
    from ..backup.service import build_summary
    res = build_summary(c.db, None, 30)
    has_jobs = bool(res.get("clients"))
    d = c.dr()
    s = d["summary"]

    def files() -> List[File]:
        from .. import report_backup
        out: List[File] = []
        if has_jobs:
            out.append(("Backup_30_ngay.pdf", report_backup.build_backup_pdf(res, [], "Toàn bộ · 30 ngày gần nhất", dr=d)))
        out.append(("Catalog_immutable.xlsx", _xlsx("Bản backup khôi phục được và bản immutable", "Catalog NetBackup", [
            ("VM", ["Hệ thống", "VM", "IP", "Backup gần nhất", "Số bản", "Immutable"],
             [[x["code"], v["vm"], v.get("ip"), v["lastBackupAt"], v["copies"], "Có" if v["immutable"] else ""]
              for x in d["systems"] for v in x["vmRows"]])])))
        return out
    return {"empty": not has_jobs and not s["catalogClients"], "missing": None if has_jobs else "Không có job backup nào trong 30 ngày",
            "facts": [("Client có backup (30 ngày)", len(res.get("clients") or [])), ("Client trong catalog", s["catalogClients"]),
                      ("Hệ thống mức 1–2 thiếu bản immutable", s["noImmutable"])], "files": files}


CHANGE_ROWS = 50_000         # newest changes written to the A.8.32 file: DRS alone can make thousands a day


def a832(c: Ctx) -> Dict[str, Any]:
    from ..events import changes as change_log
    from ..itsm.link import KIND_LABELS as REQ_LABELS
    from ..itsm.models import ItsmRequest, ItsmRequestCi
    from ..cmdb.models import Ci
    n = sum(k["count"] for k in change_log.count_by_kind(c.db, c.lo, c.hi))
    reqs = c.db.query(ItsmRequest).filter(c.within(ItsmRequest.created_at)).order_by(ItsmRequest.created_at).all()
    vms: Dict[int, List[str]] = {}
    for rid, name in (c.db.query(ItsmRequestCi.request_id, Ci.name).join(Ci, Ci.id == ItsmRequestCi.ci_id)
                      .filter(ItsmRequestCi.request_id.in_([r.id for r in reqs] or [-1]))):
        vms.setdefault(rid, []).append(name)
    from ..events.models import ChangeCursor
    from ..itsm.models import ItsmSourceState
    from ..events.report import vn_time
    never = (not n and not reqs and not c.db.query(ChangeCursor).first()
             and not c.db.query(ItsmSourceState).filter(ItsmSourceState.last_ok_at.isnot(None)).first())
    book = lambda: _xlsx("Quản lý thay đổi", c.label, [  # noqa: E731
        ("Thay đổi vCenter", ["Thời điểm (giờ VN)", "vCenter", "Loại", "Người thực hiện", "Đối tượng", "IP", "Nội dung"],
         [[vn_time(x["at"]), x["vcenterKey"], x["kindLabel"], x["user"],
           x["object"], x.get("ip"), x["message"]] for x in change_log.between(c.db, c.lo, c.hi, limit=CHANGE_ROWS)[::-1]]),
        ("Yêu cầu ServiceDesk", ["Mã yêu cầu", "Ngày tạo (giờ VN)", "Loại", "Tiêu đề", "Người yêu cầu", "Trạng thái", "Ngày duyệt",
                                 "VM đã ghép"],
         [[r.req_id, to_vn_str(r.created_at), REQ_LABELS.get(r.kind, r.kind), r.subject, r.requester_name, r.status,
           to_vn_str(r.approved_at) if r.approved_at else "", ", ".join(sorted(vms.get(r.id, [])))] for r in reqs])])
    return {"empty": not n and not reqs, "missing": "Chưa đọc được thay đổi vCenter hay yêu cầu ServiceDesk nào" if never else None,
            "facts": [("Thay đổi ghi nhận trên vCenter", n), *([("Thay đổi mới nhất có trong file", CHANGE_ROWS)] if n > CHANGE_ROWS else []),
                      ("Yêu cầu ServiceDesk", len(reqs)),
                      ("Yêu cầu đã ghép được VM", sum(1 for r in reqs if vms.get(r.id)))],
            "files": lambda: [("Nhat_ky_thay_doi.xlsx", book())]}


def lacks_review(i: Any) -> bool:
    """A closed security incident without its root cause or lessons."""
    return i.status == "resolved" and not (i.root_cause and i.lessons)


def security_incidents(c: Ctx) -> List[Any]:
    """Incidents of the period a person marked as information security ones (also for the period report)."""
    from ..events.models import OpsIncident
    return c._once("security", lambda: c.db.query(OpsIncident).filter(c.within(OpsIncident.opened_at), OpsIncident.security.is_(True)).order_by(OpsIncident.opened_at).all())


def a524(c: Ctx) -> Dict[str, Any]:
    from .. import excel_incidents
    from ..events import report
    d = report.build(c.db, c.lo, c.hi, c.label)         # no SLA: the period is a quarter / year
    st = d["stats"]
    month = st["byMonth"][-1] if st["byMonth"] else {}
    tag = f" {month['key']}" if len(st["byMonth"]) > 1 else ""            # multi-month period: say which month the MTTA / MTTR is
    val = lambda k: "—" if month.get(k) is None else month[k]  # noqa: E731
    sec = security_incidents(c)
    blank = sum(map(lacks_review, sec))
    return {"empty": not st["total"] and not d["changes"]["total"], "missing": f"{blank} sự cố an toàn thông tin đã đóng chưa ghi nguyên nhân gốc hoặc bài học" if blank else None,
            "facts": [("Sự cố an toàn thông tin trong kỳ", len(sec)), ("Sự cố mở trong kỳ", st["total"]), ("Sự cố chưa đóng (lúc xuất)", st["open"]), (f"MTTA tháng cuối kỳ{tag} (phút)", val("mttaMin")),
                      (f"MTTR tháng cuối kỳ{tag} (phút)", val("mttrMin"))],
            "files": lambda: [("Su_co_ATTT.xlsx", excel_incidents.build_xlsx(d)),
                              *([("Nguyen_nhan_bai_hoc.xlsx", _xlsx("Sự cố an toàn thông tin", c.label, [
                                  ("Sự cố", ["Số", "Sự cố", "Mở (giờ VN)", "Đóng (giờ VN)", "Người xử lý", "Phiếu ServiceDesk", "Cách xử lý", "Nguyên nhân gốc", "Bài học"],
                                   [[i.id, i.title, to_vn_str(i.opened_at), to_vn_str(i.resolved_at) if i.resolved_at else "", login_name(i.assignee), i.ticket_ref, i.note, i.root_cause, i.lessons]
                                    for i in sec])]))] if sec else [])]}


def a518(c: Ctx) -> Dict[str, Any]:
    from ..owners import review
    from ..owners.models import ReviewCampaign as R
    from sqlalchemy import or_
    camps = (c.db.query(R).filter(R.parent_id.is_(None), R.opened_at < c.hi,
                                  or_(R.closed_at.is_(None), R.closed_at >= c.lo)).order_by(R.opened_at).all())

    def files() -> List[File]:
        from .. import excel_review, report_review
        out: List[File] = []
        for camp in camps:
            d = review.summary(c.db, camp)
            safe = re.sub(r"[^A-Za-z0-9_-]+", "_", camp.period_label)
            out.extend([(f"Ra_soat_owner_{safe}.pdf", report_review.build_pdf(d, c.user)),
                        (f"Ra_soat_owner_{safe}.xlsx", excel_review.build_xlsx(d))])
        return out
    return {"empty": not camps, "missing": None if camps else "Không có kỳ rà soát owner nào trong kỳ",
            "facts": [("Kỳ rà soát owner trong kỳ", len(camps))], "files": files}


def a87(c: Ctx) -> Dict[str, Any]:
    from .. import excel_endpoint, excel_ransomware, report_endpoint
    from ..endpoint import service as endpoint
    from ..ransomware import service as ransomware
    d = endpoint.report(c.db)
    k = d["kpi"]

    def files() -> List[File]:
        rw = ransomware.report(c.db)
        return [("Bao_ve_endpoint.pdf", report_endpoint.build_pdf(d, c.user)), ("Bao_ve_endpoint.xlsx", excel_endpoint.build_xlsx(d)),
                *([("Ransomware_san_sang.xlsx", excel_ransomware.build_xlsx(rw))] if rw["systems"] else [])]
    return {"empty": not d["configured"], "missing": None if d["configured"] else "Chưa khai nguồn Sophos",
            "facts": [("Độ phủ agent trên VM máy chủ (%)", k["coveragePct"] if k["coveragePct"] is not None else "—"),
                      ("VM máy chủ chưa có agent", k["vmsMissing"] if k["vmsMissing"] is not None else "—"), ("Agent không khoẻ / tắt tamper", k["unhealthy"] + k["tamperOff"]),
                      ("Cảnh báo mức cao 30 ngày (gồm đã chặn)", k["alertsHigh"]),
                      ("Cảnh báo chưa xử lý 30 ngày", k["alertsActive"])],
            "files": files}


def _level_text(lv: str) -> str:
    from ..shared.levels import LEVEL_TEXT
    return LEVEL_TEXT.get(lv, "Không xác định")


# ---------------------------------------------------------------- ISO-1: controls ICO already had data for
def a59(c: Ctx) -> Dict[str, Any]:
    from ..features import get_features, is_on
    from ..licensing import summary
    from ..models import DcAsset
    d = summary.build(c.db, is_on(get_features(c.db), "license"))
    hw = d["hardware"]
    hosts = sum(h["count"] for h in hw["hosts"].values())
    vms = d["virtual"]["total"]
    devices = c.db.query(DcAsset.id).filter(DcAsset.removed.is_(False)).count()
    empty = not (hosts or vms or devices or hw["physicalServers"]["total"])

    def files() -> List[File]:
        from ..excel_asset_summary import build_xlsx
        return [] if empty else [("Tong_hop_tai_san.xlsx", build_xlsx(d))]
    return {"empty": empty, "missing": "Chưa có host, VM hay thiết bị nào" if empty else None,
            "facts": [("Host ảo hoá", hosts), ("VM", vms), ("Máy chủ vật lý", hw["physicalServers"]["total"]),
                      ("Thiết bị Data Center đang dùng", devices)], "files": files}


def a515(c: Ctx) -> Dict[str, Any]:
    from .. import access
    from ..models import User
    from ..security import is_admin
    users = c.db.query(User).order_by(User.username).all()
    admins = sum(is_admin(u) for u in users)

    def files() -> List[File]:
        m = access.matrix(c.db)
        roles = {**access.ROLES, "admin": "Quản trị viên"}
        return [("Phan_quyen_ICO.xlsx", _xlsx("Kiểm soát truy cập ICO", "Trạng thái lúc xuất", [
            ("Ma trận quyền", ["Nhóm chức năng", *access.ROLES.values()],
             [[label, *(access.LEVEL_LABELS[m[r][a]] for r in access.ROLES)] for a, (label, _) in access.AREAS.items()]),
            ("Tài khoản", ["Tên đăng nhập", "Vai trò", "Phạm vi", "Quản trị viên", "Đang khoá"],
             [[login_name(u.username), roles.get(access.role_of(u), ""), "Cổng Owner" if u.access_scope == "owner" else "Toàn ứng dụng",
               "Có" if is_admin(u) else "", "Có" if u.disabled_at else ""] for u in users])]))]
    return {"empty": False, "missing": None,
            "facts": [("Vai trò", len(access.ROLES)), ("Nhóm chức năng", len(access.AREAS)), ("Tài khoản ICO", len(users)),
                      ("Quản trị viên", admins), ("Tài khoản đang khoá", sum(u.disabled_at is not None for u in users))], "files": files}


def a522(c: Ctx) -> Dict[str, Any]:
    """Grouped by vendor only: an `audit` reader may have no Chi phí right, so no money and no contract code / title."""
    from ..dc_assets import LIVE_OPEX
    from ..spend.models import OpexItem, SpendVendor
    live = (c.db.query(SpendVendor.name, OpexItem.end_date).select_from(OpexItem)
            .outerjoin(SpendVendor, SpendVendor.id == OpexItem.vendor_id)
            .filter(OpexItem.status.in_(LIVE_OPEX), OpexItem.start_date <= c.today, OpexItem.end_date >= c.today).all())
    ends: Dict[str, List[dt.date]] = {}
    for name, end in live:
        ends.setdefault(name or "Chưa ghi nhà cung cấp", []).append(end)
    soon = sum(end <= c.today + dt.timedelta(days=90) for _, end in live)

    def files() -> List[File]:
        return [] if not live else [("Nha_cung_cap.xlsx", _xlsx("Theo dõi dịch vụ nhà cung cấp", "Mục còn hiệu lực lúc xuất", [
            ("Nhà cung cấp", ["Nhà cung cấp", "Số mục dịch vụ còn hiệu lực", "Hạn gần nhất"],
             [[n, len(e), min(e).strftime("%d/%m/%Y")] for n, e in sorted(ends.items())])]))]
    return {"empty": not live, "missing": None if live else "Chưa có mục dịch vụ nào còn hiệu lực",
            "facts": [("Nhà cung cấp có dịch vụ còn hiệu lực", len(ends)), ("Mục dịch vụ còn hiệu lực", len(live)),
                      ("Hết hạn trong 90 ngày", soon)], "files": files}


def a533(c: Ctx) -> Dict[str, Any]:
    from .. import retention_policy as rp
    from ..models import ReportArchive
    vals = rp.values(c.db)                                   # not report(): that one counts every table
    archived = c.db.query(ReportArchive.id).filter(c.within(ReportArchive.created_at)).count()

    def files() -> List[File]:
        return [("Thoi_han_luu.xlsx", _xlsx("Thời hạn lưu dữ liệu", "Trạng thái lúc xuất", [
            ("Thời hạn lưu", ["Loại dữ liệu", "Thời hạn", "Đơn vị", "Mặc định", "Ghi chú"],
             [[s.label, vals[s.key], s.unit, s.default(), " · ".join(x for x in (rp.ISO_NOTE if s.iso else "", s.note) if x)]
              for s in rp.SPECS])]))]
    return {"empty": False, "missing": None,
            "facts": [("Loại dữ liệu có thời hạn lưu", len(rp.SPECS)), ("Báo cáo sinh trong kỳ còn trong Kho báo cáo", archived)],
            "files": files}


def a536(c: Ctx) -> Dict[str, Any]:
    from ..std_agents import compliance
    now = dt.datetime.utcnow()
    d = compliance.build(c.db, now=now, sources=compliance.agent_sources(c.db, now, c.statuses()), reverse=True)
    t = d["total"]
    configured = sum(s["configured"] for s in d["stats"])
    empty = not configured or not d["rows"]

    def files() -> List[File]:
        if empty:
            return []
        from ..excel_agents import build_xlsx
        for r in d["rows"]:                               # no e-mail address in the pack
            if r["ownerEmail"]:
                r["ownerName"], r["ownerEmail"] = r["ownerName"] or "Đã có owner", "-"
            for cell in r["cells"].values():
                if (cell.get("detail") or {}).get("by"):
                    cell["detail"]["by"] = login_name(cell["detail"]["by"])
        return [("Tuan_thu_agent.xlsx", build_xlsx({**d, "ownerScope": ""}))]
    return {"empty": empty, "missing": ("Chưa khai nguồn agent nào" if not configured else "Chưa có VM nào") if empty else None,
            "facts": [("Nguồn agent đã khai", configured), ("VM cần agent", t["vms"]), ("VM đủ agent", t["full"]),
                      ("Tỷ lệ VM đủ agent (%)", t["pct"] if t["pct"] is not None else "—")], "files": files}


def a78(c: Ctx) -> Dict[str, Any]:
    rep = c.racks()
    racks = rep["racks"]
    placed, unplaced = sum(len(r["devices"]) for r in racks), sum((rep["unplaced"] or {}).values())

    def files() -> List[File]:
        if not (racks or unplaced):
            return []
        from .. import dc_assets, excel_dc_catalog
        from ..config import get_settings
        s = get_settings()
        d = dc_assets.catalog(c.db, dt.datetime.utcnow(), s.asset_age_limit_months, s.asset_age_warn_months)
        return [("Danh_muc_thiet_bi_va_tu.xlsx", excel_dc_catalog.build_xlsx(d))]
    return {"empty": not (racks or unplaced), "missing": None if racks else "Chưa khai tủ rack nào",
            "facts": [("Tủ rack", len(racks)), ("Thiết bị đã đặt vào tủ", placed), ("Thiết bị chưa đặt", unplaced)], "files": files}


def a711(c: Ctx) -> Dict[str, Any]:
    rep = c.racks()
    racks = rep["racks"]
    fed = sum(bool(r["feeds"]) for r in racks)

    def files() -> List[File]:
        from ..excel_racks import build_xlsx
        return [("Tu_rack_va_dien.xlsx", build_xlsx(rep))] if racks else []
    return {"empty": not racks,
            "missing": "Chưa khai tủ rack nào" if not racks else None if fed else "Chưa tủ nào khai nhánh điện",
            "facts": [("Tủ rack", len(racks)), ("Tủ đã khai nhánh điện", fed), ("Tủ cần chú ý", rep["kpis"]["high"]),
                      ("Tổng công suất (W)", rep["kpis"]["totalW"])], "files": files}


def a713(c: Ctx) -> Dict[str, Any]:
    from ..hardware import service
    d = service.listing(c.db, c.today, opex_detail=False)
    s = d["summary"]
    gap = ("Không đọc được máy chủ Dell nào" if not s["servers"]
           else f"{s['warrantyExpired']} máy hết bảo hành Dell" if s["warrantyExpired"] else None)

    def files() -> List[File]:
        if not s["servers"]:
            return []
        from ..excel_hardware import build_xlsx
        rows = service.firmware_rows(c.db, [(i["sourceKey"], i["deviceId"]) for i in d["items"]])
        return [("Bao_tri_may_chu.xlsx", build_xlsx({**d, "firmwareRows": rows}))]
    return {"empty": not s["servers"], "missing": gap,
            "facts": [("Máy chủ Dell đọc được", s["servers"]), ("Hết bảo hành Dell", s["warrantyExpired"]),
                      ("Chưa có dữ liệu bảo hành", s["noWarrantyData"]), ("Máy có firmware lệch baseline", s["firmwareBehind"])], "files": files}


def a714(c: Ctx) -> Dict[str, Any]:
    from ..dc_assets import EXIT_DONE, WIPES, row_name
    from ..models import DcAsset
    rows = (c.db.query(DcAsset).filter(DcAsset.disposed_on >= c.start, DcAsset.disposed_on < c.end)
            .order_by(DcAsset.disposed_on, DcAsset.id).all())
    gone = [a for a in rows if (a.exit_kind or "dispose") == "dispose"]
    open_ = sum(a.wipe_method is None for a in gone)

    def files() -> List[File]:
        return [] if not rows else [("Thiet_bi_roi_DC.xlsx", _xlsx("Thiết bị rời Data Center", c.label, [
            ("Thiết bị", ["Tên", "Serial", "Mã tài sản", "Hình thức", "Ngày", "Xoá dữ liệu", "Ngày xoá", "Biên bản xoá", "Người sửa gần nhất"],
             [[row_name({"deviceId": a.device_id, "assetTag": a.asset_tag, "serial": a.serial, "id": a.id}), a.serial, a.asset_tag,
               EXIT_DONE.get(a.exit_kind or "dispose"), a.disposed_on.strftime("%d/%m/%Y"),
               WIPES.get(a.wipe_method), a.wiped_on.strftime("%d/%m/%Y") if a.wiped_on else None, a.wipe_ref, login_name(a.updated_by)] for a in rows])]))]
    return {"empty": not rows, "missing": f"{open_} thiết bị thanh lý chưa ghi việc xoá dữ liệu" if open_ else None,
            "facts": [("Thiết bị rời Data Center trong kỳ", len(rows)), ("Trong đó thanh lý", len(gone)), ("Thanh lý đã ghi xoá dữ liệu", len(gone) - open_)], "files": files}


def a814(c: Ctx) -> Dict[str, Any]:
    from ..capacity import evaluate_ha_headroom
    hosts, vms, _meta = c.inventory()
    cl = evaluate_ha_headroom(hosts, vms, c.policy())
    ok = sum(bool(x.get("survives")) for x in cl)

    def files() -> List[File]:
        pct = lambda v: round(v, 1) if v is not None and math.isfinite(v) else None  # noqa: E731
        return [] if not cl else [("Du_phong_cluster.xlsx", _xlsx("Dự phòng khi mất một host", "Trạng thái lúc xuất", [
            ("Cluster", ["Cluster", "vCenter", "Số host", "Chịu mất một host", "CPU sau khi mất host (%)", "RAM sau khi mất host (%)"],
             [[x["cluster"], x["vcenterKey"], x["hosts"], "Có" if x.get("survives") else "Không" if x["eligible"] else "Không (dưới 2 host)",
               pct(x.get("cpuPctAfter")), pct(x.get("ramPctAfter"))] for x in cl])]))]
    return {"empty": not cl,
            "missing": "Chưa có cluster nào" if not cl else f"{len(cl) - ok} cluster không chịu được mất một host" if ok < len(cl) else None,
            "facts": [("Cluster", len(cl)), ("Chịu được mất một host", ok), ("Không chịu được", len(cl) - ok)], "files": files}


def _host_rule(c: Ctx, key: str) -> Dict[str, Any]:
    """One baseline rule over the ESXi hosts, read the way the Lệch cấu hình page reads it (exceptions included)."""
    from ..baseline import rules as R, service
    from ..baseline.models import CfgFactState
    facts = c._once("hostFacts", lambda: service.fact_rows(c.db.query(CfgFactState).filter(CfgFactState.scope == "host")
                                                          .order_by(CfgFactState.vcenter_key, CfgFactState.entity)))
    rule = next(r for r in c._once("cfgRules", lambda: service.rules(c.db)) if r["rule"] == key)
    res = R.evaluate(facts, [rule], c._once("cfgExceptions", lambda: service.exceptions(c.db)), c.today)
    check = R.RULES[key][5]
    waived = {(f["vcenterKey"], f["entity"]) for f in res["excepted"]}
    rows, checked = [], 0
    for f in facts:
        ok, detail = check(f["facts"], rule["param"])
        checked += ok is not None
        k = (f["vcenterKey"], f["entity"])
        text = "Không đọc được" if ok is None else "Đạt" if ok else "Ngoại lệ đã duyệt" if k in waived else "Chưa đạt"
        rows.append([f["entity"], f["vcenterKey"], f["cluster"], text, detail])
    return {"enabled": rule["enabled"], "label": rule["label"], "checked": checked,
            "bad": len(res["findings"]), "waived": len(waived), "rows": rows}


def _host_control(c: Ctx, key: str, name: str, title: str, bad_text: str, extra: List[Tuple[str, Any]]) -> Dict[str, Any]:
    h = _host_rule(c, key)
    gap = (f"Quy tắc “{h['label']}” đang tắt" if not h["enabled"] else "Chưa đo được host ESXi nào" if not h["checked"]
           else f"{h['bad']} host {bad_text}" if h["bad"] else None)

    def files() -> List[File]:
        return [] if not h["rows"] else [(name, _xlsx(title, "Trạng thái lúc xuất", [
            ("Host", ["Host", "vCenter", "Cluster", "Kết quả", "Chi tiết"], h["rows"])]))]
    passed = h["checked"] - h["bad"] - h["waived"] if h["enabled"] else 0
    return {"empty": not h["rows"], "missing": gap,
            "facts": [("Host ESXi đo được", h["checked"]), ("Đạt", passed), ("Chưa đạt", h["bad"]), *extra], "files": files}


def a815(c: Ctx) -> Dict[str, Any]:
    from ..models import AuditLog
    n = c.db.query(AuditLog.id).filter(c.within(AuditLog.at)).count()
    return _host_control(c, "syslog", "Syslog_ESXi.xlsx", "Ghi nhật ký tập trung", "chưa gửi log tới syslog tập trung",
                         [("Dòng nhật ký thao tác ICO trong kỳ", n)])


def a817(c: Ctx) -> Dict[str, Any]:
    return _host_control(c, "ntp", "NTP_ESXi.xlsx", "Đồng bộ thời gian", "chưa có NTP chạy", [])


def a816(c: Ctx) -> Dict[str, Any]:
    from .. import alert_rules
    from ..events.models import OpsIncident
    from ..spend.models import SpendNotifyChannel
    rules = alert_rules.rules(c.db)
    channels = c.db.query(SpendNotifyChannel).order_by(SpendNotifyChannel.name).all()
    active = sum(bool(x.enabled and x.ops_alerts) for x in channels)
    incidents = c.db.query(OpsIncident.id).filter(c.within(OpsIncident.opened_at)).count()
    on = sum(r.enabled for r in rules.values())

    def files() -> List[File]:
        names = {str(x.id): x.name for x in channels}        # kind, name and state only: never an address, webhook or chat id
        return [("Giam_sat_canh_bao.xlsx", _xlsx("Hoạt động giám sát", "Trạng thái lúc xuất", [
            ("Ngưỡng cảnh báo", ["Nguồn", "Bật", "Mức tối thiểu", "Kênh"],
             [[alert_rules.SOURCES[s][0], "Có" if r.enabled else "Không", alert_rules.LEVEL_LABEL[r.min_level],
               ", ".join(names[x] for x in r.channels if x in names) or "Mọi kênh"] for s, r in rules.items()]),
            ("Kênh báo", ["Loại", "Tên", "Bật", "Nhận cảnh báo vận hành"],
             [[x.kind, x.name, "Có" if x.enabled else "Không", "Có" if x.ops_alerts else "Không"] for x in channels])]))]
    return {"empty": False, "missing": None if active else "Không có kênh nào đang bật nhận cảnh báo",
            "facts": [("Nguồn cảnh báo đang bật", on), ("Kênh đang bật nhận cảnh báo", active), ("Sự cố mở trong kỳ", incidents)],
            "files": files}


def a537(c: Ctx) -> Dict[str, Any]:
    from ..iso import documents
    docs = documents.rows(c.db, c.today)
    s = documents.summary(docs)
    gap = "Chưa có tài liệu nào đang áp dụng" if not s["active"] else f"{s['overdue']} tài liệu quá hạn rà soát" if s["overdue"] else None
    people = lambda d: {**d, "owner": login_name(d["owner"]), "approver": login_name(d["approver"])}  # noqa: E731
    return {"empty": not docs, "missing": gap,
            "facts": [("Tài liệu trong danh mục", s["total"]), ("Đang áp dụng", s["active"]), ("Quá hạn rà soát", s["overdue"]), ("Bản nháp", s["draft"])],
            "files": lambda: [("Danh_muc_tai_lieu.xlsx", documents.build_xlsx([people(d) for d in docs]))] if docs else []}


AUDIT_ROWS = 50_000


def a528(c: Ctx) -> Dict[str, Any]:
    """The operation log of ICO: when, who, what. Never the detail (it holds values before / after) nor the address."""
    from sqlalchemy import func
    from ..models import AuditLog
    q = c.db.query(AuditLog).filter(c.within(AuditLog.at))
    n, people = c.db.query(func.count(AuditLog.id), func.count(func.distinct(AuditLog.username))).filter(c.within(AuditLog.at)).one()

    def files() -> List[File]:
        rows = q.with_entities(AuditLog.at, AuditLog.username, AuditLog.action).order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(AUDIT_ROWS).all()
        cut = f". Chỉ có {AUDIT_ROWS} dòng mới nhất trong {n} dòng" if n > AUDIT_ROWS else ""
        return [] if not rows else [("Nhat_ky_thao_tac.xlsx", _xlsx("Nhật ký thao tác ICO", c.label + cut, [
            ("Thao tác", ["Thời điểm (giờ VN)", "Tài khoản", "Thao tác"], [[to_vn_str(at), login_name(u), a] for at, u, a in rows])]))]
    return {"empty": not n, "missing": None if n else "Không có dòng nhật ký thao tác nào trong kỳ",
            "facts": [("Dòng nhật ký thao tác trong kỳ", n), ("Tài khoản có thao tác", people)], "files": files}
