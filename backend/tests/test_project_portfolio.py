"""Danh mục dự án (Excel): cùng số với danh sách `/renovations`, một dòng mỗi dự án (P-07a)."""
import datetime as dt
import io

from openpyxl import load_workbook

from app.database import SessionLocal
from app.spend.fiscal import today_vn
from app.spend.models import ProjectMilestone, RenovationCost, RenovationProject

from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)

U = "/api/spend/renovations"


def _mk(c, kind="it", **kw):
    body = {"kind": kind, "name": "Dự án", "year": 2026, **({"floor": "FL6"} if kind == "renovation" else {}), **kw}
    r = c.post(U, json=body)
    assert r.status_code == 200, r.text
    return r.json()["code"]


def _set(code, **kw):
    db = SessionLocal()
    p = db.query(RenovationProject).filter_by(code=code).one()
    for k, v in kw.items():
        setattr(p, k, v)
    db.commit()
    db.close()


def _cost(c, code, kind, amount):
    gid = c.get("/api/spend/renovation-groups").json()["cabling"][0]["id"]
    db = SessionLocal()
    pid = db.query(RenovationProject.id).filter_by(code=code).scalar()
    db.add(RenovationCost(project_id=pid, group_id=gid, kind=kind, amount=amount, source="manual", updated_by="t"))
    db.commit()
    db.close()


def _sheet(r):
    return list(load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True))


def test_main_matches_list_and_xlsx_rows(admin, editor):
    a = _mk(editor, name="=1+1", manualEstimate=100, manualAwarded=80, manualActual=60)            # IT open -> awarded
    b = _mk(editor, name="IT chốt", manualEstimate=100, manualAwarded=80, manualActual=60)         # IT closed -> actual
    _set(b, status="closed")
    c = _mk(editor, "renovation", floor="FL7")                                                     # renovation open, actual
    _cost(editor, c, "estimate", 500)
    _cost(editor, c, "actual", 400)
    d = _mk(editor, "renovation", floor="FL8", year=2025, name="Cũ")                               # renovation closed, estimate only
    _cost(editor, d, "estimate", 300)
    _set(d, status="closed", is_historical=True)
    lst = {p["code"]: p for p in editor.get(U).json()}
    assert (lst[a]["main"], lst[a]["mainKind"]) == (80, "awarded")
    assert (lst[b]["main"], lst[b]["mainKind"]) == (60, "actual")
    assert (lst[c]["main"], lst[c]["mainKind"]) == (400, None) and lst[c]["total"] == 400
    assert lst[d]["main"] is None and lst[d]["total"] is None       # history compares thực chi / báo giá trúng only (PREFERENCE_HISTORY): estimate alone gives no value
    db = SessionLocal()
    pid = db.query(RenovationProject.id).filter_by(code=a).scalar()
    db.add(ProjectMilestone(project_id=pid, phase="init", name="Họp", due_date=today_vn() - dt.timedelta(days=3), created_by="t"))
    db.commit()
    db.close()

    r = editor.get(f"{U}/portfolio.xlsx")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    rows = _sheet(r)
    hi = next(i for i, x in enumerate(rows) if x[0] == "Mã")
    head, body = rows[hi], {x[0]: x for x in rows[hi + 1:] if x[0]}
    assert head[7] == "Giá trị chính (đ)" and len(body) == 4
    for code, p in lst.items():
        assert body[code][7] == p["main"]
    cell = next(c for row in load_workbook(io.BytesIO(r.content)).active.iter_rows() for c in row if c.value is not None and "1+1" in str(c.value))
    assert cell.data_type != "f" and "1+1" in cell.value                       # formula-safe: stored as text
    assert body[a][8] == "Báo giá trúng" and body[a][11] == 1 and body[a][9] == "Họp"
    assert body[b][11] == "—"                                       # closed: no overdue count
    assert body[d][9] == "—" and body[d][11] == "—" and body[d][12] == "—"   # historical


def test_filters_and_permissions(admin, editor, app_):
    _mk(editor)
    assert editor.get(f"{U}/portfolio.xlsx?state=bad").status_code == 422
    assert editor.get(f"{U}/portfolio.xlsx?kind=x").status_code == 422
    rows = _sheet(editor.get(f"{U}/portfolio.xlsx?state=closed"))
    assert not [x for x in rows if x[0] and str(x[0]).startswith(("DAIT-", "CTVP-"))]       # the only project is open
    assert [x for x in _sheet(editor.get(f"{U}/portfolio.xlsx?state=open")) if x[0] and str(x[0]).startswith("DAIT-")]
    assert _login(app_, "nobody1").get(f"{U}/portfolio.xlsx").status_code == 403
