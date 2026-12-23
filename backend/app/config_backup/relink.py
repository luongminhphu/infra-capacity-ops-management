"""B4 "Gán lại VM": write the rows that point at a CI (relink tables of the configuration file) against the CIs of this
install. The CI ids differ between installs, so rows are matched by the CI's stable key (type, source_kind, source_key)."""
import datetime as dt
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..cmdb.models import Ci
from ..events.models import MaintWindow
from ..owners.models import System, SystemMember
from ..std_agents.models import StdAgentExemption
from . import registry, restore as R

MAX_SAMPLES = 50


def _ci_ids(db: Session, refs: List[Dict[str, Any]]) -> Dict[tuple, int]:
    """{(type, sourceKind, sourceKey): ci id} of the ACTIVE CIs for the refs, in chunked IN queries (no per-row lookup)."""
    keys = sorted({r["sourceKey"] for r in refs if isinstance(r, dict) and isinstance(r.get("sourceKey"), str)})
    out: Dict[tuple, int] = {}
    for i in range(0, len(keys), registry.CHUNK):
        for cid, t, kind, key in db.execute(select(Ci.id, Ci.type, Ci.source_kind, Ci.source_key)
                                            .where(Ci.status == "active", Ci.source_key.in_(keys[i:i + registry.CHUNK]))):
            out[(t, kind, key)] = cid
    return out


def _check_systems(db: Session, parsed: R.Parsed, wanted: set) -> set:
    """System ids are only meaningful against the same systems: a code that differs from the file's means the target was
    not restored from this file (409). Returns the ids that exist here."""
    mine = dict(db.execute(select(System.id, System.code)).all())
    theirs = {r.get("id"): r.get("code") for r in parsed.rows.get("systems", [])}
    if any(sid in mine and theirs.get(sid) != mine[sid] for sid in wanted):
        raise R.RestoreError("File không khớp cấu hình đang dùng — chỉ dùng đúng file vừa khôi phục.", 409)
    return set(mine)


def apply(db: Session, data: bytes, passphrase: str) -> Dict[str, Any]:
    """Idempotent; one transaction under the maintenance lock. RestoreError 409 = no CI yet / lock busy / wrong file.
    Maintenance windows of scope all / system are written by the restore itself; only scope ci is relinked here."""
    matched = {"system_members": 0, "std_agent_exemption": 0, "maint_window": 0}
    unmatched: List[Dict[str, Any]] = []
    n_un = kept = 0
    with R.exclusive_write(db, "Relink", "Gán lại VM lỗi, đã hoàn tác toàn bộ. Xem log máy chủ."):
        parsed = R.parse(data, passphrase)
        members = [r for r in parsed.rows.get("system_members", []) if r.get("source") == "manual"]
        exempt = parsed.rows.get("std_agent_exemption", [])
        ci_windows = [r for r in parsed.rows.get("maint_window", []) if registry.ci_window(r)]
        ci_count = db.query(Ci).filter(Ci.status == "active").count()
        if ci_count == 0:
            raise R.RestoreError("Chưa có dữ liệu kiểm kê — chờ vòng đồng bộ đầu tiên rồi chạy lại.", 409)
        ids = _ci_ids(db, [r.get("ciRef") for r in members + exempt + ci_windows])

        def miss(table: str, ref: Optional[Dict[str, Any]], reason: Optional[str] = None) -> None:
            nonlocal n_un
            n_un += 1
            if len(unmatched) < MAX_SAMPLES:
                unmatched.append({"table": table, "name": (ref or {}).get("name"), "type": (ref or {}).get("type"),
                                  **({"reason": reason} if reason else {})})

        def resolve(table: str, r: Dict[str, Any]):
            ref = r.get("ciRef") if isinstance(r.get("ciRef"), dict) else None
            cid = ids.get((ref["type"], ref["sourceKind"], ref["sourceKey"])) if ref and all(k in ref for k in ("type", "sourceKind", "sourceKey")) else None
            if cid is None:
                miss(table, ref)
            return cid

        systems = _check_systems(db, parsed, {r.get("system_id") for r in members})
        cur: Dict[int, SystemMember] = {}
        found = list(ids.values())
        for i in range(0, len(found), registry.CHUNK):
            cur.update({m.ci_id: m for m in db.query(SystemMember).filter(SystemMember.ci_id.in_(found[i:i + registry.CHUNK]))})
        for r in members:
            cid = resolve("system_members", r)
            if cid is None:
                continue
            if r.get("system_id") not in systems:
                miss("system_members", r.get("ciRef"), "Hệ thống không còn ở bản cài này")
                continue
            m = cur.get(cid)
            if m is None:           # manual wins: an automatic row of the same VM is replaced, a manual one is kept
                m = SystemMember(ci_id=cid)
                db.add(m)
                cur[cid] = m
            elif m.source == "manual":
                if m.system_id == r["system_id"]:
                    matched["system_members"] += 1
                else:
                    kept += 1
                continue
            m.system_id, m.source, m.confidence = r["system_id"], "manual", "strong"
            m.assigned_by, m.assigned_at = r.get("assigned_by"), r.get("assigned_at") or m.assigned_at
            matched["system_members"] += 1
        have = {(e.ci_id, e.agent) for e in db.query(StdAgentExemption.ci_id, StdAgentExemption.agent)}
        for r in exempt:
            cid = resolve("std_agent_exemption", r)
            if cid is None:
                continue
            matched["std_agent_exemption"] += 1
            if (cid, r["agent"]) not in have:
                have.add((cid, r["agent"]))
                db.add(StdAgentExemption(ci_id=cid, agent=r["agent"], reason=r["reason"], created_by=r.get("created_by"),
                                         created_at=r.get("created_at") or dt.datetime.utcnow(), expires_on=r.get("expires_on")))
        seen = {tuple(w) for w in db.query(MaintWindow.title, MaintWindow.scope_id, MaintWindow.starts_at, MaintWindow.ends_at)
                .filter(MaintWindow.scope == "ci")}
        for r in ci_windows:
            cid = resolve("maint_window", r)
            if cid is None:
                continue
            matched["maint_window"] += 1
            key = (r["title"], cid, r["starts_at"], r["ends_at"])
            if key not in seen:
                seen.add(key)
                db.add(MaintWindow(title=r["title"], scope="ci", scope_id=cid, series_id=r.get("series_id"), starts_at=r["starts_at"],
                                   ends_at=r["ends_at"], note=r.get("note"), created_by=r.get("created_by"),
                                   created_at=r.get("created_at") or dt.datetime.utcnow()))
    return {"matched": matched, "kept": kept, "unmatched": n_un, "samples": unmatched, "ciCount": ci_count}
