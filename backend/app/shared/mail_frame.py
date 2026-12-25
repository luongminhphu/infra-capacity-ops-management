"""The common look of every e-mail ICO writes: logo + kind, title, content, classification + why the reader got it. Tables and inline styles only
(Outlook desktop), 640 px wide, no horizontal scroll on a phone.

Every helper escapes what it is given; markup must be wrapped in `Html`, which only the helpers here do. Links are built from PUBLIC_URL, never from data.
The body carries `LOGO` (the word ICO); `mailer.build_message` / `mail_drafts.build_eml` swap it for the logo of Cài đặt → Thương hiệu while building the message,
so a stored or previewed body needs no picture and a broken logo never stops a mail."""
import html
import re
from email.message import EmailMessage
from typing import Any, Iterable, List, Optional, Sequence

from .levels import LEVEL_TEXT
from .logo import logo_png

INK, MUTED, NAVY, BLUE, LINE, SOFT = "#0B2D5C", "#465F83", "#074B9B", "#165AB8", "#CED5DE", "#EDF1F5"      # COLORS of report_pdf.py
LEVEL = {"crit": ("⊗", "#FFFFFF", "#B82E37"), "bad": ("▲", INK, "#F6E6E7"), "warn": ("◆", INK, "#FFF3B8"), "ok": ("✓", INK, "#E4F4E7")}
CID = "ico-logo"
LOGO = f'<b style="font-size:18px;color:{NAVY}">ICO</b>'
STACK_FROM = 3                       # a table with more columns than this is stacked on a phone
PHONE = ("@media (max-width:520px){.s,.s tbody,.s tr,.s td{display:block!important}.s .h{display:none!important}.s .l{display:inline!important}"
         f".s tr{{padding:8px 0;border-bottom:1px solid {LINE}}}.s td{{border:0!important;padding:2px 0!important;text-align:left!important;white-space:normal!important}}}}")
_PERCENT = re.compile(r"(\d) %")


class Html(str):
    """Markup made by this module: not escaped again."""


def esc(v: Any) -> Html:
    """Text → HTML: escaped, line breaks kept, "96 %" never split over two lines."""
    if isinstance(v, Html):
        return v
    return Html(_PERCENT.sub("\\1\u00a0%", html.escape("" if v is None else str(v))).replace("\n", "<br>"))


def join(*parts: Any) -> Html:
    return Html("".join(esc(p) for p in parts))


def b(v: Any) -> Html:
    return Html(f"<b>{esc(v)}</b>")


def small(v: Any) -> Html:
    return Html(f'<span style="color:{MUTED};font-size:12px">{esc(v)}</span>')


def p(*parts: Any) -> Html:
    return Html(f'<p style="margin:0 0 14px">{join(*parts)}</p>')


def h2(v: Any) -> Html:
    return Html(f'<h2 style="margin:20px 0 8px;font-size:15px;line-height:1.35;color:{NAVY}">{esc(v)}</h2>')


def ul(items: Iterable[Any]) -> Html:
    lis = "".join(f'<li style="margin:0 0 4px">{esc(x)}</li>' for x in items)
    return Html(f'<ul style="margin:0 0 14px;padding-left:20px">{lis}</ul>' if lis else "")


def pill(level: str, text: Optional[str] = None) -> Html:
    icon, fg, bg = LEVEL.get(level, ("•", INK, SOFT))
    return Html(f'<span style="display:inline-block;background:{bg};color:{fg};font-size:11px;font-weight:bold;padding:3px 8px;white-space:nowrap">'
                f"{icon} {esc(text or LEVEL_TEXT.get(level, level))}</span>")


def vm(name: Any, ip: Any = None, *more: Any) -> Html:
    """A VM always comes with its IP (CLAUDE.md rule 9)."""
    return join(b(name), *(join("\n", small(x)) for x in (ip or "chưa có IP", *more) if x))


def table(head: Sequence[Any], rows: Iterable[Sequence[Any]], num: Sequence[int] = (), nowrap: Sequence[int] = ()) -> Html:
    """`num` = right-aligned columns, `nowrap` = short columns kept on one line (0-based)."""
    stack = len(head) > STACK_FROM                          # phone: one block per row, each value after its column name

    def cell(tag: str, i: int, v: Any, style: str, label: Any = None) -> str:
        keep = "white-space:nowrap" if i in nowrap else "overflow-wrap:anywhere"
        name = f'<span class="l" style="display:none;mso-hide:all;color:{MUTED}">{esc(label)}: </span>' if stack and label else ""
        return f'<{tag} align="{"right" if i in num else "left"}" style="{style};{keep}">{name}{esc(v)}</{tag}>'
    th = "".join(cell("th", i, h, f"background:{SOFT};padding:8px 10px;font-size:12px;border-bottom:1px solid #8A97A8") for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(cell("td", i, v, f"padding:9px 10px;font-size:13px;border-bottom:1px solid {LINE};vertical-align:top", h)
                                  for i, (h, v) in enumerate(zip(head, r, strict=True))) + "</tr>" for r in rows)
    return Html(f'<table{" class=s" if stack else ""} width="100%" cellpadding="0" cellspacing="0" '
                f'style="border-collapse:collapse;margin:0 0 18px;color:{INK}"><tr class="h">{th}</tr>{tr}</table>')


