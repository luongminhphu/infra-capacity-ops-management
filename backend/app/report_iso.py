"""PDF "Báo cáo kỳ ISO 27001" for the management review (clause 9.3): what is missing, what is late, what needs a decision.
Every figure comes from the function its page uses; ICO shows evidence and gaps, it never says the standard is met."""
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from .pdf_kit import data_table as _table, esc, html_to_pdf_bytes, more_note, now_str, report_page, short_date, stat_tiles_html, vn as _vn
from .shared.text import login_name

MAX_ROWS = 20
_SELF_NOTE = "<p>Đóng trong kỳ do người khắc phục tự kiểm tra, lúc đóng chưa có người kiểm tra độc lập:</p>"


def build(db: Session, period: str, user: str) -> Dict[str, Any]:
    """The reader holds "Kiểm toán": like the evidence pack, the report shows the whole ISO page (D11)."""
    from .evidence import service as evidence
    from .evidence.controls import lacks_review, security_incidents
    from .iso import actions, documents, schedule
    from .spend.fiscal import today_vn
    today = today_vn()
    c = evidence.Ctx(db, period, user, today)
    view = evidence.compute(c)
    acts = actions.rows(db, today, with_log=False)
    sec = [{"id": i.id, "title": i.title, "closed": i.status == "resolved", "rootCause": i.root_cause, "lessons": i.lessons, "blank": lacks_review(i)} for i in security_incidents(c)]
    out = {"label": view["label"], "from": view["from"], "to": view["to"], "today": today.isoformat(), "counts": view["counts"],
           "gaps": [r for r in view["rows"] if r["state"] in ("gap", "error")],
           "open": [a for a in acts if a["status"] in ("open", "done")],
           "closed": [a for a in acts if c.in_period(a["verifiedOn"])],
           "selfClosed": [a for a in acts if c.in_period(a["selfCheckedOn"]) and not c.in_period(a["verifiedOn"])],
           "alone": sum(a["status"] == "self" for a in acts),
           "opened": sum(c.in_period(a["openedOn"]) for a in acts),
           "documents": documents.due(db, today, -1),
           "tasks": [t for t in schedule.listing(db, today, lambda area: True)["tasks"] if t["active"] and t["late"]], "security": sec}
    for r in (*out["open"], *out["closed"], *out["selfClosed"], *out["documents"], *out["tasks"]):
        r["owner"] = login_name(r["owner"])
    out["decisions"] = _decisions(out)
    return out


def _decisions(d: Dict[str, Any]) -> List[List[str]]:
    """[what, proposal]: only what a manager can settle, from the figures of this report."""
    late = [a for a in d["open"] if a["daysLeft"] is not None and a["daysLeft"] < 0]
    blank = [i for i in d["security"] if i["blank"]]
    uncovered = len(d["gaps"]) and not d["open"]
    return [r for r in (
        late and [f"{len(late)} điểm khắc phục quá hạn, lâu nhất là {late[0]['code']} {late[0]['title']}", "Chốt lại hạn hoặc giao thêm người"],
        d["documents"] and [f"{len(d['documents'])} tài liệu quá hạn rà soát", "Giao người phụ trách rà soát, chốt ngày duyệt lại"],
        d["tasks"] and [f"{len(d['tasks'])} việc định kỳ quá hạn", "Xếp lịch làm trong kỳ tới, hoặc đổi chu kỳ"],
        blank and [f"{len(blank)} sự cố an toàn thông tin chưa có nguyên nhân gốc hoặc bài học", "Giao người xử lý sự cố bổ sung"],
        d["alone"] and [f"{d['alone']} điểm khắc phục đã đóng (mọi kỳ) chỉ do người khắc phục tự kiểm tra", "Cử người khác kiểm tra lại, hoặc chấp nhận tự kiểm tra"],
        uncovered and [f"{len(d['gaps'])} biện pháp còn thiếu bằng chứng, không có điểm khắc phục nào đang mở", "Chọn biện pháp cần khắc phục và giao người"]) if r]


def _list(head, rows, num=(), empty="Không có.") -> str:
    return _table(head, rows[:MAX_ROWS], num) + more_note(len(rows), MAX_ROWS, "xem trên ICO") if rows else f'<div class="small-note">{empty}</div>'


def _late(n) -> str:
    return "có phần chưa làm lần nào" if n is None or n >= 0 else f"quá {_vn(-n)} ngày"


