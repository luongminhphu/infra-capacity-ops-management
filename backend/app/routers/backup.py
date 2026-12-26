"""Backup monitoring API (Veritas NetBackup, read-only)."""
import logging
from dataclasses import replace
import datetime as dt
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import data_access, inbox
from ..access import require_operate
from ..backup import analysis
from ..backup.client import NetBackupError
from ..backup.collector import sync_netbackup
from ..collectors.locks import SourceBusy
from ..collectors.scheduler import sync_backups
from ..config import get_settings
from ..database import get_db
from ..documents.service import frame
from ..backup import schedule as bschedule
from ..pagination import set_page_headers
from ..models import AppSetting, BackupPolicySnapshot, BackupScheduleRule, BackupScopeRule, BackupSyncRun, User
from ..scope import OwnerScope, owner_scope_query, split_csv
from ..security import get_current_user, require_admin
from ..shared import workers
from ..timeutil import iso_tree, now_vn_str, to_iso_utc, to_vn_date, vn_to_utc

from ..shared.errors import FieldError  # noqa: E402
from ..backup.service import _keys, build_summary, build_summary_inputs, client_extras, coverage_owners, schedule_rules, scope_rules, thresholds  # noqa: E402
from ..features import require_feature
logger = logging.getLogger("vco.routers.backup")
router = APIRouter(prefix="/api/backup", tags=["backup"], dependencies=[Depends(require_feature("backup"))])


def _cfg(key: str):
    cfg = next((c for c in get_settings().netbackups() if c.key == key), None)
    if not cfg:
        raise HTTPException(404, "Không tìm thấy máy chủ backup với key này")
    return cfg


def _server_public(cfg, db: Session) -> Dict[str, Any]:
    last_ok = (db.query(BackupSyncRun).filter(BackupSyncRun.nbu_key == cfg.key, BackupSyncRun.status == "ok",
                                              BackupSyncRun.jobs_fetched.isnot(None))
               .order_by(BackupSyncRun.started_at.desc()).first())
    last_err = (db.query(BackupSyncRun).filter(BackupSyncRun.nbu_key == cfg.key, BackupSyncRun.status == "error")
                .order_by(BackupSyncRun.started_at.desc()).first())
    err = last_err.error_message if last_err and (not last_ok or last_err.started_at > last_ok.started_at) else None
    return {
        "key": cfg.key, "name": cfg.name, "host": cfg.host, "port": cfg.port, "demo": cfg.demo,
        "auth": "apikey" if cfg.api_key else ("login" if cfg.username else "none"), "apiVersion": cfg.api_version,
        "lastSyncAt": to_iso_utc(last_ok.finished_at) if last_ok else None,
        "lastStatus": "error" if err else ("ok" if last_ok else None),
        "lastError": err, "warning": last_ok.error_message if last_ok else None,
    }


