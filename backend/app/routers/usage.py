"""Page-open counter (K1c): one row per (Vietnam day, page id); no user and no IP are stored."""
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import PageView, User
from ..security import get_current_user
from ..timeutil import to_vn_date

router = APIRouter(prefix="/api/usage", tags=["usage"])
# routes.js sits next to the app in /frontend (repo root locally, /frontend in the image)
_ROUTES = Path(__file__).resolve().parents[3] / "frontend" / "js" / "routes.js"


class PageViewIn(BaseModel):
    page: str


@lru_cache(maxsize=1)
def page_ids() -> frozenset:
    src = _ROUTES.read_text(encoding="utf-8")
    src = src[src.index("const PAGES = ["):src.index("const MENU = [")]
    return frozenset(re.findall(r"^\s{4}\{ id: '([a-z0-9-]+)'", src, re.M))


@router.post("/page-view", status_code=204, summary="Ghi một lượt mở trang")
def page_view(body: PageViewIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> Response:
    if body.page not in page_ids():
        raise HTTPException(400, "Mã trang không hợp lệ.")
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    stmt = insert(PageView).values(day=to_vn_date(dt.datetime.utcnow()), page=body.page, views=1)
    db.execute(stmt.on_conflict_do_update(index_elements=["day", "page"], set_={"views": PageView.views + 1}))
    db.commit()
    return Response(status_code=204)
