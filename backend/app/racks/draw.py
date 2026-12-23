"""Rack and device drawings of the PDF / Excel reports. The shapes come from frontend/img/devices.svg (the sprite the web page uses,
written by scripts/gen_device_sprite.py); positions come from racks.calc.elevation, so web, PDF and Excel draw the same rack."""
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ..pdf_kit import COLORS as C, esc, vn
from .text import DRAW_AS

IMG = Path(__file__).resolve().parents[3] / "frontend" / "img"
W, U = 480, 44                                    # viewBox units of a face plate: 19 inch x 1 U
RAIL, CAP = 34, 26                                # frame left / right of the plates, above / below them
MAX_DETAIL = 20                                   # racks: a PDF with more draws plain blocks (a full rack of face plates takes ~1.4 s)
FRAME_U = (2 * CAP + 10) / U                      # height of the frame itself, in U

# type → (label, stripe colour): the drawing type of dc_assets.draw_kind, in report order
TYPES = {"server": ("Máy chủ", C["series1"]), "storage": ("Lưu trữ", C["accent"]), "network": ("Thiết bị mạng", C["series2"]),
         "router": ("Router", C["series2"]), "lb": ("Load Balancer", C["muted"]), "firewall": ("Firewall", C["primary_dark"]),
         "other": ("Khác", C["series_other"])}
_NET = ("network", "router", "lb", "firewall")    # share the rear plate with fans


@lru_cache(maxsize=1)
def symbols() -> Dict[str, str]:
    """Symbol id → its markup, from the sprite."""
    text = (IMG / "devices.svg").read_text(encoding="utf-8")
    return dict(re.findall(r'<symbol id="([\w-]+)"[^>]*>(.*?)</symbol>', text, re.S))


