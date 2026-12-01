"""Learn table labels from what reviewers fix, and suggest labels for the unknown ones (ICO learning, L-02).

Nothing here changes how a request is read: everything lands in itsm_label_proposal and only an admin's decision writes
itsm_label_map (routers/itsm.py). No AI — rules, difflib and the type of the values.

evidence()  pure: one reviewed request → "this unmapped column held this field" / "did not" (F4 rules);
refresh()   evidence ≥ 3 requests with no counter-evidence → learned proposal; unknown labels of the last 180 days →
            similar (difflib ≥ 0,8 to a known label) / value_type (IP, subnet, size, env, OS) proposals."""
import datetime as dt
import difflib
import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..shared.identity import norm_ip
from ..shared.text import norm_text, parse_number
from .models import LINE_FIELDS, ItsmLabelEvidence, ItsmLabelMap, ItsmLabelProposal, ItsmRequest
from .parse import DEFAULT_LABELS, _value, grid, size_gb, with_unit

LEARN_FIELDS = tuple(f for f in LINE_FIELDS if f != "note")      # free text is not learned
MIN_REQUESTS = 3
WINDOW_DAYS = 180
SIMILAR = 0.8
SAMPLE_REQUESTS = 20            # requests read per label to see what its cells look like
MAX_LABELS = 100


def norm(text: str) -> str:
    """The one way a label becomes a key (itsm_label_proposal / evidence label_norm is 128 characters)."""
    return norm_text(text)[:128]


def _key(field: str, v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 3)
    if field == "ip":
        return norm_ip(v) or norm_text(str(v)) or None
    return norm_text(str(v)) or None


def evidence(tables: List[Dict[str, Any]], reviewed: List[Dict[str, Any]], parsed: List[Dict[str, Any]]) -> List[Tuple[str, str, bool]]:
    """[(label_norm, field, agrees)] for one reviewed request. tables = parse.grid(body), reviewed = the person's lines (in
    order), parsed = the lines the reader produced. Only a column the reader could not map (field None) is looked at, only for
    a field the reader left empty or got different, and only when the person's values equal the column on EVERY row, in exactly
    one such column, which holds ≥ 2 distinct values (a one-row request is exempt: it needs more requests instead).
    A column with values of that kind that does not match is counter-evidence (agrees False)."""
    cands = [t for t in tables if t["orientation"] == "horizontal" and t["role"] is None and len(t["rows"]) == len(reviewed)]
    if len(cands) != 1 or not reviewed:
        return []                                   # no table, several tables, or the person added / removed rows
    t = cands[0]
    cols = [i for i, (f, h) in enumerate(zip(t["fields"], t["head"])) if f is None and norm(h)]
    got = lambda j, f: parsed[j].get(f) if j < len(parsed) else None      # noqa: E731
    out: Dict[Tuple[str, str], bool] = {}
    for f in LEARN_FIELDS:
        want = [_key(f, ln.get(f)) for ln in reviewed]
        if all(w is None for w in want) or want == [_key(f, got(j, f)) for j in range(len(reviewed))]:
            continue                                # nothing typed, or the reader already agrees with the person
        base = [float(got(j, f) or 0) for j in range(len(reviewed))] if f == "disk_gb" else []
        extra = any(base)                           # disks already read: the column is an additional disk
        target = "disk_extra" if extra else f
        if extra:
            want = [None if ln.get(f) is None else round(float(ln[f]) - b, 3) for ln, b in zip(reviewed, base)]
        matches, others = [], []
        for i in cols:
            vals = [_value("disk_gb" if f == "disk_extra" else f, with_unit(t["head"][i], r[i]) if i < len(r) else "") for r in t["rows"]]
            keys = [_key(f, v) for v in vals]
            if all(k is None for k in keys):
                continue                            # the column holds nothing of this kind: no opinion
            (matches if keys == want and None not in want else others).append((i, len(set(keys))))
        usable = [i for i, n in matches if n >= 2 or len(t["rows"]) == 1]
        for i, _ in others:
            out[(norm(t["head"][i]), target)] = False
        if len(matches) == 1 and usable:
            out.setdefault((norm(t["head"][usable[0]]), target), True)
    return [(label, field, agrees) for (label, field), agrees in out.items()]


