"""Writes frontend/img/devices.svg (device icons + 19-inch face plates) and the PNG icons of the Excel report.

    cd backend && python scripts/gen_device_sprite.py

One drawing source: the web page uses the sprite through <use>, app/racks/draw.py puts the same symbols inline in the PDF.
Symbols: `ic-<type>` 24 x 24 (stroke / currentColor of the caller) and `f-<type>-<U>` 480 x 44 per U (the type stripe takes the
inherited `fill`). Everything else is a presentation attribute, because WeasyPrint does not apply page CSS inside an SVG.
Drawings never carry a status: every light on a plate has the same pale blue. tests/test_racks_draw.py compares the file with
the output of this script, so run it again after changing a drawing."""
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
OUT = BACKEND.parent / "frontend" / "img"
W, U = 480, 44

# The only palette of the equipment itself (case, ports, bays); page colours stay in tokens.css / COLORS.
PAINT = {
    "case": 'fill="#2F3B4E" stroke="#8694A9" stroke-width="1.5"', "ear": 'fill="#55637A"', "hole": 'fill="#161E2A"',
    "port": 'fill="#1D2736" stroke="#64738A" stroke-width="1"', "grip": 'fill="#66758C"', "light": 'fill="#8CC4FF"',
    "vent": 'fill="none" stroke="#64738A" stroke-width="2"', "lcd": 'fill="#0E2A4A" stroke="#8694A9" stroke-width="1"',
    "knob": 'fill="#1D2736" stroke="#B5C0CF" stroke-width="1.5"', "ring": 'fill="none" stroke="#64738A" stroke-width="2.5"',
    "emblem": 'fill="none" stroke="#C9D3E0" stroke-width="1.5"', "fibre": 'fill="#3FA9BC"',
    # perforated grille: round dots are zero-length dashes with round caps
    "mesh": 'fill="none" stroke="#161E2A" stroke-width="5" stroke-linecap="round" stroke-dasharray=".01 8"',
    "loop": 'fill="none" stroke="#8694A9" stroke-width="4"', "panel": 'fill="#A9B4C3" stroke="#8694A9" stroke-width="1.5"',
    "slot": 'fill="none" stroke="#8694A9" stroke-width="4" stroke-linecap="round"', "stripe": "",
}


def rect(x, y, w, h, paint, rx=2):
    return f'<rect {PAINT[paint]} x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/>'


def path(paint, d):
    return f'<path {PAINT[paint]} d="{d}"/>'


def box(x, y, w, h):
    return f"M{x} {y}h{w}v{h}h-{w}z"


def circle(paint, cx, cy, r):
    return f'<circle {PAINT[paint]} cx="{cx}" cy="{cy}" r="{r}"/>'


def screws(ys):
    return "".join(f"M{x - 2.5} {y}a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0z" for y in ys for x in (9, W - 9))