def public_url(path: str) -> str:
    """`path` of ICO on PUBLIC_URL; "" when that is not set or not http(s)."""
    from ..config import get_settings
    base = get_settings().public_base()
    return f"{base}{path}" if base.lower().startswith(("http://", "https://")) else ""


def link(label: Any, url: Optional[str]) -> Html:
    """A text link; the label alone when `url` is not http(s)."""
    if not (url or "").lower().startswith(("http://", "https://")):
        return esc(label)
    return Html(f'<a href="{html.escape(url)}" style="color:{BLUE}">{esc(label)}</a>')


def button(label: str, path: str) -> Html:
    """A button to a page of ICO (`path` = "/#/…"); nothing without PUBLIC_URL."""
    url = public_url(path)
    return Html(f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:4px 0 18px"><tr><td bgcolor="{BLUE}" style="padding:11px 20px">'
                f'<a href="{html.escape(url)}" style="color:#FFFFFF;font-size:14px;font-weight:bold;text-decoration:none">{esc(label)}</a></td></tr></table>' if url else "")


def page(kind: str, title: str, body: Sequence[Any], why: str = "", doc: Optional[str] = None, width: int = 640) -> str:
    """The whole HTML part. `kind` = what sort of mail, `title` = the outcome or the ask ("" for a letter a person sends), `why` = why the reader
    gets it, `doc` = key of the controlled document it belongs to (documents/registry.py), None = the default classification."""
    from ..documents.service import frame
    level = frame(doc)["classification"]
    h1 = f'<h1 style="margin:0 0 14px;font-size:21px;line-height:1.3;color:{NAVY}">{esc(title)}</h1>' if title else ""
    layout = '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"'
    return (f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{esc(title or kind)}</title><style>{PHONE}</style></head>'
            f'<body style="margin:0;background:#FFFFFF">{layout}><tr><td align="center" style="padding:20px 12px">'
            f'<!--[if mso]><table role="presentation" width="{width}" cellpadding="0" cellspacing="0"><tr><td><![endif]-->'      # Outlook ignores max-width
            f'<table role="presentation" width="{width}" cellpadding="0" cellspacing="0" style="width:100%;max-width:{width}px;text-align:left;'
            f'font-family:Arial,sans-serif;font-size:14px;line-height:1.5;color:{INK}">'
            f'<tr><td style="padding:0 0 12px;border-bottom:2px solid {NAVY}">{layout}><tr><td>{LOGO}</td>'
            f'<td align="right" style="font-size:12px;color:{MUTED}">{esc(kind)}</td></tr></table></td></tr>'
            f'<tr><td style="padding:20px 0 4px;overflow-wrap:anywhere">{h1}{join(*body)}</td></tr>'
            f'<tr><td style="padding:12px 0 0;border-top:1px solid {LINE};font-size:12px;color:{MUTED}">'
            f'<b style="color:{INK}">Phân loại: {esc(level)}</b>{"<br>" if why else ""}{esc(why)}</td></tr></table><!--[if mso]></td></tr></table><![endif]--></td></tr></table></body></html>')


# ---------------------------------------------------------------- logo
def add_html(msg: EmailMessage, body: str, **kw: Any) -> None:
    """Add the HTML part, with the logo as an inline picture (cid:) when there is a usable one."""
    logo = None
    if LOGO in body:
        from ..documents.service import frame
        logo = logo_png(frame(None)["logo"])
    if logo:
        png, w, h = logo
        scale = min(1.0, 40 / h, 240 / w)
        body = body.replace(LOGO, f'<img src="cid:{CID}" width="{round(w * scale)}" height="{round(h * scale)}" alt="ICO" style="display:block;border:0">', 1)
    msg.add_alternative(body, subtype="html", **kw)
    if logo:
        parts: List[EmailMessage] = msg.get_payload()       # type: ignore[assignment]
        parts[-1].add_related(png, maintype="image", subtype="png", cid=f"<{CID}>", disposition="inline", filename="logo.png")