def store(db: Session, req: ItsmRequest, tables: List[Dict[str, Any]], reviewed: List[Dict[str, Any]], parsed: List[Dict[str, Any]]) -> int:
    """Rewrite the evidence of one request (delete + insert: reviewing again never adds up). Returns the rows written."""
    db.query(ItsmLabelEvidence).filter(ItsmLabelEvidence.request_id == req.id).delete(synchronize_session=False)
    rows = evidence(tables, reviewed, parsed)
    for label, field, agrees in rows:
        db.add(ItsmLabelEvidence(request_id=req.id, label_norm=label, field=field, template="", agrees=agrees))
    return len(rows)


# ---------------------------------------------------------------- suggestions from the cells of an unknown label
_ENV = {"prod", "production", "uat", "dev", "test", "staging", "stg", "qa", "dr"}
_OS = ("windows", "ubuntu", "rhel", "red hat", "centos", "debian", "suse", "rocky", "alma", "oracle linux", "linux")
_CIDR = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}$")
_UNIT = re.compile(r"^\s*\d[\d.,]*\s*(?:gb|tb|mb|gib|tib)\s*$", re.I)
_RAM = ("ram", "memory", "bo nho", "mem")
_DISK = ("disk", "storage", "luu tru", "dung luong", "dung tich", "o cung", "hdd", "ssd", "nvme")


def classify(label_norm: str, cells: List[str]) -> Optional[Tuple[str, float]]:
    """(field, share of cells that look like it) from the cells under an unknown label; None when it cannot be told."""
    cells = [c.strip() for c in cells if c.strip()]
    if not cells:
        return None
    share = lambda pred: round(sum(1 for c in cells if pred(c)) / len(cells), 2)      # noqa: E731

    def plain_size(c: str) -> bool:
        v = parse_number(c)
        return "gb" in label_norm.split() and v is not None and 0.5 <= v <= 65536

    tests = (("subnet", lambda c: bool(_CIDR.match(c)) or (norm_ip(c) is not None and c.startswith("255."))),
             ("ip", lambda c: norm_ip(c) is not None),
             ("size", lambda c: (bool(_UNIT.match(c)) and size_gb(c) is not None) or plain_size(c)),
             ("env", lambda c: norm_text(c) in _ENV),
             ("os", lambda c: any(k in norm_text(c) for k in _OS)))
    for field, pred in tests:
        s = share(pred)
        if s < 0.8:
            continue
        if field == "size":
            field = "ram_gb" if any(k in label_norm for k in _RAM) else "disk_gb" if any(k in label_norm for k in _DISK) else None
            if field is None:
                return None                         # a size, but RAM or disk cannot be told: no suggestion
        return field, s
    return None


def similar(label_norm: str, known: Dict[str, str]) -> Optional[Tuple[str, float]]:
    best = max(((difflib.SequenceMatcher(None, label_norm, k).ratio(), f) for k, f in known.items() if f != "ignore"), default=None)
    return (best[1], round(best[0], 2)) if best and best[0] >= SIMILAR else None


def _cells(tables: List[Dict[str, Any]], label_norm: str) -> Tuple[str, List[str]]:
    """(the label as written, the non-empty cells under it) in the first table that has the label."""
    text, out = "", []
    for t in tables:
        if t["orientation"] == "horizontal":
            for i, h in enumerate(t["head"]):
                if norm(h) == label_norm:
                    text = text or h
                    out += [r[i] for r in t["rows"] if i < len(r) and r[i].strip()]
        else:
            for r in t["rows"]:
                if len(r) >= 2 and norm(r[0]) == label_norm and r[1].strip():
                    text, out = text or r[0], out + [r[-1]]
    return text, out


class _Reader:
    """Reads request bodies once per run, with the approved labels of the request's template."""

    def __init__(self, db: Session):
        from .process import labels
        self.db, self._labels, self._map, self._grids = db, labels, {}, {}

    def cells(self, req_id: int, label_norm: str) -> Tuple[str, List[str], Optional[ItsmRequest]]:
        req = self.db.get(ItsmRequest, req_id)
        if req is None or not req.description:
            return "", [], req
        lm = self._map.get(req.template or "")
        if lm is None:
            lm = self._map[req.template or ""] = self._labels(self.db, req.template)
        tables = self._grids.get(req.id)
        if tables is None:
            tables = self._grids[req.id] = grid(req.description, lm)
        text, cells = _cells(tables, label_norm)
        return text, cells, req


def _example(req: ItsmRequest, cells: List[str]) -> Dict[str, Any]:
    return {"requestId": req.id, "reqId": req.req_id, "values": [c[:60] for c in cells[:3]]}


