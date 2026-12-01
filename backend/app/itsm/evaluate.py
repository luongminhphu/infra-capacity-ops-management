"""How well the table reader does on requests a person approved (ICO learning, L-03). The person's lines are the answer key.

score(cases)  pure: precision / recall per field and per template, share of requests read exactly right, split by whether
              the person changed the built-in reading ("edited") or not.
cases(db)     reviewed requests whose body is unchanged since approval and still has the same number of lines.
stats(db)     numbers for GET /api/itsm/parser-stats (cached 10 minutes; invalidate() after a decision)."""
import datetime as dt
import hashlib
import json
import threading
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..shared.text import norm_text
from .models import ItsmLabelProposal, ItsmRequest, ItsmRequestLine
from .parse import parse_html

FIELDS = ("vm_name", "vcpu", "ram_gb", "disk_gb", "ip", "subnet", "env", "os", "qty")
CACHE_SECONDS = 600
WINDOW_DAYS = 180

_cache: Dict[str, Any] = {"at": 0.0, "data": None}
_lock = threading.Lock()


def _key(v: Any) -> Any:
    """Comparable form of a value; None = empty (0 counts as empty for numbers, like the reader's "not given")."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2) or None
    return norm_text(str(v)) or None


def _compare(read: List[Dict[str, Any]], expected: List[Dict[str, Any]]) -> Dict[str, List[int]]:
    """{field: [tp, fp, fn]} comparing line i with line i (a missing read line is all empty)."""
    out = {f: [0, 0, 0] for f in FIELDS}
    for i, want in enumerate(expected):
        got = read[i] if i < len(read) else {}
        for f in FIELDS:
            w, g = _key(want.get(f)), _key(got.get(f))
            if g == w:
                out[f][0] += w is not None
            else:                                   # a wrong value is both a false positive and a miss
                out[f][1] += g is not None
                out[f][2] += w is not None
    return out


def _ratio(a: int, b: int) -> Optional[float]:
    return round(a / b, 3) if b else None


def _pack(tp: int, fp: int, fn: int) -> Dict[str, Any]:
    p, r = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    return {"precision": p, "recall": r, "f1": round(2 * p * r / (p + r), 3) if p and r else (0.0 if p is not None and r is not None else None),
            "tp": tp, "fp": fp, "fn": fn}


def _group(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    tp = sum(i["tp"] for i in items)
    fp = sum(i["fp"] for i in items)
    fn = sum(i["fn"] for i in items)
    exact = sum(i["exact"] for i in items)
    return {"cases": len(items), "exactPct": round(100 * exact / len(items), 1) if items else None, **_pack(tp, fp, fn)}


def score(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    """case = {template, html, expected: [line], edited: bool, labels?: {label_norm: field}, read?: the lines already read} → see module doc."""
    per: List[Dict[str, Any]] = []
    totals = {f: [0, 0, 0] for f in FIELDS}
    for c in cases:
        read = c["read"] if "read" in c else parse_html(c["html"], c.get("labels"))["lines"]
        cmp = _compare(read, c["expected"])
        for f, (a, b, d) in cmp.items():
            totals[f][0] += a
            totals[f][1] += b
            totals[f][2] += d
        per.append({"template": c.get("template") or "", "edited": bool(c.get("edited")),
                    "tp": sum(v[0] for v in cmp.values()), "fp": sum(v[1] for v in cmp.values()), "fn": sum(v[2] for v in cmp.values()),
                    "exact": not any(v[1] or v[2] for v in cmp.values())})
    by_t: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for x in per:
        by_t[x["template"]].append(x)
    return {"cases": len(per), "fields": {f: _pack(*v) for f, v in totals.items()}, "exactPct": _group(per)["exactPct"],
            "byTemplate": [{"template": t, **_group(v)} for t, v in sorted(by_t.items())],
            "unchanged": _group([x for x in per if not x["edited"]]), "edited": _group([x for x in per if x["edited"]])}


def cases(db: Session, limit: int = 300) -> Dict[str, Any]:
    """{"cases": [...], "skipped": n} from the newest reviewed requests. A request is kept when its body still hashes to
    reviewed_hash (the answer was given for this body), has a <table, and the reader finds as many lines as the person kept
    (else lines were added / removed by hand and order matching is meaningless: skipped).
    edited = the person's lines differ from what the BUILT-IN reader (no learned labels) finds — nothing stores the reading
    from approval time, and this is the group learning can improve; the current reading uses the approved labels."""
    from .process import labels
    reqs = (db.query(ItsmRequest).filter(ItsmRequest.reviewed_hash.isnot(None), ItsmRequest.parse_status != "failed",
                                         ItsmRequest.description.like("%<table%"))
            .order_by(ItsmRequest.reviewed_at.desc()).limit(limit).all())
    lines: Dict[int, List[ItsmRequestLine]] = defaultdict(list)
    ids = [r.id for r in reqs]
    for i in range(0, len(ids), 500):
        for ln in db.query(ItsmRequestLine).filter(ItsmRequestLine.request_id.in_(ids[i:i + 500])).order_by(ItsmRequestLine.line_no):
            lines[ln.request_id].append(ln)
    maps: Dict[str, Dict[str, str]] = {}
    out, skipped = [], 0
    for r in reqs:
        if hashlib.sha256((r.description or "").encode("utf-8")).hexdigest() != r.reviewed_hash:
            skipped += 1
            continue
        lm = maps.get(r.template or "")
        if lm is None:
            lm = maps[r.template or ""] = labels(db, r.template)
        expected = [{f: getattr(ln, f) for f in FIELDS} for ln in lines[r.id]]
        read = parse_html(r.description, lm)["lines"]
        if len(read) != len(expected) or not expected:
            skipped += 1
            continue
        base = parse_html(r.description)["lines"]
        edited = any(v[1] or v[2] for v in _compare(base, expected).values())
        out.append({"template": r.template or "", "html": r.description, "expected": expected, "edited": edited, "labels": lm, "read": read})
    return {"cases": out, "skipped": skipped}


def invalidate() -> None:
    with _lock:
        _cache["data"] = None


def _compute(db: Session) -> Dict[str, Any]:
    counts = dict(db.query(ItsmRequest.parse_status, func.count()).group_by(ItsmRequest.parse_status).all())
    tabled = ItsmRequest.description.like("%<table%")
    with_table = db.query(func.count()).filter(tabled).scalar() or 0
    parsed_t = db.query(func.count()).filter(tabled, ItsmRequest.parse_status == "parsed").scalar() or 0
    unknown = ItsmRequest.unknown_labels.isnot(None) & (ItsmRequest.unknown_labels != "[]")
    with_unknown = db.query(func.count()).filter(ItsmRequest.parse_status == "parsed", unknown).scalar() or 0
    since = dt.datetime.utcnow() - dt.timedelta(days=WINDOW_DAYS)
    seen: Dict[str, Dict[str, Any]] = {}
    for (u,) in db.query(ItsmRequest.unknown_labels).filter(unknown, func.coalesce(ItsmRequest.created_at, ItsmRequest.fetched_at) >= since):
        for label in {x.strip() for x in json.loads(u or "[]") if str(x).strip()}:
            seen.setdefault(norm_text(label), {"label": label, "requests": 0})["requests"] += 1
    got = cases(db)
    ev = score(got["cases"])
    n = ev["cases"]
    return {"total": sum(counts.values()), "parsed": counts.get("parsed", 0), "review": counts.get("review", 0), "failed": counts.get("failed", 0),
            "autoPct": round(100 * parsed_t / with_table, 1) if with_table else None,
            "parsedWithUnknown": with_unknown,
            "editRate": round(ev["edited"]["cases"] / n, 3) if n else None,
            "topUnknown": sorted(seen.values(), key=lambda x: (-x["requests"], x["label"]))[:10],
            "proposalsPending": db.query(func.count()).select_from(ItsmLabelProposal).filter(ItsmLabelProposal.status == "pending").scalar() or 0,
            "eval": {**ev, "skipped": got["skipped"]}}


def stats(db: Session) -> Dict[str, Any]:
    """Cached 10 minutes in this process; a decision on the page calls invalidate()."""
    with _lock:
        if _cache["data"] is not None and time.monotonic() - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
    data = {**_compute(db), "computedAt": dt.datetime.utcnow().isoformat() + "Z"}
    with _lock:
        _cache["at"], _cache["data"] = time.monotonic(), data
    return data
