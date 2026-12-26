"""Gói bằng chứng ISO 27001:2022 (ICO v2 G10d) — one .zip per period (quarter / year), one folder per control.

Every file comes from an existing report builder (DR, capacity, lifecycle, baseline, backup, owner review, annual demand…) or
from the module's own data function written as a plain Excel table; nothing is recomputed here. A control with no data in
the period keeps its folder and says "Không có dữ liệu trong kỳ" in the summary PDF. manifest.json + SHA256SUMS.txt carry the
SHA-256 of every file, so the pack can be checked on a machine without ICO (`sha256sum -c SHA256SUMS.txt`).

Each control has a basis (catalog.py): "snapshot" shows the state at export time, "period" is filtered to the period. The
overview (ISO page) and the pack run the same builders (controls.py), so their facts / state / missing always agree."""
import datetime as dt
import hashlib
import io
import json
import logging
import threading
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..shared.lru import LruCache
from ..timeutil import to_vn_date
from . import controls
from .catalog import CATALOG
from .controls import NO_DATA, Ctx, a813, parse_period

__all__ = ["Ctx", "NO_DATA", "a813", "build", "filename", "overview", "pack", "parse_period"]
logger = logging.getLogger(__name__)
ERROR = "Không lập được phần này — xem log máy chủ."

# folder → (what the pack's section shows, builder); order, control code and title come from the catalog (Annex A order)
_BUILDERS: Dict[str, Tuple[str, Callable[[Ctx], Dict[str, Any]]]] = {
    "A.5.9": ("Số host, VM, máy chủ vật lý, mảng lưu trữ và phần mềm (Tổng hợp tài sản), trạng thái lúc xuất.", controls.a59),
    "A.5.15": ("Ma trận quyền theo vai trò của ICO và danh sách tài khoản ICO, trạng thái lúc xuất.", controls.a515),
    "A.5.18": ("Kết quả rà soát owner hệ thống / VM của các kỳ rà soát trong kỳ báo cáo.", controls.a518),
    "A.5.22": ("Nhà cung cấp đang có dịch vụ còn hiệu lực, số mục và hạn gần nhất (không có giá trị, mã hợp đồng).", controls.a522),
    "A.5.24-A.5.27": ("Sự cố hạ tầng mở trong kỳ (MTTA / MTTR theo tháng, theo nguồn, đối tượng nhiều sự cố) và thay đổi vCenter; "
                      "trạng thái sự cố lúc xuất. Nguyên nhân gốc và bài học của sự cố an toàn thông tin.", controls.a524),
    "A.5.28": ("Nhật ký thao tác trong ICO: thời điểm, tài khoản, thao tác. Mã SHA-256 của mọi file trong gói nằm ở SHA256SUMS.txt.", controls.a528),
    "A.5.30": ("RPO theo mức quan trọng, bản immutable, diễn tập khôi phục, backup và sức khoẻ VCSA.", controls.a530),
    "A.5.33": ("Thời hạn lưu từng loại dữ liệu của ICO và số báo cáo trong Kho báo cáo.", controls.a533),
    "A.5.36": ("Ma trận VM × agent tiêu chuẩn, miễn trừ và VM thiếu agent, trạng thái lúc xuất.", controls.a536),
    "A.5.37": ("Danh mục tài liệu: mã, phiên bản, người duyệt, ngày rà soát lại, trạng thái lúc xuất.", controls.a537),
    "A.7.8": ("Danh mục thiết bị và tủ rack, bản vẽ mặt tủ, trạng thái lúc xuất.", controls.a78),
    "A.7.11": ("Công suất từng tủ rack, nhánh điện A / B, trạng thái lúc xuất.", controls.a711),
    "A.7.13": ("Máy chủ Dell: hạn bảo hành, firmware so với baseline, trạng thái lúc xuất.", controls.a713),
    "A.7.14": ("Thiết bị thanh lý hoặc luân chuyển khỏi Data Center trong kỳ, cách và ngày xoá dữ liệu.", controls.a714),
    "A.8.2": ("Ai có quyền quản trị trên từng vCenter (role, phạm vi, lan xuống), tài khoản ICO có thừa quyền không, xác nhận định kỳ "
              "(trạng thái lúc xuất; số lượt xác nhận trong kỳ).", controls.a82),
    "A.8.6": ("Capacity theo cluster (báo cáo Vận hành), nghẽn tài nguyên, nhu cầu năm và kế hoạch năm sau.", controls.a86),
    "A.8.7": ("Độ phủ agent Sophos trên VM máy chủ, sức khoẻ agent, tamper protection, cảnh báo mã độc 30 ngày (trạng thái lúc xuất).",
              controls.a87),
    "A.8.8": ("Phiên bản hết hỗ trợ, bản vá VMSA còn thiếu, chứng chỉ TLS sắp hết hạn.", controls.a88),
    "A.8.9": ("Baseline cấu hình host / VM, lệch đang mở, ngoại lệ đã duyệt.", controls.a89),
    "A.8.13": ("Kết quả backup 30 ngày, bản khôi phục được trong catalog, bản immutable (WORM).", controls.a813),
    "A.8.14": ("Từng cluster có chịu được mất một host không (N+1), trạng thái lúc xuất.", controls.a814),
    "A.8.15": ("Host ESXi có gửi log tới syslog tập trung không, số dòng nhật ký thao tác ICO trong kỳ.", controls.a815),
    "A.8.16": ("Ngưỡng cảnh báo, kênh báo (chỉ loại, tên, bật / tắt) và số sự cố trong kỳ.", controls.a816),
    "A.8.17": ("Host ESXi có NTP server và ntpd chạy, trạng thái lúc xuất.", controls.a817),
    "A.8.32": ("Nhật ký thay đổi vCenter và yêu cầu ServiceDesk Plus ghép với VM trong kỳ.", controls.a832),
}
_ROWS = {r["folder"]: r for r in CATALOG if r["folder"]}


