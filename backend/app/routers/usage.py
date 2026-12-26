"""Page-flow counter (K1d): one row per (Vietnam day, from page, to page, how); no user, no IP, no typed text."""
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import PAGE_VIA, PageFlow, User
from ..security import get_current_user
from ..timeutil import to_vn_date

router = APIRouter(prefix="/api/usage", tags=["usage"])
# routes.js sits next to the app in /frontend (repo root locally, /frontend in the image)
_ROUTES = Path(__file__).resolve().parents[3] / "frontend" / "js" / "routes.js"


class NavIn(BaseModel):
    from_: str = Field("", alias="from")     # '' = no previous page
    to: str
    via: str


@lru_cache(maxsize=1)
def page_ids() -> frozenset:
    src = _ROUTES.read_text(encoding="utf-8")
    src = src[src.index("const PAGES = ["):src.index("const MENU = [")]
    return frozenset(re.findall(r"^\s{4}\{ id: '([a-z0-9-]+)'", src, re.M))


@router.post("/nav", status_code=204, summary="Ghi một lượt chuyển trang")
def nav(body: NavIn, db: Session = Depends(get_db, scope="function"), _: User = Depends(get_current_user)) -> Response:
    ids = page_ids()
    if body.to not in ids or (body.from_ and body.from_ not in ids) or body.via not in PAGE_VIA:
        raise HTTPException(400, "Trang hoặc cách đến không hợp lệ.")
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    stmt = insert(PageFlow).values(day=to_vn_date(dt.datetime.utcnow()), from_page=body.from_, to_page=body.to, via=body.via, views=1)
    db.execute(stmt.on_conflict_do_update(index_elements=["day", "from_page", "to_page", "via"], set_={"views": PageFlow.views + 1}))
    db.commit()
    return Response(status_code=204)