def render_html(d: Dict[str, Any], username: str) -> str:
    n = d["counts"]
    seen = n["have"] + n["gap"] + n["error"]
    tiles = stat_tiles_html([{"label": "Biện pháp có bằng chứng", "value": f"{_vn(n['have'])} / {_vn(seen)}"}, {"label": "Điểm khắc phục chưa đóng", "value": _vn(len(d["open"]))},
                             {"label": "Tài liệu quá hạn rà soát", "value": _vn(len(d["documents"]))}, {"label": "Việc định kỳ quá hạn", "value": _vn(len(d["tasks"]))}])
    due = lambda a: esc(short_date(a["dueOn"])) + (f", {_late(a['daysLeft'])}" if (a["daysLeft"] or 0) < 0 else "")  # noqa: E731
    parts = [
        ("Việc cần quyết định", _list(["Vấn đề", "Đề nghị", "Quyết định, hạn"], [[esc(a), esc(b), '<div style="width:40mm;height:8mm"></div>'] for a, b in d["decisions"]],
                                      empty="Không có việc nào cần lãnh đạo quyết định theo số liệu của ICO.")),
        ("Biện pháp còn thiếu bằng chứng", _list(["Biện pháp", "Nội dung", "Còn thiếu"], [[f"<b>{esc(r['code'])}</b>", esc(r["title"]) + (" <i>(hiện trạng)</i>" if r["basis"] == "snapshot" else ""), esc(r["error"] or r["missing"])] for r in d["gaps"]])),
        ("Khắc phục", f"<p>Trong kỳ ghi mới {_vn(d['opened'])} điểm, {_vn(len(d['closed']))} điểm đóng sau khi người khác kiểm tra, {_vn(len(d['selfClosed']))} điểm đóng do người khắc phục tự kiểm tra. Đang chưa đóng:</p>"
         + _list(["Mã", "Điểm", "Phụ trách", "Hạn", "Trạng thái"], [[esc(a["code"]), esc(a["title"]), esc(a["owner"] or "—"), due(a), esc(a["statusLabel"])] for a in d["open"]])
         + (_SELF_NOTE + _list(["Mã", "Điểm", "Người khắc phục", "Ngày tự kiểm tra", "Kiểm tra độc lập"],
                               [[esc(a["code"]), esc(a["title"]), esc(a["doneBy"] or "—"), esc(short_date(a["selfCheckedOn"])), esc(short_date(a["verifiedOn"])) if a["verifiedOn"] else "Chưa có"]
                                for a in d["selfClosed"]]) if d["selfClosed"] else "")),
        ("Sự cố an toàn thông tin trong kỳ", _list(["Số", "Sự cố", "Nguyên nhân gốc", "Bài học"],
                                                   [[f"#{i['id']}", esc(i["title"]) + ("" if i["closed"] else " (chưa đóng)"), esc(i["rootCause"] or "Chưa ghi"), esc(i["lessons"] or "Chưa ghi")] for i in d["security"]],
                                                   empty="Không có sự cố nào được đánh dấu là sự cố an toàn thông tin.")),
        ("Tài liệu quá hạn rà soát", _list(["Tài liệu", "Phiên bản", "Phụ trách", "Hạn"],
                                          [[esc(x["name"]), esc(x["version"]), esc(x["owner"] or "—"), f"{esc(short_date(x['reviewOn']))}, {_late(x['daysLeft'])}"] for x in d["documents"]])),
        ("Việc định kỳ quá hạn", _list(["Việc", "Chu kỳ", "Lần gần nhất", "Tình trạng"],
                                       [[esc(t["title"]), esc(t["cycle"]), esc(short_date(t["lastOn"])) if t["lastOn"] else "Chưa có", _late(t["daysLeft"]) + (f". {esc(t['detail'])}" if t["detail"] else "")]
                                        for t in d["tasks"]]))]
    body = f"""<div class="section"><div class="stat-row">{tiles}</div><p class="small-note">Sự cố và biện pháp dựa trên việc làm trong kỳ thì tính theo kỳ; biện pháp ghi “hiện trạng”, khắc phục, tài liệu và việc định kỳ lấy số ngày {esc(short_date(d['today']))}.
      ICO chỉ cho thấy bằng chứng và chỗ thiếu; kết luận phù hợp tiêu chuẩn là của đánh giá viên. {_vn(n['out'])} biện pháp làm ngoài ICO không tính ở đây.</p></div>""" + "".join(
        f'<div class="section"><div class="section-title">{i}. {t}</div>{h}</div>' for i, (t, h) in enumerate(parts, 1))
    return report_page("iso-period", f"Báo cáo kỳ ISO 27001 — {esc(d['label'])}",
                       f"<span>Kỳ: <b>{esc(short_date(d['from']))} → {esc(short_date(d['to']))}</b></span><span>Người lập: <b>{esc(username)}</b></span>", body, now_str())


def build_pdf(d: Dict[str, Any], username: str) -> bytes:
    return html_to_pdf_bytes(render_html(d, username))