def _desired(db: Session, mapped: Set[str], rejected: Set[Tuple[str, str]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """{(label_norm, field): proposal fields} wanted now."""
    reader = _Reader(db)
    want: Dict[Tuple[str, str], Dict[str, Any]] = {}
    ev: Dict[Tuple[str, str], Dict[str, Any]] = defaultdict(lambda: {"yes": set(), "no": 0})
    for rid, label, field, agrees in db.query(ItsmLabelEvidence.request_id, ItsmLabelEvidence.label_norm, ItsmLabelEvidence.field,
                                              ItsmLabelEvidence.agrees).filter(ItsmLabelEvidence.template == ""):
        e = ev[(label, field)]
        if agrees:
            e["yes"].add(rid)
        else:
            e["no"] += 1
    learned: Set[str] = set()
    for (label, field), e in sorted(ev.items()):
        if label in mapped or (label, field) in rejected or e["no"] or len(e["yes"]) < MIN_REQUESTS:
            continue
        text, examples = "", []
        for rid in sorted(e["yes"])[:MIN_REQUESTS]:
            t, cells, req = reader.cells(rid, label)
            text = text or t
            if req is not None:
                examples.append(_example(req, cells))
        want[(label, field)] = {"label": text or label, "reason": "learned", "score": float(len(e["yes"])), "requests": len(e["yes"]),
                                "examples": examples}
        learned.add(label)
    # unknown labels of recent requests
    since = dt.datetime.utcnow() - dt.timedelta(days=WINDOW_DAYS)
    by_label: Dict[str, List[int]] = defaultdict(list)
    for rid, unknown in (db.query(ItsmRequest.id, ItsmRequest.unknown_labels)
                         .filter(ItsmRequest.unknown_labels.isnot(None), ItsmRequest.unknown_labels != "[]",
                                 func.coalesce(ItsmRequest.created_at, ItsmRequest.fetched_at) >= since).order_by(ItsmRequest.id.desc())):
        for label in {norm(x) for x in json.loads(unknown or "[]")}:
            if label and label not in mapped and label not in learned:
                by_label[label].append(rid)
    known = {**DEFAULT_LABELS, **{r.label_norm: r.field for r in db.query(ItsmLabelMap).filter(ItsmLabelMap.status == "approved")}}
    for label, rids in sorted(by_label.items(), key=lambda x: -len(x[1]))[:MAX_LABELS]:
        text, cells, examples = "", [], []
        for rid in rids[:SAMPLE_REQUESTS]:
            t, c, req = reader.cells(rid, label)
            text = text or t
            cells += c
            if c and len(examples) < 3 and req is not None:
                examples.append(_example(req, c))
        found: Dict[str, Tuple[str, float]] = {}
        typed = classify(label, cells)
        if typed:
            found[typed[0]] = ("value_type", typed[1])
        sim = similar(label, known)
        if sim:
            found[sim[0]] = ("similar", sim[1])         # same field from both: the name is the stronger reason
        for field, (reason, score) in found.items():
            if (label, field) in rejected:
                continue
            want[(label, field)] = {"label": text or label, "reason": reason, "score": score, "requests": len(rids), "examples": examples}
    return want


def refresh(db: Session) -> Dict[str, int]:
    """Bring the pending proposals in line with the evidence and the unknown labels; decided ones are left alone. Commits."""
    existing = {(p.label_norm, p.template, p.field): p for p in db.query(ItsmLabelProposal)}
    mapped = {r[0] for r in db.query(ItsmLabelMap.label_norm)}
    rejected = {(p.label_norm, p.field) for p in existing.values() if p.status in ("rejected", "ignored")}
    want = _desired(db, mapped, rejected)
    added = changed = removed = 0
    for (label, field), d in want.items():
        p = existing.get((label, "", field))
        if p is None:
            db.add(ItsmLabelProposal(label_norm=label, label=d["label"][:255], field=field, status="pending", reason=d["reason"],
                                     score=d["score"], requests=d["requests"], examples=json.dumps(d["examples"], ensure_ascii=False)))
            added += 1
        elif p.status == "pending":
            p.label, p.reason, p.score, p.requests = d["label"][:255], d["reason"], d["score"], d["requests"]
            p.examples = json.dumps(d["examples"], ensure_ascii=False)
            changed += 1
    for (label, template, field), p in existing.items():
        if p.status == "pending" and (label, field) not in want:
            db.delete(p)
            removed += 1
    db.commit()
    return {"added": added, "updated": changed, "removed": removed}
