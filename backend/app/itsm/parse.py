"""Read the resource table of a ServiceDesk Plus request body (ICO v2 G7b).

html.parser from the standard library only (nothing is fetched: no images, no CSS, no entities from outside). Tables become
grids (colspan / rowspan expanded), labels are matched with shared.text.norm_text against the built-in labels + the
itsm_label_map rows, then:
  * horizontal table — a header row with ≥ 2 known labels, one VM per following row;
  * vertical table   — rows "label | value", one VM for the whole table.
Sizes in GB ("8 GB", "1,5 TB" → 1536, "512 MB" → 0,5). confidence = how complete the lines are (vCPU and RAM weigh most);
below CONFIDENCE_OK the request goes to the AI fallback / the review queue."""
import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from ..shared.identity import norm_ip
from ..shared.text import norm_text, parse_number

CONFIDENCE_OK = 0.7
FIELDS = ("vm_name", "env", "os", "vcpu", "ram_gb", "disk_gb", "qty", "project", "ip", "subnet", "backup_policy", "monitoring", "note")
NUMBER_FIELDS = ("vcpu", "ram_gb", "disk_gb", "qty")
# Built-in labels (normalised). itsm_label_map rows add to / override them; field "ignore" drops a column on purpose.
DEFAULT_LABELS: Dict[str, str] = {
    **dict.fromkeys(("ten may", "ten may ao", "ten vm", "hostname", "host name", "vm name", "vm", "may ao", "server name"), "vm_name"),
    **dict.fromkeys(("vcpu", "cpu", "so core", "core", "so cpu", "so vcpu", "cores"), "vcpu"),
    **dict.fromkeys(("ram", "memory", "bo nho", "ram gb", "memory gb", "bo nho ram", "vram", "vram gb"), "ram_gb"),
    **dict.fromkeys(("o cung", "disk", "dung luong", "dung luong o cung", "disk gb", "o dia", "storage", "hdd"), "disk_gb"),
    **dict.fromkeys(("so luong", "sl", "qty", "quantity"), "qty"),
    **dict.fromkeys(("moi truong", "env", "environment"), "env"),
    **dict.fromkeys(("hdh", "os", "he dieu hanh", "operating system", "os version"), "os"),
    **dict.fromkeys(("du an", "project", "ten du an"), "project"),
    **dict.fromkeys(("ip", "ip address", "dia chi ip", "ip addr"), "ip"),
    **dict.fromkeys(("subnet", "vlan", "dai mang", "network", "subnet mask"), "subnet"),
    **dict.fromkeys(("backup policy", "backup", "chinh sach backup", "sao luu"), "backup_policy"),
    **dict.fromkeys(("monitoring", "giam sat", "monitor"), "monitoring"),
    **dict.fromkeys(("description", "mo ta", "ghi chu", "note", "notes", "remark"), "note"),
    **dict.fromkeys(("os disk", "disk os", "disk os gb", "o he dieu hanh", "o dia he dieu hanh"), "disk_os_gb"),
    **dict.fromkeys(("second disk", "second nvme", "data disk", "disk data", "o du lieu", "disk 2", "second disk data", "o dia phu"), "disk_extra"),
    **dict.fromkeys(("stt", "no", "hw ver", "hardware version", "type", "provisioning"), "ignore"),    # row number, VM hardware, thin / thick
}
_UNITS = ("gb", "tb", "mb", "gib", "tib")
# several disk columns of one VM (OS disk + data disks) are summed into disk_gb; the cells stay in `raw`
DISKS = ("disk_gb", "disk_os_gb", "disk_extra")
_DISK_WORDS = {"disk", "nvme", "ssd", "hdd", "o dia"}
_SECONDARY = {"second", "data", "extra", "additional", "2", "3", "phu", "du", "lieu"}


