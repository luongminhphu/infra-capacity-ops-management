"""Draft e-mail asking management to decide on the Data Center devices past the age limit: assessment, recommendation, device
list, ISO/IEC 27001:2022 references. Input = dc_assets.aged_report(opex_detail=False), the same dict as the attached PDF and
Excel, so no Opex contract code can reach the reader. The draft is an .eml file (X-Unsent); nothing is sent from here.
The grouping is dc_assets.recommend()["action"]: "must" also covers devices whose warranty is only unknown, so asking to
replace every "must" would be wrong."""
import datetime as dt
import html
from typing import Any, Dict, List, Sequence, Tuple

from . import excel_dc_aged, report_dc_aged
from .dc_assets import HW_STATE_TEXT, age_text
from .owners.mail_drafts import build_eml
from .owners.service import norm_email
from .pdf_kit import short_date, vn
from .shared import mailer
from .shared.filetype import XLSX

MAX_ROWS = 30                       # device rows in the body; the attached Excel has all of them
MAX_TO, MAX_CC, MAX_HEADER = 10, 20, 1000
TEXT_LIMITS = {"name": ("Kính gửi", 120), "budget": ("Kinh phí dự kiến", 200), "note": ("Ghi chú", 2000)}
# action → (label, what management is asked for); this order is the order in the mail
ACTIONS = {
    "replace": ("Thay thế", "Phê duyệt chủ trương thay thế và đưa vào kế hoạch ngân sách."),
    "decide": ("Quyết định lại", "Đã quá hạn xem lại quyết định dùng tiếp: chọn thay thế hoặc gia hạn dùng."),
    "verify": ("Xác minh bảo hành", "Đội Hạ tầng đối chiếu hợp đồng bảo hành; kết quả và đề xuất cho từng thiết bị sẽ trình bổ sung."),
    "warranty": ("Mua / gia hạn bảo hành", "Phê duyệt mua hoặc gia hạn bảo hành phần cứng cho thời gian dùng tiếp."),
    "plan": ("Lên kế hoạch thay thế", "Đồng ý lập kế hoạch thay thế."),
    "keep": ("Dùng tiếp", "Xác nhận tiếp tục sử dụng và chấp nhận rủi ro còn lại."),
}
ISO = ("6.1.3 Xử lý rủi ro an toàn thông tin: phương án xử lý và rủi ro còn lại được người chịu trách nhiệm rủi ro chấp thuận.",
       "A.5.9 Kiểm kê thông tin và tài sản liên quan: danh sách thiết bị, tuổi và nghiệp vụ sử dụng.",
       "A.7.13 Bảo trì thiết bị: tình trạng bảo hành phần cứng.",
       "A.7.14 Loại bỏ hoặc tái sử dụng thiết bị an toàn: xoá dữ liệu trước khi thanh lý hoặc luân chuyển.",
       "A.8.8 Quản lý lỗ hổng kỹ thuật: hạn license / firmware theo hợp đồng đã ghép.")
ATTACHED = ("Đính kèm: báo cáo PDF và danh sách Excel. Báo cáo PDF xếp thiết bị theo mức ưu tiên (Bắt buộc, Nên có, Xem lại khi đến hạn); "
            "email này gom theo nội dung xin ý kiến.")


def clean(data: Dict[str, Any], today: dt.date) -> Dict[str, Any]:
    """Validated form values; ValueError (owners.service.Invalid included) carries the Vietnamese message."""
    def emails(key: str, label: str, limit: int) -> List[str]:
        raw = data.get(key) or []
        if not isinstance(raw, list) or len(raw) > limit:
            raise ValueError(f"{label}: tối đa {limit} địa chỉ.")
        out = list(dict.fromkeys(filter(None, (norm_email(v, label) for v in raw))))
        if len(", ".join(out)) > MAX_HEADER:        # the header is cut at this length: never cut an address
            raise ValueError(f"{label}: danh sách địa chỉ quá dài.")
        return out

    opts: Dict[str, Any] = {"to": emails("to", "Người nhận", MAX_TO), "cc": emails("cc", "CC", MAX_CC), "due": None}
    opts["cc"] = [a for a in opts["cc"] if a not in opts["to"]]
    for key, (label, limit) in TEXT_LIMITS.items():
        v = data.get(key) or ""
        if not isinstance(v, str) or len(v.strip()) > limit:
            raise ValueError(f"{label}: tối đa {vn(limit)} ký tự.")
        opts[key] = v.strip()
    if data.get("due"):
        try:
            opts["due"] = dt.date.fromisoformat(str(data["due"]))
        except ValueError:
            raise ValueError("Hạn xin ý kiến phải có dạng yyyy-mm-dd.") from None
        if opts["due"] < today:
            raise ValueError("Hạn xin ý kiến đã qua.")
    return opts


