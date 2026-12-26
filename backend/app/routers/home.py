"""Trang chủ (Inbox), Lịch việc & nhắc hạn, tuỳ chọn người dùng — super app SA2."""
import datetime as dt
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import access, inbox, ops_alerts, vm_ip
from ..access import require_operate
from ..access.routes import FEATURE_AREA, SOURCE_AREA
from ..database import get_db
from ..dc_assets import ALIASES as DC_COLUMNS
from ..features import get_features, is_on
from ..models import AuditLog, InboxAck, InboxAssignment, User, UserPref
from ..security import can_use_app, get_current_user, is_admin, require_admin, client_ip
from ..spend import renewals, service as spend_service
from ..spend.fiscal import today_vn
from ..spend.models import RENEWAL_SOURCES, RenewalMute
from ..spend.roles import has_role

router = APIRouter(prefix="/api", tags=["home"])
# docs/huong-dan-su-dung.md (the user guide, not the technical one): repo root locally, /docs in the image (Dockerfile copies it next to /frontend)
_GUIDE = Path(__file__).resolve().parents[3] / "docs" / "huong-dan-su-dung.md"
MAX_PREFS_BYTES = 4096
MAX_ACKS = 500


def _clean_prefs(data: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if data.get("theme") in ("dark", "light", "system"):
        out["theme"] = data["theme"]
    if data.get("agendaDays") in (30, 60, 120, 180, 365):
        out["agendaDays"] = data["agendaDays"]
    # Per-user view options that used to live in one browser's localStorage (ui.js uiPref).
    if data.get("historyMonths") in (3, 6, 12):
        out["historyMonths"] = data["historyMonths"]
    if data.get("historyGroup") in ("cluster", "vcenter"):
        out["historyGroup"] = data["historyGroup"]
    if isinstance(data.get("rackSite"), str) and re.fullmatch(r"|none|\d{1,9}", data["rackSite"]):   # Rack & điện site filter
        out["rackSite"] = data["rackSite"]
    if isinstance(data.get("vcenterScope"), str) and re.fullmatch(r"[^\x00-\x1f<>\"]{1,64}", data["vcenterScope"]):   # top-bar vCenter scope
        out["vcenterScope"] = data["vcenterScope"]
    for key in ("reportAi", "reportArchive"):
        if isinstance(data.get(key), bool):
            out[key] = data[key]
    if isinstance(data.get("ownerScope"), str):                 # owner filter of the pages (G2c): JSON text, checked shape
        out["ownerScope"] = _clean_owner_scope(data["ownerScope"])
    if isinstance(data.get("listFilter"), str):                 # last filter per spend list page (G-5): JSON text {page: query}
        out["listFilter"] = _clean_list_filter(data["listFilter"])
    if isinstance(data.get("recentSpend"), str):                # recently opened spend records (palette "Gần đây"): JSON list
        out["recentSpend"] = _clean_recent_spend(data["recentSpend"])
    if isinstance(data.get("recentEntity"), str):               # recently opened object cards (Ctrl K "Vừa mở"): JSON list
        out["recentEntity"] = _clean_recent_entity(data["recentEntity"])
    if isinstance(data.get("pinnedPages"), str):                # pages pinned to the top of the menu: JSON list of page ids
        out["pinnedPages"] = _clean_pinned_pages(data["pinnedPages"])
    if isinstance(data.get("savedViews"), str):                 # pages kept with their filters: JSON list of {name, hash}
        out["savedViews"] = _clean_saved_views(data["savedViews"])
    if isinstance(data.get("dcPasteCols"), str):                # column order of the last pasted device row (DD): JSON list of field names
        cols = _json_list(data["dcPasteCols"], 1500)[:60]
        out["dcPasteCols"] = json.dumps([c if isinstance(c, str) and c in DC_COLUMNS else "" for c in cols]) if cols else ""
    return out


LIST_FILTER_PAGES = ("opex", "capex", "payments", "report")
_QUERY_SAFE = re.compile(r"[A-Za-z0-9_.,:=&%+-]{1,300}")


def _json_dict(raw: str, cap: int) -> Optional[Dict[str, Any]]:
    """The JSON object in the first `cap` characters of `raw`, else None."""
    try:
        d = json.loads(raw[:cap]) if raw else {}
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _clean_list_filter(raw: str) -> str:
    d = _json_dict(raw, 2000)
    clean = {k: v for k, v in (d or {}).items() if k in LIST_FILTER_PAGES and isinstance(v, str) and _QUERY_SAFE.fullmatch(v)}
    return json.dumps(clean) if clean else ""


RECENT_SPEND_TYPES = ("opex", "capex", "contract", "proposal", "payment", "docbundle", "item")
RECENT_SPEND_MAX = 8
_RECENT_CODE = re.compile(r"[A-Za-z0-9-]{1,30}")


def _json_list(raw: str, cap: int) -> List[Any]:
    """The JSON list in the first `cap` characters of `raw`, else an empty list."""
    try:
        d = json.loads(raw[:cap]) if raw else []
    except ValueError:
        return []
    return d if isinstance(d, list) else []


def _clean_recent_spend(raw: str) -> str:
    clean = [{"type": x["type"], "code": x["code"], "title": str(x.get("title") or "")[:120]} for x in _json_list(raw, 3000)
             if isinstance(x, dict) and x.get("type") in RECENT_SPEND_TYPES and isinstance(x.get("code"), str) and _RECENT_CODE.fullmatch(x["code"])]
    return json.dumps(clean[:RECENT_SPEND_MAX], ensure_ascii=False) if clean else ""


RECENT_ENTITY_TYPES = ("host", "vm", "server", "datastore", "ci")
RECENT_ENTITY_MAX = 8
PINNED_PAGES_MAX = 12
_CI_KIND = re.compile(r"[a-z_]{1,30}")
_PAGE_ID = re.compile(r"[a-z0-9-]{1,40}")


def _clean_recent_entity(raw: str) -> str:
    """name / vc / id address the card; kind and sub are the words shown beside it."""
    clean = []
    for x in _json_list(raw, 3500):
        if not isinstance(x, dict) or x.get("type") not in RECENT_ENTITY_TYPES or not isinstance(x.get("name"), str) or not x["name"]:
            continue
        kind = x.get("kind")
        clean.append({"type": x["type"], "name": x["name"][:120], "vc": str(x.get("vc") or "")[:64],
                      "id": x["id"] if type(x.get("id")) is int and x["id"] > 0 else None,
                      "kind": kind if isinstance(kind, str) and _CI_KIND.fullmatch(kind) else x["type"], "sub": str(x.get("sub") or "")[:80]})
    return json.dumps(clean[:RECENT_ENTITY_MAX], ensure_ascii=False) if clean else ""


def _clean_pinned_pages(raw: str) -> str:
    clean = list(dict.fromkeys(x for x in _json_list(raw, 1000) if isinstance(x, str) and _PAGE_ID.fullmatch(x)))
    return json.dumps(clean[:PINNED_PAGES_MAX]) if clean else ""


SAVED_VIEWS_MAX = 8
_VIEW_HASH = re.compile(r"#/[a-z0-9/-]{1,60}\?[^\s<>\"'`]{1,200}")


def _clean_saved_views(raw: str) -> str:
    """Only addresses inside the app (hash of a page + its query): the hash becomes a link in the menu."""
    clean = [{"name": x["name"].strip()[:60], "hash": x["hash"]} for x in _json_list(raw, 3000)
             if isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"].strip() and isinstance(x.get("hash"), str) and _VIEW_HASH.fullmatch(x["hash"])]
    return json.dumps(clean[:SAVED_VIEWS_MAX], ensure_ascii=False) if clean else ""


OWNER_SCOPE_KEYS = ("systems", "owners", "departments", "projects", "criticality")


def _clean_owner_scope(raw: str) -> str:
    d = _json_dict(raw, 3000) or {}
    clean = {k: [str(x)[:255] for x in d[k][:50]] for k in OWNER_SCOPE_KEYS if isinstance(d.get(k), list)}
    return json.dumps(clean, ensure_ascii=False) if clean else ""


def _stored_prefs(row: Optional[UserPref]) -> Dict[str, Any]:
    try:
        data = json.loads(row.data) if row and row.data else {}
    except ValueError:
        return {}
    return _clean_prefs(data) if isinstance(data, dict) else {}


def _iso(d: Optional[dt.date]) -> Optional[str]:
    return d.isoformat() if d else None


@router.get("/help/guide", summary="Hướng dẫn sử dụng chi tiết (Markdown)")
def help_guide(user: User = Depends(get_current_user)):
    """The detailed user guide (Markdown) for the in-app help dialog; the client escapes everything it renders."""
    try:
        return {"markdown": _GUIDE.read_text(encoding="utf-8")}
    except OSError:
        raise HTTPException(status_code=404, detail="Bản cài này chưa kèm tài liệu hướng dẫn.") from None


@router.get("/inbox", summary="Hộp việc cần xử lý từ mọi module")
def get_inbox(show: str = Query(default="open", pattern="^(open|all|done)$"), fresh: bool = False,
              user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Items of every module the user may see; `open` hides items marked done or snoozed (`hidden` counts them)."""
    today = today_vn()
    items, errors = inbox.collect(db, use_cache=not fresh)
    features = get_features(db)
    acks = {a.item_key: a for a in db.query(InboxAck).filter(InboxAck.username == user.username)}
    assigned = _assignments(db, [it["key"] for it in items])
    from ..events.models import OpsEventOpen
    incident_of = {(src, key): iid for src, key, iid in db.query(OpsEventOpen.source, OpsEventOpen.event_key,
                                                                 OpsEventOpen.incident_id).filter(OpsEventOpen.incident_id.isnot(None))}
    from ..events.models import OpsEvent, OpsIncident
    from ..events.service import _assignee_names
    from ..models import utcnow
    # "new": opened or got worse in the last 24 h (event store) — page verdicts lead with these, the rest is backlog
    fresh = {(src, key) for src, key in db.query(OpsEvent.source, OpsEvent.event_key).filter(
        OpsEvent.at >= utcnow() - dt.timedelta(hours=24), OpsEvent.transition.in_(("open", "worse"))).distinct()}
    # the incident an item belongs to, in one query: its detail shows "Sự cố #N · state · who" (one record, two views)
    incs = db.query(OpsIncident).filter(OpsIncident.id.in_(set(incident_of.values()))).all() if incident_of and access.can(user, "incidents") else []
    names = _assignee_names(db, incs)
    inc_rows = {i.id: {"id": i.id, "status": i.status, "assignee": i.assignee, "assigneeName": names.get(i.assignee),
                       "ackedBy": i.acked_by} for i in incs}
    # a grouped row is picked up only when every member incident is: an open one, else a closed one (it no longer covers
    # the item), stands for the row
    handled = {"open": 0, "resolved": 1, "acked": 2}
    out, counts, shown, hidden_n = [], {k: 0 for k in inbox.LEVELS}, Counter(), {"done": 0, "snooze": 0}
    hidden_inc: Dict[int, str] = {}      # open incidents behind items this user put away → the item's level now
    visible_inc: set = set()      # …unless another item still in view covers the same incident
    for it in items:
        if not inbox.visible(it, user, features):
            continue
        a = acks.get(it["key"])
        hidden = bool(a and (a.state == "done" or (a.state == "snooze" and a.until and a.until >= today)))
        keys = [it["alertKey"], *it.get("members", [])]
        own = sorted({iid for k in keys if (iid := incident_of.get((it["source"], k))) in inc_rows}, key=lambda x: (handled[inc_rows[x]["status"]], x))
        if not hidden:
            visible_inc.update(own)
        if hidden:
            hidden_n[a.state] += 1
            for x in own:
                if inc_rows[x]["status"] != "resolved" and (x not in hidden_inc or inbox.LEVEL_RANK[it["level"]] < inbox.LEVEL_RANK[hidden_inc[x]]):
                    hidden_inc[x] = it["level"]
        if (show == "open" and hidden) or (show == "done" and not hidden):
            continue
        if not hidden:
            shown[it["source"]] += 1
            if shown[it["source"]] > inbox.MAX_PER_SOURCE:      # the worst ones are listed; hiding some brings up the next
                continue
            counts[it["level"]] += 1
        iid = own[0] if own else None
        links = it["links"] + ([{"label": f"Sự cố #{iid}", "page": "incidents", "query": f"id={iid}"}] if iid else [])
        out.append({**{k: v for k, v in it.items() if k not in ("role", "feature", "push", "ci", "members", "disk", "volume")}, "links": links,
                    "fresh": any((it["source"], k) in fresh for k in keys),
                    "due": _iso(it["due"]), "incident": {**inc_rows[iid], "count": len(own),
                                                    "openIds": [x for x in own if inc_rows[x]["status"] != "resolved"]} if iid else None,
                    "levelLabel": inbox.LEVEL_LABELS[it["level"]], "sourceLabel": inbox.SOURCE_LABELS[it["source"]],
                    "ack": {"state": a.state, "until": _iso(a.until)} if hidden else None,      # a snooze that ran out is an open item again
                    "assignee": assigned.get(it["key"])})
    sources = {s: {"label": inbox.SOURCE_LABELS[s], "worst": None, "count": 0} for s in inbox.SOURCE_LABELS}
    for it in out:
        if it["ack"] and show != "done":
            continue
        s = sources[it["source"]]
        s["count"] += 1     # open items: the same unit as the sidebar badge and the page verdicts
        if s["worst"] is None or inbox.LEVEL_RANK[it["level"]] < inbox.LEVEL_RANK[s["worst"]]:
            s["worst"] = it["level"]
    hidden_inc = {k: v for k, v in hidden_inc.items() if k not in visible_inc}
    sources = {s: v for s, v in sources.items() if access.can_open(user, SOURCE_AREA.get(s, "settings")) and is_on(features, FEATURE_AREA.get(s))
               and (s != "spend" or (is_on(features, "spend") and has_role(user, "viewer"))) and (s != "system" or is_admin(user))}
    # capped: sources with more open items than listed, so the page can say "at least"; every count is of this list
    _add_ips(db, out)
    return {"items": out, "total": len(out), "capped":[s for s in sources if shown[s] > inbox.MAX_PER_SOURCE], "hidden": hidden_n, "counts": counts, "sources": sources,
            "unavailable": [s for s in sources if s in errors], "incidents": _open_incidents(db) if access.can(user, "incidents") else None,
            "hiddenIncidents": {"count": len(hidden_inc), "worst": min(hidden_inc.values(), key=inbox.LEVEL_RANK.get) if hidden_inc else None}}


_NAME_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{3,}")
_LISTED_NAME = re.compile(r"(?:(?<=, )|^)[A-Za-z0-9][A-Za-z0-9._-]{3,}(?=\s*(?:,|$))")      # one entry of "vm-a, vm-b, …"


def _add_ips(db: Session, items: List[Dict[str, Any]]) -> None:
    """Rule 9: a VM named in an item title or an event line carries its IP (`ip`); an item gets it only when its title
    names exactly one VM. Words are matched against the VM index, so the inbox sources need no change.
    shortcut: a VM name without digit, dot, dash or underscore is not matched; pass the IP from the source for those."""
    if not items:
        return
    idx = None

    def ips_in(text: str, vc: Optional[str] = None) -> List[str]:
        nonlocal idx
        words = [w for w in (x.rstrip(".") for x in _NAME_WORD.findall(text)) if not w.isalpha()]
        if not words:
            return []
        idx = vm_ip.index(db) if idx is None else idx
        return list(dict.fromkeys(ip for w in words if (ip := vm_ip.ip_of(idx, w, vc))))

    for it in items:
        vc = next((x["entity"].get("vc") for x in it.get("links") or [] if x.get("entity")), None) or None
        found = ips_in(it["title"], vc)
        if len(found) == 1 and found[0] not in it["title"]:
            it["ip"] = found[0]
        events = []
        for e in it.get("events") or []:      # copies: the collected items are cached and shared
            found = [] if e.get("ip") else ips_in(e["title"], (e.get("entity") or {}).get("vc") or None)
            events.append({**e, "ip": ", ".join(found)} if found and not any(ip in e["title"] for ip in found) else e)
        it["events"] = events
        if not events and it.get("detail"):      # "vm-a, vm-b, … → action": the VM list lives in the text only
            names, arrow, action = it["detail"].partition("→")
            it["detail"] = _LISTED_NAME.sub(lambda m: f"{m[0]} ({found[0]})" if (found := ips_in(m[0], vc)) else m[0], names) + arrow + action


def _open_incidents(db: Session) -> Dict[str, Any]:
    """Badge of "Sự cố & thay đổi": incidents nobody has picked up yet (status open), worst peak level first; then how many of them are crit / bad."""
    from ..events import service as events
    from ..events.models import OpsIncident
    from ..shared.levels import worst
    q = db.query(OpsIncident.peak_level).filter(OpsIncident.status == "open")
    hidden = events._hidden_sources(db)
    if hidden:
        q = q.filter(OpsIncident.source.notin_(hidden))
    levels = [lv for (lv,) in q]
    return {"count": len(levels), "worst": worst(*levels) if levels else None,
            "crit": levels.count("crit"), "bad": levels.count("bad")}


MAX_BULK_ACKS = 200


@router.post("/inbox/ack", summary="Đánh dấu xong, hoãn hoặc khôi phục mục trong hộp việc")
def ack_item(data: Dict[str, Any] = Body(...), user: User = Depends(require_operate), db: Session = Depends(get_db, scope="function")):
    """One item (`key`) or several (`keys`, ≤ MAX_BULK_ACKS: "Ẩn / xong cả nhóm") marked done, snoozed or restored."""
    raw = data.get("keys") if isinstance(data.get("keys"), list) else [data.get("key")]
    keys = list(dict.fromkeys(str(k or "")[:255] for k in raw if k))
    action = data.get("action")
    if not keys or len(keys) > MAX_BULK_ACKS or action not in ("done", "snooze", "undo"):
        raise HTTPException(400, "Thao tác không hợp lệ.")
    if action == "undo":
        db.query(InboxAck).filter(InboxAck.username == user.username, InboxAck.item_key.in_(keys)).delete(synchronize_session=False)
        db.commit()
        return {"ok": True, "count": len(keys)}
    until = None
    if action == "snooze":
        try:
            days = int(data.get("days") or 7)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(400, "Số ngày tạm ẩn không hợp lệ.") from None
        if not 1 <= days <= 90:
            raise HTTPException(400, "Tạm ẩn từ 1 đến 90 ngày.")
        until = today_vn() + dt.timedelta(days=days)
    _ack_many(db, user, keys, action, until)
    return {"ok": True, "until": _iso(until), "count": len(keys)}


def _ack_many(db: Session, user: User, keys: List[str], action: str, until: Optional[dt.date]) -> None:
    """Same result as _ack_one per key, in 3 queries + one commit (read marks, count, evict); a race falls back to per key."""
    rows = {r.item_key: r for r in db.query(InboxAck).filter(InboxAck.username == user.username, InboxAck.item_key.in_(keys))}
    new = [k for k in keys if k not in rows]
    over = db.query(InboxAck).filter_by(username=user.username).count() + len(new) - MAX_ACKS if new else 0
    if over > 0:      # keep the table small: forget the oldest marks of this user first
        for old in db.query(InboxAck).filter(InboxAck.username == user.username, InboxAck.item_key.notin_(keys)) \
                .order_by(InboxAck.created_at).limit(over):
            db.delete(old)
    now = dt.datetime.utcnow()
    for row in rows.values():
        row.state, row.until, row.created_at = action, until, now
    try:                            # the INSERT is sent here, not at commit: the race must be caught around it
        db.bulk_insert_mappings(InboxAck, [{"username": user.username, "item_key": k, "state": action, "until": until,
                                            "created_at": now} for k in new])
        db.commit()
    except IntegrityError:          # double click / two tabs inserted a key first (BEQ-09)
        db.rollback()
        for key in keys:
            _ack_one(db, user, key, action, until)


def _ack_one(db: Session, user: User, key: str, action: str, until: Optional[dt.date]) -> None:
    row = db.query(InboxAck).filter_by(username=user.username, item_key=key).first()
    if row is None and db.query(InboxAck).filter_by(username=user.username).count() >= MAX_ACKS:
        # keep the table small: forget the oldest marks of this user first
        oldest = db.query(InboxAck).filter_by(username=user.username).order_by(InboxAck.created_at).first()
        db.delete(oldest)
    row = row or InboxAck(username=user.username, item_key=key)
    row.state, row.until, row.created_at = action, until, dt.datetime.utcnow()
    db.add(row)
    try:
        db.commit()
    except IntegrityError:          # double click / two tabs: the other request inserted it first (BEQ-09)
        db.rollback()
        row = db.query(InboxAck).filter_by(username=user.username, item_key=key).first()
        row.state, row.until, row.created_at = action, until, dt.datetime.utcnow()
        db.commit()


def _display(u: Optional[User], username: str) -> str:
    return (u.display_name or u.username) if u else username


def _assignments(db: Session, keys: List[str]) -> Dict[str, Dict[str, Any]]:
    """item key -> {username, displayName, assignedBy, assignedAt}; two queries whatever the item count."""
    if not keys:
        return {}
    rows = db.query(InboxAssignment).filter(InboxAssignment.item_key.in_(keys)).all()
    names = {r.assignee for r in rows} | {r.assigned_by for r in rows}
    users = {u.username: u for u in db.query(User).filter(User.username.in_(names))} if names else {}
    return {r.item_key: {"username": r.assignee, "displayName": _display(users.get(r.assignee), r.assignee),
                         "assignedBy": _display(users.get(r.assigned_by), r.assigned_by),
                         "assignedAt": r.assigned_at.isoformat() if r.assigned_at else None} for r in rows}


@router.get("/inbox/assignees", summary="Người có thể nhận xử lý một mục trong hộp việc")
def inbox_assignees(key: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """People one item can be given to: only when the caller sees the item, and only people who see it too
    (name only — no email, role or login details). Not a user directory."""
    items, _ = inbox.collect(db)
    it = next((x for x in items if x["key"] == key[:255]), None) if key else None
    features = get_features(db)
    if it is None or not inbox.visible(it, user, features):
        raise HTTPException(404, "Không tìm thấy việc này, có thể nó đã được xử lý. Tải lại Inbox.")
    from ..events import service as events
    return [{"username": u.username, "displayName": u.display_name or u.username} for u in events.app_users(db)
            if inbox.visible(it, u, features)]


@router.post("/inbox/assign", summary="Giao hoặc bỏ giao người xử lý một mục")
def assign_item(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_operate),
                db: Session = Depends(get_db, scope="function")):
    """Set or clear "Ai xử lý" of an inbox item. The caller must see the item, and the assignee too
    (otherwise the item would vanish from their inbox)."""
    key = str(data.get("key") or "")[:255]
    target = data.get("assignee")
    if not key or (target is not None and not isinstance(target, str)):
        raise HTTPException(400, "Thao tác không hợp lệ.")
    items, _ = inbox.collect(db)
    it = next((x for x in items if x["key"] == key), None)
    features = get_features(db)
    if it is None or not inbox.visible(it, user, features):
        raise HTTPException(404, "Không tìm thấy việc này, có thể nó đã được xử lý. Tải lại Inbox.")
    row = db.query(InboxAssignment).filter_by(item_key=key).first()
    if not target:
        if row:
            db.delete(row)
            db.add(AuditLog(username=user.username, action="inbox.unassign",
                            client_ip=client_ip(request),
                            detail=json.dumps({"key": key, "was": row.assignee}, ensure_ascii=False)))
        db.commit()
        return {"ok": True, "assignee": None}
    who = db.query(User).filter(User.username == target[:255]).first()
    if who is None:
        raise HTTPException(400, "Không có người dùng này.")
    if not can_use_app(who) or not inbox.visible(it, who, features):
        raise HTTPException(400, f"{_display(who, who.username)} không có quyền xem việc này nên không giao được.")
    # keep the table small: items resolve and keys change with the level
    db.query(InboxAssignment).filter(InboxAssignment.assigned_at < dt.datetime.utcnow() - dt.timedelta(days=180)).delete()
    row = row or InboxAssignment(item_key=key)
    row.assignee, row.assigned_by, row.assigned_at = who.username, user.username, dt.datetime.utcnow()
    db.add(row)
    audit = dict(username=user.username, action="inbox.assign", client_ip=client_ip(request),
                 detail=json.dumps({"key": key, "assignee": who.username}, ensure_ascii=False))
    db.add(AuditLog(**audit))
    try:
        db.commit()
    except IntegrityError:          # concurrent first assignment of the same item: last one wins (BEQ-09)
        db.rollback()
        row = db.query(InboxAssignment).filter_by(item_key=key).first()
        row.assignee, row.assigned_by, row.assigned_at = who.username, user.username, dt.datetime.utcnow()
        db.add(AuditLog(**audit))
        db.commit()
    return {"ok": True, "assignee": _assignments(db, [key]).get(key)}


@router.get("/agenda", summary="Lịch việc sắp tới: hết hạn, đợt thanh toán, mốc dự án")
def agenda(days: int = Query(default=120, ge=7, le=400), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Dated events of the next `days` days (and overdue ones): Opex expiry, payment instalments,
    license expiry, quotation validity, project milestones."""
    today = today_vn()
    end = today + dt.timedelta(days=days)
    features = get_features(db)
    out: List[Dict[str, Any]] = []

    def add(date, kind, title, detail, page, tone, query="", **extra):
        out.append({"date": date.isoformat(), "daysLeft": (date - today).days, "kind": kind, "title": title, "detail": detail,
                    "page": page, "query": query, "tone": tone, **extra})

    def mute_fields(source, ref, muted, open_=True):
        return {"source": source, "ref": ref, "muted": muted,
                "canMute": open_ and (muted is None or bool(muted["by"])) and _can_mute(user, source, features)}

    def tone_of(d: dt.date, warn: int = 60, bad: int = 30) -> str:
        n = (d - today).days
        return "crit" if n < 0 else "bad" if n <= bad else "warn" if n <= warn else "ok"

    sources = ["entitlement", "vsphere"] if access.can(user, "license") else []       # due() drops them when the module is off
    if access.can(user, "dcim"):
        sources.append("dell")
    kinds = {"entitlement": "license", "vsphere": "vsphere", "dell": "warranty"}
    for d in renewals.due(db, today, end, today - dt.timedelta(days=90), sources):
        add(d.end_date, kinds[d.source], f"{d.title} hết hạn", d.detail, d.page, tone_of(d.end_date), d.query,
            **mute_fields(d.source, d.ref, d.muted))
    if is_on(features, "backup") and access.can(user, "backup"):
        from ..dr import service as dr_service
        for s in dr_service.due_drills(db, today, days):
            if s["daysLeft"] >= -90:
                add(s["due"], "drill", f"Diễn tập khôi phục — {s['code']} {s['name']}",
                    f"lần gần nhất {s['last']:%d/%m/%Y}" if s["last"] else "chưa diễn tập", "bk-dr", tone_of(s["due"]) if s["last"] else "crit", f"q={s['code']}")   # never drilled = late
    if access.can(user, "iso"):
        from ..iso import actions, documents, schedule
        for a in actions.due(db, today, days):
            on = dt.date.fromisoformat(a["dueOn"])
            add(on, "iso", f"{a['code']} {a['title']}", a["owner"] or "", "iso-actions", tone_of(on, 30, 7), f"id={a['id']}")
        for t in schedule.reminders(db, today, days, lambda area: access.can(user, area)):
            if t["due"] and t["daysLeft"] <= days:      # a part never done has no day of its own in the calendar
                on = dt.date.fromisoformat(t["due"])
                add(on, "iso", t["title"], t["detail"] or t["owner"] or "", t["page"] or "iso-schedule", "crit" if t["never"] else tone_of(on, 30, 7), "" if t["page"] else f"q={quote(t['title'])}")
        for d in documents.due(db, today, days):
            on = dt.date.fromisoformat(d["reviewOn"])
            add(on, "iso", f"Rà soát lại {d['name']}", f"phiên bản {d['version']}{' · ' + d['owner'] if d['owner'] else ''}",
                "iso-documents", tone_of(on, 30, 7), f"q={quote(d['code'] or d['title'])}")
    if is_on(features, "spend") and has_role(user, "viewer"):
        from ..spend.models import Contract, ContractPayment, OpexItem, Quotation, QuoteRequest, SpendVendor
        vendors = {v.id: spend_service.vendor_label(v) for v in db.query(SpendVendor)}
        items = (db.query(OpexItem).filter(OpexItem.status.in_(("planned", "active")), OpexItem.end_date <= end,
                                           OpexItem.end_date >= today - dt.timedelta(days=90)).order_by(OpexItem.end_date).limit(400).all())
        muted = renewals.opex_mutes(db, [o.id for o in items if o.status == "active"], today)
        for o in items:
            add(o.end_date, "opex", f"{o.code} hết hạn — {o.title}",
                f"{vendors.get(o.vendor_id, '—')} · {spend_service.money_vn(o.amount_gross)}{' · dự kiến' if o.status == 'planned' else ''}",
                "spend-opex", tone_of(o.end_date), f"code={o.code}",
                **mute_fields("opex", str(o.id), muted.get(str(o.id)), o.status == "active"))
        for p, c in (db.query(ContractPayment, Contract).join(Contract, Contract.id == ContractPayment.contract_id)
                     .filter(ContractPayment.status.in_(("pending", "submitted")), ContractPayment.due_date.isnot(None),
                             ContractPayment.due_date <= end).order_by(ContractPayment.due_date).limit(400)):
            add(p.due_date, "payment", f"{c.code} — đợt {p.seq}: {p.title}",
                f"{vendors.get(c.vendor_id, '—')} · {spend_service.money_vn(p.amount)} · {'đã nộp hồ sơ' if p.status == 'submitted' else 'chờ hồ sơ'}",
                "spend-contracts", tone_of(p.due_date, 30, 7), f"code={quote(c.code)}&pay={p.id}")
        for q, r in (db.query(Quotation, QuoteRequest).join(QuoteRequest, QuoteRequest.id == Quotation.request_id)
                     .filter(QuoteRequest.status.in_(("draft", "comparing")), Quotation.valid_until.isnot(None),
                             Quotation.valid_until <= end, Quotation.valid_until >= today).limit(200)):
            add(q.valid_until, "quote", f"{r.code} — báo giá {vendors.get(q.vendor_id, '—')} hết hiệu lực", r.title,
                "spend-quotes", tone_of(q.valid_until, 14, 7))
        from ..spend import renovation as rv
        for m in rv.open_milestones(db, end, since=today - dt.timedelta(days=rv.MILESTONE_STALE_DAYS), limit=400):
            add(m.due_date, "milestone", f"{m.code} — mốc {m.name}", f"Giai đoạn {rv.PHASE_LABELS[m.phase]} · {m.project}",
                "spend-renovations", tone_of(m.due_date, rv.MILESTONE_SOON_DAYS, 3), f"code={quote(m.code)}")
    if is_admin(user):
        from ..models import DataSource
        for r in (db.query(DataSource).filter(DataSource.enabled.is_(True), DataSource.credential_expires.isnot(None),
                                              DataSource.credential_expires <= end,
                                              DataSource.credential_expires >= today - dt.timedelta(days=90))):
            add(r.credential_expires, "credential", f"Key / mật khẩu {r.name} hết hạn", f"{r.kind} · {r.host}", "set-sources",
                "crit" if r.credential_expires < today else "warn")
    out.sort(key=lambda x: (x["date"], x["title"]))
    return {"today": today.isoformat(), "days": days, "items": out}


def _can_mute(user: User, source: str, features: Dict[str, bool]) -> bool:
    if source == "opex":
        return is_on(features, "spend") and has_role(user, "editor")
    if source == "dell":
        return access.can(user, "dcim", "edit")
    return access.can(user, "license", "edit")


@router.put("/agenda/mute", summary="Bỏ qua nhắc hoặc nhắc lại một khoản đến hạn")
def mute_renewal(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """"Bỏ qua nhắc" (muted = true) or "Nhắc lại". The permission follows the source of the object."""
    source, ref, muted, reason = data.get("source"), data.get("ref"), data.get("muted"), data.get("reason")
    if source not in RENEWAL_SOURCES or not isinstance(ref, str) or not 0 < len(ref) <= 160 or not isinstance(muted, bool):
        raise HTTPException(400, "Yêu cầu không hợp lệ.")
    if reason is not None and (not isinstance(reason, str) or len(reason) > 300):
        raise HTTPException(400, "Lý do tối đa 300 ký tự.")
    if not _can_mute(user, source, get_features(db)):
        raise HTTPException(403, "Vai trò của bạn không được đổi nhắc hạn của khoản này.")
    row = db.query(RenewalMute).filter_by(source=source, ref=ref).first()
    done = {"ok": True}
    if bool(row) == muted:
        return done
    if muted:
        today = today_vn()
        hit = next((d for d in renewals.due(db, today, dt.date(2999, 12, 31), dt.date(2000, 1, 1), [source]) if d.ref == ref), None)
        if not hit:
            raise HTTPException(404, "Không tìm thấy khoản đến hạn này.")
        db.add(RenewalMute(source=source, ref=ref, reason=(reason or "").strip() or None, end_date=hit.end_date, muted_by=user.username))
        try:
            db.flush()
        except IntegrityError:          # someone else muted it just now
            db.rollback()
            return done
    else:
        db.delete(row)
    return inbox.changed(db, user, "renewals.mute" if muted else "renewals.unmute",
                         {"source": source, "ref": ref, **({"reason": reason} if muted and reason else {})}, lambda _db: done)


@router.get("/me/prefs", summary="Đọc tuỳ chọn cá nhân")
def get_prefs(user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return _stored_prefs(db.get(UserPref, user.username))


@router.put("/me/prefs", summary="Lưu tuỳ chọn cá nhân")
def put_prefs(data: Dict[str, Any] = Body(...), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    if len(json.dumps(data, ensure_ascii=False, default=str).encode()) > MAX_PREFS_BYTES:
        raise HTTPException(413, "Tuỳ chọn quá lớn.")
    # Merge: each screen sends only its own keys (home: inbox / agenda, ui.js: theme, history, reports).
    row = db.get(UserPref, user.username) or UserPref(username=user.username)
    clean = {**_stored_prefs(row), **_clean_prefs(data)}
    row.data, row.updated_at = json.dumps(clean, ensure_ascii=False), dt.datetime.utcnow()
    db.add(row)
    db.commit()
    return clean


@router.post("/admin/ops-alerts/run", summary="Kiểm tra cảnh báo vận hành ngay")
def run_ops_alerts(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Check operations alerts now (normally after each scheduled sync)."""
    return ops_alerts.check_and_notify(db)