def body(h, stripe=True):
    ys = [y for u in range(h // U) for y in (u * U + 10, u * U + 34)]
    return (rect(1, 1, W - 2, h - 2, "case", 3) + path("ear", box(1, 1, 16, h - 2) + box(W - 17, 1, 16, h - 2)) + path("hole", screws(ys))
            + (rect(17, 1, 5, h - 2, "stripe", 0) if stripe else ""))


def bays_h(x0, y0, cols, rows, w, h, gx=4, gy=4):
    """Horizontal drive carriers."""
    cells = [(x0 + i * (w + gx), y0 + j * (h + gy)) for j in range(rows) for i in range(cols)]
    return (path("port", "".join(box(x, y, w, h) for x, y in cells)) + path("grip", "".join(box(x + w - 8, y + 2, 4, h - 4) for x, y in cells))
            + path("light", "".join(box(x + 4, y + h / 2 - 1.5, 5, 3) for x, y in cells)))


def bays_v(x0, y0, n, w, h, g=2.5):
    """Vertical 2.5-inch carriers."""
    xs = [round(x0 + i * (w + g), 1) for i in range(n)]
    return (path("port", "".join(box(x, y0, w, h) for x in xs)) + path("grip", "".join(box(x + 2.5, y0 + h * 0.3, w - 5, h * 0.5) for x in xs))
            + path("light", "".join(box(x + w / 2 - 2, y0 + 4, 4, 4) for x in xs)))


def ports(x0, y0, groups, per, w=13, h=12):
    """Two rows of ports in groups; the link light is at the top of the upper row and the bottom of the lower one."""
    cells = [(x0 + k * (per * (w + 3) + 9) + i * (w + 3), y0 + j * (h + 4), j) for k in range(groups) for i in range(per) for j in (0, 1)]
    return (path("port", "".join(box(x, y, w, h) for x, y, _ in cells))
            + path("light", "".join(box(x + 3, y + h - 4 if j else y + 1.5, w - 6, 2) for x, y, j in cells)))


def vents(x0, y0, w, h, step=7):
    return path("vent", "".join(f"M{x0 + i * step} {y0}v{h}" for i in range(int(w // step))))


def mesh(x0, y0, w, h, s=8):
    return path("mesh", "".join(f"M{x0 + s / 2 + (s / 2 if j % 2 else 0)} {y0 + j * s + s / 2}h{w - s * 1.5}" for j in range(int(h // s))))


def lcd(x, y, w, h):
    return rect(x, y, w, h, "lcd") + path("light", box(x + 5, y + h / 2 - 4, w * 0.55, 2.5) + box(x + 5, y + h / 2 + 2, w * 0.35, 2.5))


def fan(cx, cy, r):
    return circle("port", cx, cy, r) + circle("ring", cx, cy, round(r * 0.68, 1)) + circle("grip", cx, cy, round(r * 0.28, 1))


def psu(x, y, w, h):
    return (rect(x, y, w, h, "port") + path("hole", box(x + w - 20, y + h / 2 - 6, 13, 12)) + vents(x + 7, y + 5, w - 32, h - 10, 6)
            + path("light", box(x + w - 29, y + h / 2 - 2, 4, 4)))


def shield(x, y, s):
    return (f'<path {PAINT["emblem"]} transform="translate({x} {y}) scale({s})" d="M12 2c2.6 1.8 5 2.6 8 2.8v7.4c0 5-3.3 8.2-8 9.8'
            'c-4.7-1.6-8-4.8-8-9.8V4.8C7 4.6 9.4 3.8 12 2zM4.3 9h15.4M4.6 14.5h14.8M12 2.5v6.5M8.5 9v5.5M15.5 9v5.5M12 14.5v7"/>')


def tall_faces(n):
    """Plates of n U (4 to 6) for the types that come as one tall chassis."""
    h, rows, fans, cards = n * U, {4: 6, 5: 8, 6: 9}[n], 1 if n == 4 else 2, (n * U - 8) / n
    bay, step, half = round((h - 14 - 4.3 * (rows - 1)) / rows, 1), round((h - 62) / (n - 1), 1), (h - 52) / fans / 2
    return {
        f"server-{n}": body(h) + bays_v(32, 9, 24, 13.2, 70) + mesh(34, 90, 370, h - 100) + rect(415, 9, 42, h - 18, "grip") + circle("knob", 436, 26, 7)
        + path("port", "".join(box(424, y, 24, 8) for y in (48, 64, 80))),
        f"storage-{n}": body(h) + bays_h(32, 7, 4, rows, 102, bay, 4, 4.3),
        # chassis switch: one line card per U
        f"network-{n}": body(h) + "".join(rect(28, y, 432, 38, "port") + ports(40, y + 5, 3, 8) + ports(448, y + 5, 1, 1, 8)
                                          for y in (round(6 + j * cards, 1) for j in range(n))),
        f"rear-{n}": body(h, False) + psu(30, h - 48, 100, 40) + psu(350, h - 48, 100, 40) + ports(150, h - 42, 2, 4)
        + path("port", "".join(box(30, y, 206, 32) + box(244, y, 206, 32) for y in (round(8 + j * step, 1) for j in range(n - 1))))
        + "".join(vents(x, round(13 + j * step, 1), 194, 22, 6) for x in (36, 250) for j in range(n - 1)),
        f"rear_net-{n}": body(h, False) + "".join(psu(30 + i * 107, h - 46, 99, 38) for i in range(4))
        + "".join(fan(90 + i * 100, 4 + half * (2 * j + 1), min(44, half - 4)) for j in range(fans) for i in range(4)),
    }


def faces():
    f = {
        # 1U = 10 carriers, 2U = 24 vertical carriers + control panel
        "server-1": body(44) + bays_h(32, 6, 5, 2, 66, 14) + mesh(385, 6, 42, 32) + circle("knob", 447, 14, 4) + path("port", box(437, 25, 20, 7)),
        "server-2": body(88) + bays_v(32, 9, 24, 13.2, 70) + rect(415, 9, 42, 70, "grip") + circle("knob", 436, 24, 6)
        + path("port", box(424, 42, 24, 8) + box(424, 56, 24, 8)),
        "storage-1": body(44) + bays_h(32, 6, 4, 2, 102, 14),
        "storage-2": body(88) + bays_h(32, 6, 4, 4, 102, 16, 4, 3.6),
        "network-1": body(44) + ports(34, 8, 3, 8) + ports(446, 8, 1, 1, 10),
        "network-2": body(88) + ports(34, 8, 3, 8) + ports(34, 52, 3, 8) + ports(445, 8, 1, 1) + ports(445, 52, 1, 1) + path("vent", "M34 44h424"),
        # router: few wide interface slots, so it is not mistaken for a switch
        "router-1": body(44) + "".join(rect(34 + i * 96, 7, 90, 30, "port") + ports(44 + i * 96, 9, 1, 2, 16, 10) for i in range(3))
        + mesh(326, 6, 78, 32) + circle("knob", 420, 22, 4) + path("port", box(434, 10, 22, 9) + box(434, 25, 22, 9)),
        "router-2": body(88) + "".join(rect(34 + i * 142, 8 + j * 38, 136, 33, "port") + ports(48 + i * 142, 11 + j * 38, 1, 3, 20, 11)
                                       for i in range(2) for j in (0, 1))
        + mesh(326, 8, 78, 72) + circle("knob", 420, 22, 5) + path("port", box(434, 14, 22, 9) + box(434, 30, 22, 9) + box(434, 62, 22, 12)),
        "lb-1": body(44) + lcd(34, 8, 92, 28) + circle("knob", 140, 15, 3.5) + circle("knob", 140, 29, 3.5) + ports(158, 8, 1, 4)
        + ports(232, 8, 1, 4, 20) + mesh(340, 6, 118, 32),
        "lb-2": body(88) + lcd(34, 12, 110, 40) + "".join(circle("knob", x, 68, 5) for x in (46, 64, 82)) + ports(164, 12, 2, 4)
        + ports(164, 50, 1, 6, 20) + mesh(330, 8, 128, 72),
        "firewall-1": body(44) + shield(34, 4, 1.5) + vents(80, 9, 90, 26) + ports(182, 8, 2, 4) + ports(332, 8, 1, 4, 20)
        + path("port", box(434, 10, 22, 9) + box(434, 25, 22, 9)),
        "firewall-2": body(88) + shield(36, 14, 2.5) + vents(110, 12, 90, 64) + ports(216, 12, 2, 6) + ports(216, 50, 1, 8, 20)
        + path("port", box(434, 12, 22, 9) + box(434, 28, 22, 9)),
        "other-1": body(44) + mesh(34, 6, 330, 32) + rect(378, 8, 78, 28, "grip") + circle("knob", 396, 22, 4) + path("light", box(410, 20, 34, 3)),
        "other-2": body(88) + mesh(34, 8, 330, 72) + rect(378, 10, 78, 68, "grip") + circle("knob", 417, 32, 6) + path("light", box(400, 54, 34, 3)),
        # passive items (racks.text.KIND_TEXT)
        "blank-1": rect(1, 1, W - 2, 42, "panel") + path("ear", screws((10, 34))) + path("slot", "".join(f"M{60 + i * 90} 22h60" for i in range(4))),
        "patch_panel-1": body(44, False) + path("port", "".join(box(34 + k * 108 + i * 17, 14, 13, 16) for k in range(4) for i in range(6)))
        + path("vent", "M34 36h424"),
        "odf-1": body(44, False) + path("fibre", "".join(box(34 + i * 36, y, 28, 11) for i in range(12) for y in (10, 25)))
        + path("hole", "".join(box(37 + i * 36 + k * 13, 12 + j * 15, 9, 7) for i in range(12) for k in (0, 1) for j in (0, 1))),
        "cable_mgmt-1": body(44, False) + rect(30, 13, 420, 18, "port", 9) + "".join(rect(52 + i * 76, 6, 34, 32, "loop", 8) for i in range(5)),
        "shelf-1": body(44, False) + path("grip", box(24, 32, 432, 6)) + path("vent", "M30 12h420"),
        # horizontal power strip: breaker + 8 outlets
        "pdu-1": body(44, False) + rect(30, 9, 34, 26, "port") + rect(36, 13, 22, 9, "grip") + path("light", box(72, 19, 6, 6))
        + "".join(rect(92 + i * 46, 8, 38, 28, "port", 4) + path("grip", box(100 + i * 46, 14, 5, 9) + box(117 + i * 46, 14, 5, 9) + box(108.5 + i * 46, 24, 5, 7)) for i in range(8)),
        # rear faces, shared by every type
        "rear-1": body(44, False) + psu(30, 6, 84, 32) + psu(118, 6, 84, 32) + ports(214, 8, 1, 4) + path("port", box(290, 6, 74, 32) + box(370, 6, 86, 32))
        + vents(376, 11, 76, 22, 6) + vents(296, 11, 62, 22, 6),
        "rear-2": body(88, False) + psu(30, 46, 84, 34) + psu(372, 46, 84, 34) + path("port", box(30, 8, 130, 32) + box(168, 8, 130, 32) + box(306, 8, 150, 32))
        + vents(36, 13, 118, 22, 6) + vents(174, 13, 118, 22, 6) + vents(312, 13, 138, 22, 6) + ports(130, 50, 2, 4) + ports(290, 50, 1, 3, 20),
        "rear_net-1": body(44, False) + psu(30, 6, 84, 32) + psu(372, 6, 84, 32) + "".join(fan(148 + i * 48, 22, 16) for i in range(5)),
    }
    for n in (4, 5, 6):
        f.update(tall_faces(n))
    return f


_A = 'fill="currentColor" fill-opacity=".14"'
ICONS = {
    "server": f'<rect {_A} x="3" y="3.5" width="18" height="7.5" rx="1.8"/><rect x="3" y="13" width="18" height="7.5" rx="1.8"/>'
              '<path d="M6.5 7.25h.01M6.5 16.75h.01M10 7.25h7.5M10 16.75h7.5"/>',
    "network": f'<rect {_A} x="2.5" y="11" width="19" height="9" rx="1.8"/><path d="M6 14.5v2M9.3 14.5v2M12.6 14.5v2M17.5 15.5h.01M7 4h10l-2.3-2M17 7.5H7l2.3 2"/>',
    "router": f'<circle {_A} cx="12" cy="12" r="9"/><path d="M12 10V5.5M10 7.3l2-2 2 2M12 14v4.5M10 16.7l2 2 2-2M5.5 12H10M8 10l2 2-2 2M18.5 12H14M16 10l-2 2 2 2"/>',
    "storage": f'<rect {_A} x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M6.5 6h.01M6.5 12h.01M6.5 18h.01M12 6h5.5M12 12h5.5M12 18h5.5"/>',
    "lb": f'<circle {_A} cx="12" cy="5.2" r="2.7"/><path d="M12 8v8M12 11H6.5a2 2 0 0 0-2 2v3M12 11h5.5a2 2 0 0 1 2 2v3"/>'
          + "".join(f'<rect {_A} x="{x}" y="16" width="4.4" height="4.8" rx="1"/>' for x in (2.3, 9.8, 17.3)),
    "firewall": f'<path {_A} d="M12 2.3c2.5 1.9 5.2 2.7 8 2.9v6.8c0 4.9-3.2 8.1-8 9.7-4.8-1.6-8-4.8-8-9.7V5.2c2.8-.2 5.5-1 8-2.9z"/>'
                '<path d="M4 9h16M4.8 14.8h14.4M12 2.5V9M8.3 9v5.8M15.7 9v5.8M12 14.8v6.7"/>',
    "other": f'<rect {_A} x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10v4M10.5 10v4M14 10v4M17.5 12h.01"/>',
    "passive": f'<rect {_A} x="2.5" y="7" width="19" height="10" rx="1.8"/><circle cx="7.5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/>'
               '<circle cx="16.5" cy="12" r="1.7"/>',
}


def sprite() -> str:
    out = [f'<symbol id="ic-{k}" viewBox="0 0 24 24">{v}</symbol>' for k, v in ICONS.items()]
    out += [f'<symbol id="f-{k}" viewBox="0 0 {W} {U * int(k[-1])}" preserveAspectRatio="none">{v}</symbol>' for k, v in faces().items()]
    text = '<svg xmlns="http://www.w3.org/2000/svg">\n' + "\n".join(out) + "\n</svg>\n"
    text = re.sub(r"\d+\.\d{3,}", lambda m: f"{float(m[0]):.2f}", text)          # float noise (52.300000000000004)
    return re.sub(r"(\.\d*?)0+(?=[^\d.])", lambda m: "" if m[1] == "." else m[1], text).replace(" >", ">")


def write_pngs() -> None:
    """Icons of the Excel report: Excel cannot show an SVG symbol, so the 7 device types are also stored as PNG."""
    sys.path.insert(0, str(BACKEND))
    import pypdfium2
    import weasyprint
    from app.racks.draw import TYPES, icon
    pages = "".join(f'<div style="break-after:page">{icon(t, 24)}</div>' for t in TYPES)
    pdf = pypdfium2.PdfDocument(weasyprint.HTML(string=f"<style>@page{{size:26px 26px;margin:1px}}body{{margin:0;line-height:0}}</style>{pages}").write_pdf())
    for t, page in zip(TYPES, pdf):
        page.render(scale=5, fill_color=(0, 0, 0, 0)).to_pil().save(OUT / f"ic-{t}.png", optimize=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    (OUT / "devices.svg").write_text(sprite(), encoding="utf-8")
    write_pngs()
    print(f"{OUT}: {(OUT / 'devices.svg').stat().st_size} bytes sprite + PNG icons")