def _qty(rows: Sequence[Dict[str, Any]]) -> int:
    return sum(x["qty"] or 1 for x in rows)


def _table(head: Sequence[str], rows: Sequence[Sequence[Any]], num: Sequence[int] = (), nowrap: Sequence[int] = ()) -> str:
    def cell(tag: str, i: int, v: Any, extra: str = "") -> str:
        style = f"padding:6px 9px;border:1px solid #D5DCE6;vertical-align:top;text-align:{'right' if i in num else 'left'}{extra}"
        return f"<{tag} style='{style}'>{html.escape(str(v)).replace(chr(10), '<br>')}</{tag}>"
    out = "".join(cell("th", i, h, ";background:#0B2D5C;color:#FFFFFF") for i, h in enumerate(head))
    body = "".join("<tr>" + "".join(cell("td", i, v, ";white-space:nowrap" if i in nowrap else "") for i, v in enumerate(r)) + "</tr>" for r in rows)
    return f"<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:13px;margin:0 0 14px'><tr>{out}</tr>{body}</table>"


def _facts(d: Dict[str, Any]) -> List[str]:
    """Current state, each sentence limited to what ICO knows: "no contract linked" is unknown, not "out of warranty"."""
    items = d["items"]
    hw = {s: _qty([x for x in items if x["hw"]["state"] == s]) for s in HW_STATE_TEXT}
    dell = _qty([x for x in items if x["hw"]["state"] != "active" and (x["dellEnd"] or "") >= d["today"]])
    expired = _qty([x for x in items if x["hw"]["state"] == "expired" and (x["dellEnd"] or "") < d["today"]])
    lic = _qty([x for x in items if x["license"]["state"] == "expired"])
    return [t for n, t in (
        (1, f"Thiết bị lâu nhất đã dùng {age_text(d['kpis']['oldestMonths'])}."),
        (expired, f"{vn(expired)} thiết bị đã hết hợp đồng bảo hành phần cứng: khi hỏng không còn cam kết linh kiện và thời gian xử lý theo hợp đồng."),
        (hw["none"], f"{vn(hw['none'])} thiết bị chưa ghép hợp đồng bảo hành trên ICO nên chưa rõ còn bảo hành hay không."),
        (hw["planned"], f"{vn(hw['planned'])} thiết bị có hợp đồng bảo hành nhưng chưa đến ngày bắt đầu."),
        (dell, f"{vn(dell)} thiết bị không có hợp đồng còn hiệu lực trên ICO nhưng Dell vẫn ghi nhận còn bảo hành (theo OpenManage Enterprise)."),
        (lic, f"{vn(lic)} thiết bị đã hết hạn license / firmware, có thể không còn nhận bản vá bảo mật."),
        (d["unknown"], f"{vn(d['unknown'])} thiết bị thiếu ngày đưa vào sử dụng nên chưa tính được tuổi và không có trong danh sách."),
    ) if n]