def _guard(c: Ctx, control: str, fn: Callable[[], Any]) -> Tuple[Any, Optional[str]]:
    """fn inside a SAVEPOINT: on PostgreSQL a failed statement would otherwise break every later control."""
    sp = c.db.begin_nested()
    try:
        out = fn()
        if sp.is_active:                 # a builder may commit (licence rule sets are seeded on first read)
            sp.commit()
        return out, None
    except Exception:  # noqa: BLE001 — one module failing keeps the control's section, marked unreadable
        (sp if sp.is_active else c.db).rollback()
        logger.exception("Evidence %s failed", control)
        return None, ERROR


def _notes(c: Ctx, row: Dict[str, Any]) -> List[str]:
    """What no builder knows: a period older than the retention, a source that stopped syncing."""
    out = []
    if row["purged"]:
        from .. import retention_policy
        cut = retention_policy.cutoff_of(c.db, row["purged"], dt.datetime.combine(c.today, dt.time()))
        first = to_vn_date(cut)
        if c.start < first:
            out.append(f"Chỉ còn dữ liệu từ {first:%d/%m/%Y} (thời hạn lưu)")
    if row["sources"]:
        out += [f"Nguồn {s['name']} chưa đồng bộ mới" for s in c.statuses()
                if s["family"] in row["sources"] and s["state"] in ("error", "stale")]
    return out


def _run(c: Ctx, folder: str) -> Dict[str, Any]:
    """The facts and state of one control — the single path of the overview and the pack. No file is built here."""
    control, fn = _ROWS[folder]["code"], _BUILDERS[folder][1]

    def read():
        r = fn(c)
        r["missing"] = "; ".join(([r["missing"]] if r["missing"] else []) + _notes(c, _ROWS[folder])) or None
        return r
    r, err = _guard(c, control, read)
    if err:
        r = {"empty": True, "missing": None, "facts": [], "files": list}
    return {**r, "error": err, "state": "error" if err else "gap" if r["missing"] else "have",
            "facts": [[k, v] for k, v in r["facts"]]}