class _Tables(HTMLParser):
    """Cells of every table (outermost), with colspan / rowspan; text outside tables kept for the AI fallback."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: List[List[List[Tuple[str, int, int]]]] = []
        self.depth = 0
        self.skip = 0
        self.cell: Optional[List[str]] = None
        self.span = (1, 1)
        self.text: List[str] = []
        self.heads: List[str] = []          # per table: the text right before it + its caption ("As-is", "To-be"…)
        self.pending: List[str] = []
        self.caption = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "caption" and self.depth == 1:
            self.caption = True
        elif tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.tables.append([])
                self.heads.append(" ".join("".join(self.pending).split())[-160:])
                self.pending = []
        elif tag == "tr" and self.depth == 1:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.depth == 1 and self.tables and self.tables[-1]:
            a = dict(attrs)
            num = lambda k: max(1, min(int(a[k]), 50)) if str(a.get(k) or "").isdigit() else 1      # noqa: E731
            self.cell, self.span = [], (num("colspan"), num("rowspan"))
        elif tag in ("br", "p", "div", "li") and self.depth == 0:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag == "caption":
            self.caption = False
        elif tag == "table":
            self.depth = max(0, self.depth - 1)
        elif tag in ("td", "th") and self.depth == 1 and self.cell is not None:
            self.tables[-1][-1].append((" ".join("".join(self.cell).split()), *self.span))
            self.cell = None

    def handle_data(self, data):
        if self.skip:
            return
        if self.cell is not None:
            self.cell.append(data)
        elif self.caption and self.depth == 1:
            self.heads[-1] += " " + data
        elif self.depth == 0:
            self.text.append(data)
            self.pending.append(data)


def _grid(rows: List[List[Tuple[str, int, int]]]) -> List[List[str]]:
    """Expand colspan / rowspan: a merged cell's text is repeated in every slot it covers."""
    out: List[List[str]] = []
    carry: Dict[Tuple[int, int], str] = {}
    for r, cells in enumerate(rows):
        row: List[str] = []
        c = 0
        for text, cs, rs in cells:
            while (r, c) in carry:
                row.append(carry.pop((r, c)))
                c += 1
            for k in range(cs):
                row.append(text)
                for d in range(1, rs):
                    carry[(r + d, c + k)] = text
            c += cs
        while (r, c) in carry:
            row.append(carry.pop((r, c)))
            c += 1
        out.append(row)
    return out


def field_of(label: str, labels: Dict[str, str]) -> Optional[str]:
    n = norm_text(label)
    if not n:
        return "ignore" if label.strip() == "#" else None
    if n in labels:
        return labels[n]
    words = [w for w in n.split() if w not in _UNITS]                # "RAM (GB)", "Disk GB" → "ram", "disk"
    if not words:
        return None
    f = labels.get(" ".join(words))
    if f is None and _DISK_WORDS & set(words) and _SECONDARY & set(words):
        return "disk_extra"                                           # "Second NVMe", "Data disk 2" …
    return f


def size_gb(text: str) -> Optional[float]:
    v = parse_number(text)
    if v is None:
        return None
    t = norm_text(text)
    factor = 1024 if " tb" in f" {t}" or t.endswith("tb") or "tib" in t else (1 / 1024 if " mb" in f" {t}" or t.endswith("mb") else 1)
    return round(float(v) * factor, 3)


def _value(field: str, text: str) -> Any:
    text = (text or "").strip()
    if not text or text in ("-", "—", "n/a", "N/A"):
        return None
    if field in ("ram_gb", "disk_gb"):
        return size_gb(text)
    if field in ("vcpu", "qty"):
        v = parse_number(text)
        return (int(v) if field == "qty" else float(v)) if v is not None and v > 0 else None
    if field == "ip":
        return norm_ip(text) or text[:255]                    # a cell with other words keeps them
    return text[:1000 if field == "note" else 255]


def _disk(cells: Dict[str, str], suffix: str = "") -> Optional[float]:
    """Sum of every disk column (OS + data; a second column of the same kind is keyed "disk_extra#2")."""
    want = {k + suffix for k in DISKS}
    v = [x for x in (_value("disk_gb", t) for k, t in cells.items() if k.split("#")[0] in want) if x is not None]
    return round(sum(v), 3) if v else None