@router.get("/servers/{key}/jobs/{job_id}/probe", summary="Tra một job trực tiếp trên NetBackup (chỉ đọc)")
def probe_job(key: str, job_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    from ..backup.collector import probe_job as probe
    try:
        return iso_tree(probe(db, _cfg(key), job_id))
    except NetBackupError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/servers", summary="Danh sách máy chủ NetBackup và trạng thái kết nối")
def list_servers(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return [_server_public(c, db) for c in get_settings().netbackups()]


@router.post("/servers/{key}/sync", summary="Đồng bộ ngay một máy chủ NetBackup")
def sync_one(key: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    cfg = _cfg(key)
    try:
        run = sync_netbackup(db, cfg, deep=True)        # manual run re-reads a week (collector.DEEP_LOOKBACK)
    except SourceBusy as exc:            # the scheduler (or another click) is syncing it right now
        raise HTTPException(409, str(exc)) from exc
    except NetBackupError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — details go to the log, not to the client
        logger.exception("NetBackup sync failed (server=%s)", key)
        raise HTTPException(502, "Đồng bộ backup thất bại. Xem log máy chủ để biết chi tiết.") from exc
    return {"ok": True, "key": key, "jobs": run.jobs_fetched, "policies": run.policy_count, "pools": run.pool_count,
            "warning": run.error_message, "finishedAt": to_iso_utc(run.finished_at)}


@router.post("/sync-all", summary="Đồng bộ ngay mọi máy chủ NetBackup")
def sync_all(user: User = Depends(require_admin)):
    # Every backup server in parallel, each in its own DB session.
    results = sync_backups(get_settings())
    return {"results": [{**r, "finishedAt": to_iso_utc(r["finishedAt"])} if r.get("ok") else r for r in results]}


@router.get("/summary", summary="Tổng quan sao lưu: tỷ lệ thành công, RPO, dung lượng")
def summary(server: Optional[str] = Query(default="all"), days: int = Query(default=7, ge=1, le=90),
            osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    res, inp = build_summary_inputs(db, server, days, osc=osc)
    coverage_owners(db, res, inp)
    client_extras(db, res, _keys(server))
    res["failedJobs"] = res["failedJobs"][:200]
    return iso_tree(res)


def _num(raw: Optional[str], label: str, lo: float, hi: float) -> Optional[float]:
    if raw is None or raw.strip() == "":
        return None
    try:
        v = float(raw.strip().replace(",", "."))
    except ValueError:
        raise HTTPException(422, f"{label} phải là số")
    if not lo <= v <= hi:
        raise HTTPException(422, f"{label} phải từ {lo:g} đến {hi:g}")
    return v


def offload_scenario(pool: List[str] = Query(default=[], max_length=50), nasTB: Optional[str] = Query(default=None), nasRatio: Optional[str] = Query(default=None),
                     start: Optional[str] = Query(default=None), growthPct: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    """Typed inputs of the NAS what-if (disk pools, NAS size and dedup ratio, start day, growth %/year): Vietnamese 422 for a wrong value."""
    from ..timeutil import to_vn_date
    out: Dict[str, Any] = {"pools": [x.strip() for x in pool if x.strip()], "nas_capacity_tb": _num(nasTB, "Dung lượng NAS (TB)", 0.01, 100000),
                           "nas_ratio": _num(nasRatio, "Tỷ lệ dedup NAS", 1, 20) or 1.0, "growth_pct_year": _num(growthPct, "Tăng trưởng (%/năm)", -50, 200), "start": None}
    if start and start.strip():
        today = to_vn_date(dt.datetime.utcnow())
        try:
            day = dt.date.fromisoformat(start.strip())
        except ValueError:
            raise HTTPException(422, "Ngày bắt đầu phải có dạng yyyy-mm-dd")
        if not today <= day <= today + dt.timedelta(days=365):
            raise HTTPException(422, "Ngày bắt đầu phải từ hôm nay đến 365 ngày tới")
        out["start"] = dt.datetime.combine(day, dt.time.min) if day > today else None
    return out


@router.get("/offload", summary="Mô phỏng chuyển backup của các policy sang NAS riêng")
def offload(server: Optional[str] = Query(default="all"), policy: List[str] = Query(default=[], max_length=50), sc: Dict[str, Any] = Depends(offload_scenario),
            db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    """What-if: move the backups of the given policies (repeat `policy=<nbuKey>|<name>`) to a separate NAS (see `offload_scenario` for the other inputs)."""
    from ..backup.service import offload as run
    try:
        return run(db, server, policy, **sc)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/jobs", summary="Danh sách job backup trong khoảng ngày chọn")
def jobs(response: Response, server: Optional[str] = Query(default="all"), days: int = Query(default=7, ge=1, le=90),
         outcome: Optional[str] = Query(default=None, pattern="^(success|partial|failed|running)$"),
         category: Optional[str] = Query(default="backup", pattern="^(backup|copy|restore|other|all)$"),
         q: Optional[str] = Query(default=None), offset: int = Query(default=0, ge=0), limit: int = Query(default=500, ge=1, le=5000),
         policy: Optional[str] = Query(default=None, max_length=20000), night: Optional[dt.date] = Query(default=None),
         db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    """Newest first (start time, then id). `total` (body) and X-Total-Count count every matching job;
    offset / limit select the page (audit API-05). `night` = one backup day (from the cut-off hour, VN time), instead of `days`;
    `policy` = exact names, comma separated."""
    since, until = dt.datetime.utcnow() - dt.timedelta(days=days), None
    if night:
        since = vn_to_utc(night, thresholds(db).backup_day_cutoff_hour)
        until = since + dt.timedelta(days=1)
    needle = (q or "").strip().lower()
    rows, total = analysis.query_jobs(db, _keys(server), since, category, outcome, needle, offset, limit, until, split_csv(policy) or ())
    set_page_headers(response, total, offset, len(rows))
    from .. import vm_ip                                   # IP of the VM behind each client (by client name / FQDN)
    vm_ip.attach(db, rows, vm_key="clientName", vc_key=None)
    return iso_tree({"total": total, "rows": rows})


# ---------------------------------------------------------------------------
# Backup scope: which vCenter / cluster / host must be backed up (e.g. production only)
# ---------------------------------------------------------------------------
class ScopeRuleIn(BaseModel):
    vcenterKey: str
    cluster: Optional[str] = None
    host: Optional[str] = None


class ScopeIn(BaseModel):
    rules: List[ScopeRuleIn] = []


def _scope_tree(db: Session) -> List[Dict[str, Any]]:
    """vCenter → cluster → host from the latest inventory, with powered-on VM counts."""
    hosts, vms, _ = data_access.get_latest_combined(db, include_import=True)
    excluded = analysis.coverage_excluder(thresholds(db))           # vmsCounted = the VMs coverage counts (the save preview)
    names = {c.key: c.name for c in get_settings().vcenters()}
    tree: Dict[str, Dict[str, Any]] = {}

    def node(vc, cl, h):
        v = tree.setdefault(vc, {"vcenterKey": vc, "name": names.get(vc, "Dữ liệu import" if vc == "import" else vc), "clusters": {}})
        c = v["clusters"].setdefault(cl, {"name": cl, "hosts": {}})
        return c["hosts"].setdefault(h, {"name": h, "vms": 0, "vmsOn": 0, "vmsCounted": 0}) if h else None

    for h in hosts:
        node(h.get("vcenterKey") or "import", h.get("cluster") or "UNKNOWN", h.get("host"))
    for v in vms:
        hn = node(v.get("vcenterKey") or "import", v.get("cluster") or "UNKNOWN", v.get("host") or "(không rõ host)")
        hn["vms"] += 1
        hn["vmsOn"] += 1 if v.get("isPoweredOn") else 0
        hn["vmsCounted"] += 1 if v.get("isPoweredOn") and not excluded(v.get("vm")) else 0
    out = []
    for v in sorted(tree.values(), key=lambda x: x["vcenterKey"]):
        clusters = []
        for c in sorted(v["clusters"].values(), key=lambda x: x["name"]):
            hs = sorted(c["hosts"].values(), key=lambda x: x["name"])
            clusters.append({"name": c["name"], "hosts": hs, "vms": sum(x["vms"] for x in hs), "vmsOn": sum(x["vmsOn"] for x in hs)})
        out.append({"vcenterKey": v["vcenterKey"], "name": v["name"], "clusters": clusters,
                    "vms": sum(c["vms"] for c in clusters), "vmsOn": sum(c["vmsOn"] for c in clusters)})
    return out


@router.get("/scope", summary="Đọc phạm vi hệ thống / policy được giám sát backup")
def get_scope(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    rules = scope_rules(db)
    return {"rules": rules, "label": analysis.scope_label(rules), "tree": _scope_tree(db)}


@router.put("/scope", summary="Lưu phạm vi hệ thống / policy được giám sát backup")
def put_scope(payload: ScopeIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    clean, seen = [], set()
    for r in payload.rules:
        vc = (r.vcenterKey or "").strip()
        if not vc:
            raise HTTPException(400, "Thiếu vCenter trong phạm vi backup")
        cl = (r.cluster or "").strip() or None
        h = (r.host or "").strip() or None
        if h and not cl:
            raise HTTPException(400, "Chọn host phải kèm cluster")
        key = (vc, cl, h)
        if key not in seen:
            seen.add(key)
            clean.append(key)
    db.query(BackupScopeRule).delete()
    for vc, cl, h in clean:
        db.add(BackupScopeRule(vcenter_key=vc[:64], cluster=cl, host=h, updated_by=getattr(user, "username", None)))
    db.commit()
    rules = scope_rules(db)
    return {"rules": rules, "label": analysis.scope_label(rules), "tree": _scope_tree(db)}


# ---------------------------------------------------------------------------
# Backup schedule per system (SLA) — drives the nightly compliance check
# ---------------------------------------------------------------------------
class ScheduleRuleIn(BaseModel):
    system: str
    policyPatterns: Optional[str] = ""
    fullDays: Any = []
    incrDays: Any = []
    startTime: str
    endTime: str
    retentionDays: Optional[Any] = None
    enabled: bool = True
    note: Optional[str] = None


class SchedulesIn(BaseModel):
    rules: List[ScheduleRuleIn] = []


def _known_policies(db: Session) -> List[str]:
    """Policy names from the latest snapshot of every NetBackup server, plus names seen in jobs."""
    from ..models import BackupJob
    names = set()
    for (k,) in db.query(BackupSyncRun.nbu_key).distinct().all():
        run = (db.query(BackupSyncRun).filter(BackupSyncRun.nbu_key == k, BackupSyncRun.status == "ok", BackupSyncRun.policy_count > 0)
               .order_by(BackupSyncRun.started_at.desc()).first())
        if run:
            names |= {p.name for p in db.query(BackupPolicySnapshot.name).filter(BackupPolicySnapshot.run_id == run.id).all()}
    since = dt.datetime.utcnow() - dt.timedelta(days=35)
    names |= {r[0] for r in db.query(BackupJob.policy_name).filter(BackupJob.start_time >= since, BackupJob.category == "backup")
              .distinct().all() if r[0]}
    return sorted(n for n in names if not n.startswith("SLP_"))


def _schedules_out(db: Session) -> Dict[str, Any]:
    rules = schedule_rules(db)
    policies = _known_policies(db)
    for r in rules:
        r["policies"] = [p for p in policies if bschedule.policy_matches(r, p)]
        r["rpoHours"] = bschedule.rule_rpo_hours(r, thresholds(db).schedule_grace_minutes)
    mapped = {p for r in rules for p in r["policies"]}
    return {"rules": rules, "policies": policies, "unmappedPolicies": [p for p in policies if p not in mapped],
            "dayNames": bschedule.DAY_NAMES}


def _save_rules(db: Session, rules: List[Dict[str, Any]], user: User) -> None:
    seen = set()
    for r in rules:
        key = r["system"].lower()
        if key in seen:
            raise HTTPException(400, f"Trùng tên hệ thống: {r['system']}")
        seen.add(key)
    db.query(BackupScheduleRule).delete()
    for r in rules:
        db.add(BackupScheduleRule(system=r["system"], policy_patterns=r["policyPatterns"], full_days=",".join(map(str, r["fullDays"])),
                                  incr_days=",".join(map(str, r["incrDays"])), start_time=r["startTime"], end_time=r["endTime"],
                                  retention_days=r["retentionDays"], enabled=r["enabled"], note=r["note"],
                                  updated_by=getattr(user, "username", None)))
    db.commit()


@router.get("/schedules", summary="Danh sách lịch backup theo hệ thống và policy khớp")
def get_schedules(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return _schedules_out(db)


@router.put("/schedules", summary="Lưu lịch backup theo hệ thống")
def put_schedules(payload: SchedulesIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    try:
        rules = [bschedule.validate_rule(r.model_dump()) for r in payload.rules]
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    _save_rules(db, rules, user)
    return _schedules_out(db)


@router.post("/schedules/import", summary="Nhập lịch backup từ file Excel mẫu")
def import_schedules(file: UploadFile = File(...), db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    """Load the schedule workbook (HSC-Backup-Management template). Systems already defined keep
    their policy mapping; systems not in the file are kept unchanged.

    A plain `def` (FastAPI runs it in the threadpool): openpyxl parsing and the DB writes are
    synchronous and used to block the event loop, /api/health included."""
    data = file.file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "File quá lớn (tối đa 5 MB)")
    try:
        parsed = bschedule.parse_schedule_xlsx(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — not an xlsx / corrupt workbook (no internal detail in the answer)
        raise HTTPException(400, f"Không đọc được file Excel ({type(exc).__name__}).") from exc
    current = {r["system"].lower(): r for r in schedule_rules(db)}
    for r in parsed:
        old = current.pop(r["system"].lower(), None)
        if old:
            r["policyPatterns"] = old["policyPatterns"]
            r["enabled"] = old["enabled"]
            r["note"] = old["note"]
    merged = parsed + [bschedule.validate_rule(r) for r in current.values()]
    _save_rules(db, merged, user)
    out = _schedules_out(db)
    out["imported"] = [r["system"] for r in parsed]
    return out


class ThresholdsIn(BaseModel):
    success_target_pct: Optional[float] = None
    success_crit_pct: Optional[float] = None
    rpo_hours: Optional[float] = None
    rpo_crit_hours: Optional[float] = None
    consecutive_fail: Optional[int] = None
    long_running_hours: Optional[float] = None
    queued_hours: Optional[float] = None
    storage_warn_pct: Optional[float] = None
    storage_crit_pct: Optional[float] = None
    storage_days_warn: Optional[int] = None
    window_end_hour: Optional[int] = None
    coverage_days: Optional[int] = None
    coverage_exclude: Optional[str] = None
    schedule_grace_minutes: Optional[int] = None
    backup_day_cutoff_hour: Optional[int] = None
    schedule_mode: Optional[str] = None
    fixed_window_start: Optional[str] = None
    fixed_window_end: Optional[str] = None
    rpo_by_criticality: Optional[str] = None


def _thresholds_out(th: analysis.BackupThresholds) -> Dict[str, Any]:
    vals = vars(th)
    return {"values": vals, "defaults": vars(analysis.BackupThresholds()),
            "meta": [{"key": k, "label": lbl, "unit": u, "hint": h,
                      **dict(zip(("min", "max"), analysis.THRESHOLD_LIMITS.get(k, ())))} for k, lbl, u, h in analysis.THRESHOLD_META]}


@router.get("/thresholds", summary="Đọc ngưỡng cảnh báo backup")
def get_thresholds(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return _thresholds_out(thresholds(db))


@router.put("/thresholds", summary="Lưu ngưỡng cảnh báo backup")
def put_thresholds(payload: ThresholdsIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    data = payload.model_dump(exclude_none=True)
    for k, v in data.items():
        if k == "schedule_mode":
            data[k] = v = v.strip().lower()
            if v not in ("netbackup", "fixed"):
                raise FieldError("Nguồn lịch kiểm tra chỉ nhận 'netbackup' hoặc 'fixed'.", k)
        if k in ("fixed_window_start", "fixed_window_end"):
            data[k] = bschedule.parse_hhmm(v)
            if not data[k]:
                raise FieldError("Giờ phải có dạng HH:MM.", k)
    bad = analysis.check_thresholds(replace(thresholds(db), **data), data)      # the stored values plus what is sent
    if bad:
        raise FieldError(bad[1], bad[0])
    if "rpo_by_criticality" in data:       # reports print it: "1e2" is stored as 100
        data["rpo_by_criticality"] = ",".join(f"{float(p):g}" for p in data["rpo_by_criticality"].split(","))
    was = vars(thresholds(db))
    changed = {k: [was.get(k), v] for k, v in data.items() if was.get(k) != v}
    for k, v in data.items():
        key = "backup_" + k
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row:
            row.value = str(v)[:255]
        else:
            db.add(AppSetting(key=key, value=str(v)[:255]))
    return inbox.changed(db, user, "backup.thresholds", changed, lambda s: _thresholds_out(thresholds(s)))


def _scope_label(server: Optional[str]) -> str:
    if not server or server == "all":
        return "Toàn bộ máy chủ backup"
    cfg = next((c for c in get_settings().netbackups() if c.key == server), None)
    return cfg.name if cfg else server


def _fname(prefix: str, days: int, ext: str) -> str:
    return f"{prefix}_{days}ngay_{now_vn_str('%Y%m%d_%H%M')}.{ext}"


def _offload_for_report(db: Session, server: Optional[str], policy: List[str], th: Dict[str, Any], sc: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """NAS what-if of the report, read once for the PDF / Excel (None = unreadable: the report just leaves the section out)."""
    from ..backup.service import offload
    try:
        return offload(db, server, policy, th=analysis.BackupThresholds(**th), **sc)      # the thresholds the report already read
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:  # noqa: BLE001 — a failed what-if must not break the whole report
        logger.exception("NAS offload what-if unavailable for the backup report")
        return None


@router.get("/report/pdf", summary="Tải PDF báo cáo backup")
def report_pdf(server: Optional[str] = Query(default="all"), days: int = Query(default=7, ge=1, le=90),
               appendix: bool = Query(default=True), ai: bool = Query(default=False),
               view: str = Query(default="executive", pattern="^(executive|technical)$"), policy: List[str] = Query(default=[], max_length=50),
               sc: Dict[str, Any] = Depends(offload_scenario), osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from .. import report_backup
    from ..backup.service import executive_brief
    note = ""
    if view == "executive" and _keys(server):       # the brief reads the whole backup estate (B-C5)
        server, note = "all", "Bản Điều hành luôn tính toàn bộ máy chủ backup"
    elif _keys(server):
        note = "Độ phủ VM chỉ tính job của máy chủ backup đã chọn"
    res, dr, brief = executive_brief(db, server, days, osc)
    if ai:
        from .ai_admin import pdf_ai_box
        if view == "executive":
            pdf_ai_box(db, user, "executive", lambda: report_backup.backup_exec_facts(brief))
        else:
            from ..ai_tasks import backup_facts
            pdf_ai_box(db, user, "backup", lambda: backup_facts(res))
    servers = [_server_public(c, db) for c in get_settings().netbackups() if not _keys(server) or c.key in _keys(server)]
    label = " · ".join(x for x in (_scope_label(server), res.get("ownerScope"), note) if x)
    nas = _offload_for_report(db, server, policy, res["thresholds"], sc) if view == "technical" or policy else None      # the Executive report only adds a card for a chosen scenario
    pdf = report_backup.build_backup_pdf(res, servers, label, logo_data_url=data_access.logo_data_url(db), appendix=appendix, view=view, dr=dr, brief=brief, offload=nas)
    suffix = ("_dieu_hanh" if view == "executive" else "_ky_thuat") + ("_gia_dinh" if policy else "")
    return StreamingResponse(iter([pdf]), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{_fname("ICO_Bao_cao_backup" + suffix, days, "pdf")}"'})


@router.get("/report/xlsx", summary="Tải Excel báo cáo backup")
def report_xlsx(server: Optional[str] = Query(default="all"), days: int = Query(default=7, ge=1, le=90), policy: List[str] = Query(default=[], max_length=50),
                sc: Dict[str, Any] = Depends(offload_scenario), osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from .. import excel_backup
    res = build_summary(db, server, days, osc=osc)
    since = dt.datetime.utcnow() - dt.timedelta(days=days)
    jobs_rows = list(analysis.iter_jobs(db, _keys(server), since))
    servers = [_server_public(c, db) for c in get_settings().netbackups() if not _keys(server) or c.key in _keys(server)]
    data = workers.run(excel_backup.build_backup_xlsx, res, jobs_rows, servers, " · ".join(x for x in (_scope_label(server), res.get("ownerScope")) if x),
                       offload=_offload_for_report(db, server, policy, res["thresholds"], sc), doc=frame("backup"))
    return StreamingResponse(iter([data]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{_fname("ICO_Thong_ke_backup" + ("_gia_dinh" if policy else ""), days, "xlsx")}"'})



# ---------------------------------------------------------------- N0 chẩn đoán lỗi backup
DIAGNOSE_MAX_DAYS = 30


def _diagnose(db: Session, server: Optional[str], day: Optional[dt.date], osc: OwnerScope) -> Dict[str, Any]:
    from ..backup.service import diagnose_report
    today = to_vn_date(dt.datetime.utcnow())
    if day is not None and not today - dt.timedelta(days=DIAGNOSE_MAX_DAYS) <= day <= today:
        raise HTTPException(422, f"Ngày chẩn đoán phải trong {DIAGNOSE_MAX_DAYS} ngày gần đây và không ở tương lai.")
    return diagnose_report(db, _keys(server), day or today, osc=osc)


@router.get("/diagnose", summary="Chẩn đoán vì sao job backup lỗi trong một ngày")
def diagnose(server: Optional[str] = Query(default="all"), day: Optional[dt.date] = Query(default=None),
             osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return iso_tree(_diagnose(db, server, day, osc))


@router.get("/diagnose/report.pdf", summary="Tải PDF chẩn đoán lỗi backup")
def diagnose_pdf(server: Optional[str] = Query(default="all"), day: Optional[dt.date] = Query(default=None),
                 osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from ..downloads import attachment
    from ..report_backup_diagnose import build_pdf
    d = _diagnose(db, server, day, osc)
    label = " · ".join(x for x in (_scope_label(server), d.get("ownerScope")) if x)
    return attachment(build_pdf(d, user.display_name or user.username, label), f"ICO_Chan_doan_backup_{d['day']}.pdf")


@router.get("/diagnose/report.xlsx", summary="Tải Excel chẩn đoán lỗi backup")
def diagnose_xlsx(server: Optional[str] = Query(default="all"), day: Optional[dt.date] = Query(default=None),
                  osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from ..downloads import attachment
    from ..excel_backup_diagnose import build_xlsx
    d = _diagnose(db, server, day, osc)
    return attachment(build_xlsx(d), f"ICO_Chan_doan_backup_{d['day']}.xlsx")


@router.post("/diagnose/{diag_id}/ai", summary="AI phân tích sâu một chẩn đoán lỗi backup")
def diagnose_ai(diag_id: str, server: Optional[str] = Query(default="all"), day: Optional[dt.date] = Query(default=None),
                osc: OwnerScope = Depends(owner_scope_query), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from .. import ai_data, ai_platform
    from ..shared import ai_transport
    try:
        ai_platform.check(db, "backup_diagnose", user)           # before the (heavy) report: a disabled task costs nothing
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    d = _diagnose(db, server, day, osc)
    one = next((x for x in d["diagnoses"] if x["id"] == diag_id), None)
    if one is None:
        raise HTTPException(404, "Không có chẩn đoán này trong ngày đã chọn.")
    try:
        return ai_data.analyze_diagnosis(db, user, one, d["generatedAt"])
    except ai_platform.AiBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
    except ai_transport.AiError as exc:
        raise HTTPException(422, str(exc)) from exc