def build(db: Session, period: str, user: str, today: Optional[dt.date] = None) -> Dict[str, Any]:
    """{period, label, controls: [{folder, control, title, what, basis, state, missing, empty, error, facts,
    files: [{path, sha256, bytes}]}], files: {path: bytes}}"""
    from ..spend.fiscal import today_vn
    c = Ctx(db, period, user, today or today_vn())
    out, blobs = [], {}
    for folder, m in _ROWS.items():
        control, title = m["code"], m["title"]
        r = _run(c, folder)
        files, err = _guard(c, control, r.pop("files"))
        if err:
            r.update(empty=True, missing=None, facts=[], error=err, state="error")
        listed = []
        # the control keeps its folder even without data
        for name, data in files or [("KHONG_CO_DU_LIEU.txt", f"{control} — {title}: {r['error'] or NO_DATA} ({c.label}).\n".encode())]:
            path = f"{folder}/{name}"
            blobs[path] = data
            listed.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        out.append({"folder": folder, "control": control, "title": title, "what": _BUILDERS[folder][0], "basis": m["basis"],
                    **r, "files": listed})
    return {"period": period, "label": c.label, "from": c.start.isoformat(), "to": (c.end - dt.timedelta(days=1)).isoformat(),
            "generatedBy": user, "generatedAt": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "controls": out, "files": blobs}


_cache = LruCache(8, ttl=300)              # per process; the content does not depend on who reads it
_failed = LruCache(8, ttl=60)              # a control that keeps failing must not recompute everything on every visit
_cache_lock = threading.Lock()


def overview(db: Session, period: str, user: str, today: Optional[dt.date] = None) -> Dict[str, Any]:
    """Every catalog row for the period, from the same builders as the pack, without building a file."""
    from ..spend.fiscal import today_vn
    today = today or today_vn()
    period = (period or "").strip()
    key = (period, today)
    hit = _cache.get(key) or _failed.get(key)
    if hit:
        return hit
    with _cache_lock:                       # two requests at once compute once
        hit = _cache.get(key) or _failed.get(key)
        if hit is None:
            hit = compute(Ctx(db, period, user, today))
            (_failed if hit["counts"]["error"] else _cache).put(key, hit)
    return hit


def invalidate() -> None:
    """After a change on the ISO page, so its controls answer at once (other pods within the cache's 5 minutes)."""
    _cache.clear()
    _failed.clear()


def compute(c: Ctx) -> Dict[str, Any]:
    """The overview without the cache; the period report prints it next to figures read now."""
    rows = []
    for m in CATALOG:
        r = _run(c, m["folder"]) if m["folder"] else {"state": "out", "missing": None, "facts": [], "error": None}
        rows.append({k: m[k] for k in ("code", "title", "basis", "limit", "outside", "have", "pages")}
                    | {k: r[k] for k in ("state", "missing", "facts", "error")})
    return {"period": c.period, "label": c.label, "from": c.start.isoformat(), "to": (c.end - dt.timedelta(days=1)).isoformat(),
            "computedAt": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "counts": {s: sum(x["state"] == s for x in rows) for s in ("have", "gap", "error", "out")}, "rows": rows}


SUMMARY = "00_Tong_hop.pdf"


def pack(d: Dict[str, Any], summary_pdf: bytes) -> bytes:
    """The .zip: summary PDF + every control file + manifest.json + SHA256SUMS.txt (hashes of every file but the two manifests)."""
    files = {SUMMARY: summary_pdf, **d["files"]}
    sums = {SUMMARY: hashlib.sha256(summary_pdf).hexdigest(), **{f["path"]: f["sha256"] for c in d["controls"] for f in c["files"]}}
    manifest = {k: d[k] for k in ("period", "label", "from", "to", "generatedBy", "generatedAt")}
    manifest["controls"] = [{k: c[k] for k in ("control", "title", "empty", "error", "state", "missing", "basis", "facts")} | {"files": [f["path"] for f in c["files"]]}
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