def _line(cells: Dict[str, str]) -> Dict[str, Any]:
    line: Dict[str, Any] = {f: _value(f, cells.get(f, "")) for f in FIELDS}
    line["disk_gb"] = _disk(cells)
    line.update(vcpu_before=None, ram_gb_before=None, disk_gb_before=None)
    line["qty"] = line["qty"] or 1
    line["raw"] = {k: v for k, v in cells.items() if v}
    return line


def _score(line: Dict[str, Any], has_disk: bool) -> float:
    other = line["disk_gb"] is not None if has_disk else line["vm_name"] is not None or line["os"] is not None
    return 0.4 * (line["vcpu"] is not None) + 0.4 * (line["ram_gb"] is not None) + 0.2 * other


AS_IS = ("as is", "asis", "hien tai", "hien trang", "cau hinh cu", "truoc nang cap", "truoc khi")
TO_BE = ("to be", "tobe", "de xuat", "sau nang cap", "cau hinh moi", "mong muon", "sau khi")
SIZES = ("vcpu", "ram_gb", "disk_gb")


def split_role(label: str) -> Tuple[Optional[str], str]:
    """("as_is" | "to_be" | None, the label without the role words): "vCPU (As-is)" → ("as_is", "vcpu")."""
    n = f" {norm_text(label)} "
    r = role(label)
    if r:
        for w in AS_IS + TO_BE:
            n = n.replace(f" {w} ", " ")
    return r, " ".join(n.split())


def with_unit(label: str, cell: str) -> str:
    """A bare number under a "RAM (MB)" / "Disk (TB)" header takes the header's unit (the cell has none of its own)."""
    words = set(norm_text(label).split())
    unit = "TB" if words & {"tb", "tib"} else "MB" if "mb" in words else None
    return f"{cell} {unit}" if unit and parse_number(cell) is not None and not re.search(r"[A-Za-z]", cell) else cell


def column(label: str, labels: Dict[str, str]) -> Optional[str]:
    """Field of a horizontal-table column; an As-is size column maps to its *_before field."""
    r, rest = split_role(label)
    f = field_of(rest if r else label, labels)
    if r == "as_is" and (f in SIZES or f in DISKS):
        return f + "_before"
    return f


def role(text: str) -> Optional[str]:
    """as_is / to_be from a heading or a column title ("Cấu hình hiện tại (As-is)", "To-be"); None when neither or both."""
    n = f" {norm_text(text)} "
    a, t = any(f" {w} " in n for w in AS_IS), any(f" {w} " in n for w in TO_BE)
    return "as_is" if a and not t else "to_be" if t and not a else None


_DATA = re.compile(r"^\s*[+-]?\d[\d.,\s]*(?:/\d+)?\s*(?:gb|tb|mb|gib|tib|g|t|m|cores?|vcpus?|cpus?)?\s*$", re.I)


def _datalike(cell: str) -> bool:
    """A whole cell that is a number, size ("8 GB"), IP or CIDR — never a word, so "web-01" is not data."""
    return bool(_DATA.match(cell or ""))


def _head_row(g: List[List[str]], labels: Dict[str, str]) -> Optional[int]:
    """Index of the header row of a table with > 2 columns, independent of the label dictionary: the first row (of the
    first three, after merged group rows) without a number / IP / size whose next row has one. Else the first row with
    ≥ 2 known labels (a table of words only), else the first row when it has one known label."""
    if len(g[0]) > 2:
        for i, r in enumerate(g[:3]):
            if any(_datalike(c) for c in r):
                break
            if len(g) > i + 1 and any(_datalike(c) for c in g[i + 1]):
                return i
    known = lambda r: sum(1 for c in r if column(c, labels) not in (None, "ignore"))      # noqa: E731
    head = next((i for i, r in enumerate(g) if known(r) >= 2), None)
    if head is None and len(g) > 1 and len(g[0]) > 2 and known(g[0]) >= 1:
        head = 0          # a header row with mostly unknown labels: read what is known, report the rest for review
    return head if head is not None and len(g) > head + 1 and len(g[head]) > 2 else None