def tiles(draw: str, span: int, rear: bool = False) -> List[Tuple[str, int]]:
    """[(plate, U)] from the top down, one plate of exactly that height if the sprite has it (4 to 6 U), else stacked 4 U, 2 U, 1 U; a type without a plate is drawn as `other`."""
    base = ("rear_net" if draw in _NET else "rear") if rear else draw if f"f-{draw}-1" in symbols() else "other"
    out = []
    for k in (span, 4, 2, 1):
        if f"f-{base}-{k}" in symbols():
            out += [(f"f-{base}-{k}", k)] * (span // k)
            span %= k
    return out


def icon(draw: str, size: float = 12, color: str = C["primary"]) -> str:
    body = symbols().get(f"ic-{draw}") or symbols()["ic-passive"]
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round" style="vertical-align:middle">{body.replace("currentColor", color)}</svg>')


def rack_svg(rack: Dict[str, Any], el: Dict[str, Any], u_mm: float, numbers: bool = True, detail: bool = True) -> Tuple[str, float]:
    """(SVG of one face, its width in mm); `el` = calc.elevation(rack, face); `detail=False` = a plain block with the type stripe."""
    n, w, sym = rack["uCount"], W + 2 * RAIL, symbols()
    h, s = U * n + 2 * CAP, u_mm / U
    by = {d["uid"]: d for d in rack["devices"]}
    g = [f'<rect width="{w}" height="{h}" rx="8" fill="{C["ink"]}"/><rect x="{RAIL}" y="{CAP}" width="{W}" height="{U * n}" fill="{C["surface2"]}"/>',
         f'<path fill="none" stroke="{C["border"]}" stroke-width="1.5" d="' + "".join(f"M{RAIL} {CAP + U * i}h{W}" for i in range(1, n)) + '"/>']
    for i, row in enumerate(el["rows"]):
        y, b = CAP + U * i, row["block"]
        if numbers:
            g += [f'<text x="{x}" y="{y + 30}" font-family="Inter" font-size="19" text-anchor="middle" fill="#fff">{row["u"]}</text>'
                  for x in (RAIL / 2, w - RAIL / 2)]
        if b and b["kind"] == "reservation":
            g.append(f'<rect x="{RAIL + 3}" y="{y + 3}" width="{W - 6}" height="{U * b["span"] - 6}" rx="4" fill="#fff" stroke="{C["primary"]}" '
                     f'stroke-width="3" stroke-dasharray="10 7"/>')
        elif b:
            d = by[b["uid"]]
            draw, passive, high = d["draw"], bool(d.get("passive")) and d["kind"] not in DRAW_AS, U * b["span"]
            if not detail:
                g.append(f'<rect x="{RAIL + 2}" y="{y + 2}" width="{W - 4}" height="{high - 4}" rx="4" fill="{C["border"] if passive else C["muted"]}"/>'
                         + ("" if passive else f'<rect x="{RAIL + 2}" y="{y + 2}" width="22" height="{high - 4}" fill="{TYPES.get(draw, TYPES["other"])[1]}"/>'))
                continue
            for plate, k in tiles(draw, b["span"], b["kind"] == "body" and not passive):     # a passive item looks the same from behind
                g.append(f'<g transform="translate({RAIL} {y})" fill="{TYPES.get(draw, TYPES["other"])[1]}">{sym[plate]}</g>')
                y += U * k
    g.append(f'<path fill="{C["ink"]}" d="M30 {h}h70v10h-70zM{w - 100} {h}h70v10h-70z"/>')
    return (f'<svg width="{w * s:.2f}mm" height="{(h + 10) * s:.2f}mm" viewBox="0 0 {w} {h + 10}" style="display:block">{"".join(g)}</svg>', w * s)


_CHAR = 0.152                                     # mm per character and px of font size (Inter, a little over the average width)


def _fit(name: str, room_mm: float, lines_max: int) -> Tuple[float, int, str]:
    """(font px, lines, text) for a name in `room_mm`: smaller, then two lines, then cut with an ellipsis (the caller prints it in full)."""
    for px, lines in ((7.4, 1), (6.6, 1), (6, 1), (6, 2), (5.2, 2)):
        if lines <= lines_max and len(name) * px * _CHAR <= room_mm * lines * (1 if lines == 1 else 0.9):
            return px, lines, name
    lines = min(2, lines_max)
    return 5.2, lines, name[:max(1, int(room_mm * lines * 0.9 / (5.2 * _CHAR)) - 1)] + "…"


def labels(rack: Dict[str, Any], front: Dict[str, Any], rear: Dict[str, Any], u_mm: float, width: float) -> Tuple[str, List[str]]:
    """(HTML of the column between the two faces, names cut to fit). One label per drawn block: name, model, W; what only the rear face
    shows is on the right. Blank panels have no label."""
    by = {d["uid"]: d for d in rack["devices"]}
    holds = {f"r{r['id']}": r for r in rack["reservations"]}
    n, items, seen, busy = rack["uCount"], [], set(), {}
    for side, el in (("left", front), ("right", rear)):
        for i, row in enumerate(el["rows"]):
            b = row["block"]
            if b and b["kind"] != "blank" and b["uid"] not in seen:
                seen.add(b["uid"])
                items.append((side, i, b))
                for k in range(i, i + b["span"]):
                    busy.setdefault(k, []).append(b["uid"])
    out, cut = [], []
    for side, i, b in items:
        d, hold = by.get(b["uid"], {}), holds.get(b["uid"])
        draw = d.get("draw", "passive")
        shared = any(len(busy[k]) > 1 for k in range(i, i + b["span"]))
        w = width * (0.36 if side == "right" else 0.64) if shared else width
        watt = "" if hold or d.get("powerSource") == "passive" else f'{vn(d["powerW"])} W' if d["powerW"] is not None else "— W"
        sub = f'đến {hold["until"]:%d/%m/%Y}' if hold else "" if d.get("passive") else d.get("model") or ""
        h = b["span"] * u_mm - 0.5
        room = w - 7 - (len(watt) * 6.4 * _CHAR + 1 if watt else 0)
        px, lines, name = _fit(b["name"], room, max(1, int(h // 1.95)))
        if name != b["name"]:
            cut.append(f"U{n - i}: {b['name']}")
        line = min(h, 3.4) if lines == 1 else min(h / 2, 2.4)
        body, used = f"<b>{esc(name)}</b>", line * lines
        rest = int((room if h - used >= 2.6 else room - len(name) * px * _CHAR - 1) / (6 * _CHAR))
        if sub and lines == 1 and rest >= 6:
            sub = sub if len(sub) <= rest else sub[:rest - 1] + "…"
            tail = f'<span style="color:{C["muted"]};font-size:6px">{esc(sub)}</span>'
            body += "<br>" + tail if h - used >= 2.6 else " " + tail
            used += line if h - used >= 2.6 else 0
        color = TYPES.get(draw, ("", C["primary"] if hold else C["border"]))[1]
        out.append(f'<div style="position:absolute;top:{(CAP / U + i) * u_mm + 0.25:.2f}mm;{side}:0;width:{w:.1f}mm;height:{h:.2f}mm;'
                   f'border-{side}:0.6mm solid {color};font-size:{px}px;line-height:{line:.2f}mm">'
                   f'<div style="position:absolute;left:1mm;top:{(h - 2.4) / 2:.2f}mm;line-height:0">{icon(draw, 9)}</div>'
                   f'<div style="position:absolute;left:4.4mm;top:{(h - used) / 2:.2f}mm;width:{room:.1f}mm;overflow-wrap:anywhere">{body}</div>'
                   f'<div style="position:absolute;right:1mm;top:{(h - 3) / 2:.2f}mm;line-height:3mm;font-size:6.4px;color:{C["muted"]}">{watt}</div></div>')
    return f'<div style="position:relative;width:{width:.1f}mm;height:{(n + 2 * CAP / U) * u_mm:.1f}mm">{"".join(out)}</div>', cut


def rack_faces(rack: Dict[str, Any], els: List[Dict[str, Any]], room_mm: float, detail: bool = True, width_mm: float = 177.6) -> Tuple[str, List[str]]:
    """(front · labels · rear as one HTML row, names cut to fit); `els` = calc.elevation of the front and the rear face. The U height
    fills `room_mm`, capped so the labels keep their width."""
    u_mm = max(2.4, min(5.0, room_mm / (rack["uCount"] + FRAME_U)))
    front, w = rack_svg(rack, els[0], u_mm, detail=detail)
    rear, _ = rack_svg(rack, els[1], u_mm, detail=detail)
    mid, cut = labels(rack, els[0], els[1], u_mm, width_mm - 2 * w - 6)
    cell = "border:0;padding:0;vertical-align:top"
    head = '<div class="face-head">{}</div>'
    return (f'<table style="background:#fff"><tr style="background:#fff"><td style="{cell};width:{w:.1f}mm">{head.format("Mặt trước")}{front}</td>'
            f'<td style="{cell};padding:0 3mm">{head.format("Thiết bị")}{mid}</td>'
            f'<td style="{cell};width:{w:.1f}mm">{head.format("Mặt sau")}{rear}</td></tr></table>', cut)