def render(d: Dict[str, Any], opts: Dict[str, Any], sender: str) -> Tuple[str, str, str]:
    """(subject, text, html). The number next to "thay thế" is only the devices proposed for replacement."""
    items, limit, who = d["items"], age_text(d["limitMonths"]), opts["name"] or "Ban lãnh đạo"
    by = {a: [x for x in items if x["recommend"]["action"] == a] for a in ACTIONS}
    total, n = vn(d["kpis"]["devices"]), _qty(by["replace"])
    today = short_date(d["today"])
    subject = mailer.header(f"[Trình duyệt] Rà soát {total} thiết bị Data Center dùng từ {limit}{f', đề xuất thay thế {vn(n)}' if n else ''} — số liệu {today}", 255)
    due = f" trước ngày {opts['due'].strftime('%d/%m/%Y')}" if opts["due"] else ""
    intro = (f"Đội Hạ tầng kính trình kết quả rà soát thiết bị Data Center đã sử dụng từ {limit}. Tính đến {today} có {total} thiết bị, "
             f"{f'trong đó {vn(n)} thiết bị đề xuất thay thế' if n else 'chưa có thiết bị nào đề xuất thay thế ngay'}. Đề nghị {who} cho ý kiến{due}.")
    cat_head = ("Nhóm thiết bị", "Số lượng", "Hết hợp đồng bảo hành", "Chưa ghép hợp đồng", "Lâu nhất")
    cats = [(c["label"], vn(c["devices"]),
             *(vn(_qty([x for x in items if x["category"] == c["category"] and x["hw"]["state"] == s])) for s in ("expired", "none")),
             age_text(c["oldestMonths"])) for c in d["byCategory"]]
    ask_head = ("Đề xuất", "Số lượng", "Nội dung xin ý kiến")
    asks = [(ACTIONS[a][0], vn(_qty(rows)), ACTIONS[a][1]) for a, rows in by.items() if rows]
    after = [f"Kinh phí dự kiến: {opts['budget']}"] if opts["budget"] else []
    if by["replace"] or by["plan"]:
        after.append("Thiết bị thay ra sẽ được xoá dữ liệu và lập biên bản trước khi thanh lý hoặc luân chuyển.")
    if opts["note"]:
        after.append(opts["note"])
    rows = [x for a in ACTIONS for x in sorted(by[a], key=lambda x: -x["ageMonths"])]
    dev_head = ("#", "Thiết bị", "Loại · Model · SN", "Nghiệp vụ", "Đưa vào dùng, tuổi", "Bảo hành phần cứng", "Đề xuất")
    devs = [(i, (x["deviceId"] or "—") + (f" × {vn(x['qty'])}" if (x["qty"] or 1) > 1 else ""),
             " · ".join(filter(None, [x["categoryLabel"], " ".join(filter(None, [x["brand"], x["model"]])), x["serial"]])),
             x["business"] or "—", f"{short_date(x['acquiredOn'])}\n{x['ageText']}",
             HW_STATE_TEXT[x["hw"]["state"]] + (f"\n{short_date(x['hw']['endDate'])}" if x["hw"]["endDate"] else ""),
             ACTIONS[x["recommend"]["action"]][0]) for i, x in enumerate(rows[:MAX_ROWS], 1)]
    more = f"Danh sách trên có {MAX_ROWS}/{vn(len(rows))} dòng; danh sách đầy đủ trong file Excel đính kèm." if len(rows) > MAX_ROWS else ""

    # One outline, two renderings: ("p" | "h", text) · ("ul", lines) · ("t", head, rows, numeric columns, nowrap columns)
    doc = [("p", f"Kính gửi {who},"), ("p", intro),
           ("h", "1. Đánh giá hiện trạng"), ("t", cat_head, cats, (1, 2, 3), ()), ("ul", _facts(d)),
           ("h", "2. Đề xuất và nội dung xin phê duyệt"), ("t", ask_head, asks, (1,), (0,)), ("ul", after),
           ("h", "3. Danh sách thiết bị"), ("t", dev_head, devs, (0,), (1, 4, 5)), ("p", more),
           ("h", "4. Tham chiếu ISO/IEC 27001:2022"), ("p", "Nội dung rà soát này liên quan đến các mục sau của tiêu chuẩn:"), ("ul", ISO),
           ("p", ATTACHED), ("p", f"Trân trọng,\n{sender}")]
    text, body = [], []
    for kind, first, *rest in (b for b in doc if b[1]):
        if kind == "t":
            text.append("\n".join(" | ".join(str(v).replace("\n", " · ") for v in r) for r in (first, *rest[0])))
            body.append(_table(first, *rest))
        elif kind == "ul":
            text.append("\n".join(f"- {t}" for t in first))
            lis = "".join(f"<li style='margin:0 0 4px'>{html.escape(t).replace(chr(10), '<br>')}</li>" for t in first)
            body.append(f"<ul style='margin:0 0 12px;padding-left:20px'>{lis}</ul>")
        else:
            style = "margin:18px 0 8px;font-size:15px;font-weight:bold;color:#0B2D5C" if kind == "h" else "margin:0 0 12px"
            text.append(first)
            body.append(f"<p style='{style}'>{html.escape(first).replace(chr(10), '<br>')}</p>")
    return subject, "\n\n".join(text), ("<div style='font-family:Arial,sans-serif;font-size:14px;color:#1F2A37;line-height:1.5'>"
                                        + "".join(body) + "</div>")


def eml(d: Dict[str, Any], opts: Dict[str, Any], sender: str) -> bytes:
    """No From header: the mail client uses the account of whoever opens the draft."""
    subject, text, body = render(d, opts, sender)
    name = "Thiet_bi_DC_tren_5_nam_" + d["today"].replace("-", "")
    return build_eml(", ".join(opts["to"]), opts["cc"], subject, text, body, None, [
        (report_dc_aged.build_pdf(d, sender), "application", "pdf", name + ".pdf"),
        (excel_dc_aged.build_xlsx(d), *XLSX.split("/"), name + ".xlsx")])