def _unit(label: str) -> Optional[str]:
    words = set(norm_text(label).split())
    return "TB" if words & {"tb", "tib"} else "MB" if "mb" in words else "GB" if words & {"gb", "gib"} else None


def _shape(g: List[List[str]], labels: Dict[str, str]) -> Dict[str, Any]:
    """One table as grid() reports it. horizontal: head / group / units / fields per column, rows = the data rows;
    asis: "Thông số | As-is | To-be" (fields per row label); vertical: "label | value" rows (fields per row label, no head)."""
    out: Dict[str, Any] = {"head": [], "group": [], "units": [], "rows": g, "fields": [], "orientation": "vertical"}
    if len(g[0]) == 3 and role(g[0][-2]) == "as_is" and role(g[0][-1]) == "to_be":        # combined As-is / To-be table
        out.update(head=g[0], rows=g[1:], orientation="asis")
        out["fields"] = [field_of(r[0], labels) for r in g[1:]]
        return out
    h = _head_row(g, labels)
    if h is None:
        out["fields"] = [field_of(r[0], labels) if len(r) >= 2 else None for r in g]
        return out
    head = g[h]
    out.update(head=head, rows=g[h + 1:], orientation="horizontal", units=[_unit(c) for c in head], fields=[column(c, labels) for c in head],
               group=[" ".join(dict.fromkeys(x for x in (r[i] for r in g[:h] if i < len(r)) if x.strip() and x != c))
                      for i, c in enumerate(head)])
    return out


def _table(t: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str], bool, bool]:
    """(lines, unknown labels, has a disk column, an unknown label has number / IP data) of one grid() entry. A vertical
    table "Thông số | As-is | To-be" gives one line with the As-is values in *_before."""
    rows, fields, head = t["rows"], t["fields"], t["head"]
    unknown: List[str] = []
    bad = False
    if t["orientation"] == "asis":
        before, after = {}, {}
        for r, f in zip(rows, fields):
            if f is None and r[0].strip():
                unknown.append(r[0])
                bad = bad or any(_datalike(c) for c in r[1:])
            elif f not in (None, "ignore") and len(r) >= 3:
                before.setdefault(f, r[-2])
                after.setdefault(f, r[-1])
        if not after:
            return [], unknown, False, bad
        line = _line({**before, **after})
        for f in SIZES:
            line[f + "_before"] = _disk(before) if f == "disk_gb" else _value(f, before.get(f, ""))
        return [line], unknown, any(d in after for d in DISKS), bad
    if t["orientation"] == "horizontal":                                      # one VM per row
        cols = dict(enumerate(fields))
        for i, c in enumerate(head):
            if cols[i] is None and c.strip():
                unknown.append(c)
                bad = bad or any(_datalike(r[i]) for r in rows if i < len(r))
        lines = []
        for r in rows:
            cells: Dict[str, str] = {}
            for i, f in cols.items():
                if f in (None, "ignore") or i >= len(r):
                    continue
                key, n = f, 2
                while key in cells and f.split("_before")[0] in DISKS:          # two data-disk columns: keep both, _disk sums them
                    key, n = f"{f}#{n}", n + 1
                cells.setdefault(key, with_unit(head[i], r[i]))
            if any(v.strip() for v in cells.values()):
                line = _line({f: v for f, v in cells.items() if not f.endswith("_before")})
                for f in SIZES:                 # "vCPU (As-is) | vCPU (To-be)" columns in one table
                    if f == "disk_gb":
                        line[f + "_before"] = _disk(cells, "_before")
                    elif f + "_before" in cells:
                        line[f + "_before"] = _value(f, cells[f + "_before"])
                lines.append(line)
        return lines, unknown, any(d in cols.values() for d in DISKS), bad
    pairs = {}                                                               # vertical: "label | value" rows
    for r, f in zip(rows, fields):
        if len(r) >= 2:
            if f is None and r[0].strip():
                unknown.append(r[0])
                bad = bad or _datalike(r[1])
            elif f != "ignore":
                pairs.setdefault(f, with_unit(r[0], r[1]))
    if len(pairs) >= 2:
        return [_line(pairs)], unknown, any(d in pairs for d in DISKS), bad
    return [], unknown, False, bad


def _pair(as_is: List[Dict[str, Any]], to_be: List[Dict[str, Any]]) -> None:
    """Put the As-is sizes on the To-be lines: same VM name, else the same row."""
    by_name = {norm_text(x["vm_name"] or ""): x for x in as_is if x.get("vm_name")}
    for i, ln in enumerate(to_be):
        old = by_name.get(norm_text(ln["vm_name"] or "")) if ln.get("vm_name") else None
        old = old or (as_is[i] if i < len(as_is) else None)
        if old:
            for f in SIZES:
                ln[f + "_before"] = old.get(f)
            for f in ("vm_name", "env", "os", "project"):
                ln[f] = ln[f] or old.get(f)


def _read(html: Optional[str], labels: Optional[Dict[str, str]]) -> Tuple[Optional[_Tables], List[Dict[str, Any]]]:
    """The one reading path: tables of the body as grid() entries (+ "role": as_is / to_be / None). (None, []) for a broken body."""
    labels = {**DEFAULT_LABELS, **(labels or {})}
    p = _Tables()
    try:
        p.feed(html or "")
        p.close()
    except Exception:  # noqa: BLE001 — html.parser is lenient; a broken body is a failed parse, not a crash
        return None, []
    out: List[Dict[str, Any]] = []
    for table, head in zip(p.tables, p.heads):
        g = [r for r in _grid(table) if any(c.strip() for c in r)]
        if not g:
            continue
        r = role(head)
        if r is None and len({c for c in g[0] if c.strip()}) == 1 and len(g) > 1:
            r = role(g[0][0] or next(c for c in g[0] if c.strip()))
            if r:
                g = g[1:]                       # the merged "As-is" / "To-be" title row is not data
        out.append({**_shape(g, labels), "role": r})
    return p, out


def grid(html: Optional[str], labels: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Every table of the body: {head, group, units, rows, fields, orientation, role} — see _shape."""
    return _read(html, labels)[1]


def parse_html(html: Optional[str], labels: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """{"lines": [...], "confidence": 0..1, "unknownLabels": [...], "unknownData": an unknown label has number / IP data (confidence
    ≤ 0,69 then: a person checks it), "tables": n, "text": plain text for the AI fallback}."""
    p, tables = _read(html, labels)
    if p is None:
        return {"lines": [], "confidence": 0.0, "unknownLabels": [], "unknownData": False, "tables": 0, "text": ""}
    lines: List[Dict[str, Any]] = []
    unknown: List[str] = []
    has_disk = unknown_data = False
    as_is: List[Dict[str, Any]] = []
    to_be: List[Dict[str, Any]] = []
    for t in tables:
        got, unk, disk, bad = _table(t)
        unknown += unk
        has_disk, unknown_data = has_disk or disk, unknown_data or bad
        (as_is if t["role"] == "as_is" else to_be if t["role"] == "to_be" else lines).extend(got)
    if to_be:                                   # VM reconfiguration: the To-be lines carry the As-is sizes
        _pair(as_is, to_be)
        lines += to_be
    elif as_is:                                 # only the current configuration was given: nothing to change → review
        lines += as_is
    conf = round(sum(_score(x, has_disk) for x in lines) / len(lines), 2) if lines else 0.0
    if unknown_data:
        conf = min(conf, CONFIDENCE_OK - 0.01)
    text = " ".join("".join(p.text).split()) + "\n" + "\n".join(" | ".join(r) for t in p.tables for r in _grid(t))
    return {"lines": lines, "confidence": conf, "unknownLabels": list(dict.fromkeys(unknown))[:20], "unknownData": unknown_data,
            "tables": len(p.tables), "text": text.strip()[:8000]}
