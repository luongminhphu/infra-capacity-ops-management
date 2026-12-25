"""Static checks on frontend/index.html — a stray closing tag once pushed the sizing
result out of its column (the result rendered inside the 280px parameter column)."""
import os
from html.parser import HTMLParser
from pathlib import Path

INDEX = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "index.html")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.ancestors = [], [], {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ancestors[a["id"]] = [(t, c) for t, c, _ in self.stack]
        if tag not in VOID:
            self.stack.append((tag, a.get("class") or "", self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
            return
        self.errors.append((tag, self.getpos()[0], self.stack[-1][:3] if self.stack else None))
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def _parse():
    p = _Tree()
    with open(INDEX, encoding="utf-8") as fh:
        p.feed(fh.read())
    return p


def test_index_html_tags_are_balanced():
    p = _parse()
    assert p.errors == [], f"mismatched closing tags: {p.errors[:5]}"
    assert p.stack == [], f"unclosed tags: {p.stack[:5]}"


def test_sizing_result_sits_in_the_main_column():
    anc = _parse().ancestors["sizingResult"]
    classes = [c for _, c in anc]
    assert any("sim-shell" in c.split() for c in classes), "sizingResult must be inside .sim-shell"
    # and the PDF options panel stays inside its dropdown
    pdf = _parse().ancestors["btnSizingPdf"]
    assert any("sz-pdf-panel" in c for _, c in pdf)


def test_views_use_the_shared_ui_helpers():
    """Super app: one component set. Browser alert / prompt / confirm, hand-made downloads and
    hand-made <dialog> elements live in ui.js only (uiAlert, uiPrompt, uiConfirm, uiDownload, uiDialog)."""
    import pathlib
    import re
    js = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "js"
    allowed = {"ui.js"}
    bad = []
    for f in sorted(js.rglob("*.js")):
        if f.name in allowed:
            continue
        src = f.read_text(encoding="utf-8")
        for pat, what in ((r"(?<![\w.])(alert|prompt|confirm)\(", "window dialog"), (r"createObjectURL", "manual download"),
                          (r"createElement\('dialog'\)", "hand-made <dialog>")):
            for m in re.finditer(pat, src):
                line = src.count("\n", 0, m.start()) + 1
                bad.append(f"{f.relative_to(js)}:{line} {what}")
    # Known exceptions: the Ctrl+K palette (entity.js) and the spend editor dialog (spend.js) are their own UX.
    bad = [b for b in bad if not (b.startswith("views/entity.js") or b.startswith("views/spend.js")) or "dialog" not in b]
    assert bad == [], "\n".join(bad)


def test_no_cdn_scripts_and_lazy_modules_exist():
    """Chart.js / lucide ship in frontend/vendor (pinned, works behind App Proxy without Internet);
    every file of a lazy module (routes.js MODULES) exists and is not also loaded eagerly."""
    import re
    root = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
    html = open(INDEX, encoding="utf-8").read()
    srcs = re.findall(r'<script src="([^"]+)"', html)
    assert not [s for s in srcs if s.startswith("http")], srcs
    for s in srcs:
        assert os.path.exists(os.path.join(root, s.split("?")[0])), s
    routes = open(os.path.join(root, "js", "routes.js"), encoding="utf-8").read()
    block = routes[routes.index("const MODULES = {"):routes.index("};", routes.index("const MODULES = {"))]
    lazy = re.findall(r"'([a-z_]+)'", block)
    assert "spend" in lazy and "bom" in lazy
    for name in lazy:
        assert os.path.exists(os.path.join(root, "js", "views", name + ".js")), name
        assert f"js/views/{name}.js" not in html, name


def test_chart_colours_come_from_tokens():
    """Chart colours are CSS tokens read by chartPalette() — no hex literals in the chart code."""
    import re
    js = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js")
    for name in ("views/sizing.js", "views/sizing_result.js", "views/history.js", "views/backup.js", "views/executive.js", "views/capacity.js"):
        src = open(os.path.join(js, name), encoding="utf-8").read()
        assert not re.findall(r"'#[0-9a-fA-F]{6}'", src), name



def test_form_labels_and_file_pickers_follow_master_layout_rules():
    """MASTER §6 “Form, nhãn và độ dài chữ” (skill web-layout): a label holds the field name + unit only —
    “(tuỳ chọn)” goes to the placeholder — and the browser's native file picker ("Choose File", English,
    unstyled) is never shown: uiDropzone or a .btn wrapping a hidden input."""
    import pathlib
    import re
    front = pathlib.Path(__file__).resolve().parents[2] / "frontend"
    files = [front / "index.html", *sorted((front / "js").rglob("*.js"))]
    bad = []
    optional_in_label = re.compile(r"<(label|span)\b[^>]*>[^<]*\(tu[ỳỷ] chọn\)[^<]*</\1>")
    file_input = re.compile(r"<input\b[^>]*type=\"file\"[^>]*>")
    for f in files:
        src = f.read_text(encoding="utf-8")
        rel = f.relative_to(front)
        for m in optional_in_label.finditer(src):
            bad.append(f"{rel}:{src.count(chr(10), 0, m.start()) + 1} label with (tuỳ chọn): {m.group(0)[:60]}")
        for m in file_input.finditer(src):
            tag = m.group(0)
            if not re.search(r"\bhidden\b|class=\"[^\"]*\b(sr-only|hidden)\b", tag):
                bad.append(f"{rel}:{src.count(chr(10), 0, m.start()) + 1} visible native file input: {tag[:60]}")
    assert bad == [], "\n".join(bad)


def test_menu_groups_follow_master_navigation_rules():
    """MASTER §6 (21/11/2026): every menu entry has ≥ 2 tabs, no two tabs share a label, PATH_ALIASES point at real pages,
    and help text is a ⓘ (data-tip),
    never a `title` on an element that cannot take focus (MASTER §7)."""
    import re
    front = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
    routes = open(os.path.join(front, "js", "routes.js"), encoding="utf-8").read()
    app = open(os.path.join(front, "js", "app.js"), encoding="utf-8").read()
    pages = set(re.findall(r"\{ id: '([a-z0-9-]+)'", routes))
    menu = routes[routes.index("const MENU = ["):routes.index("const PATH_ALIASES")]
    entries = re.findall(r"\{ key: '([a-z]+)', label: '([^']+)'.*?tabs: \[(.*?)\] \}", menu, re.S)
    assert len(entries) == 23   # Backup in two, Cài đặt in four (LY), ISO 27001
    labels = []
    for key, _label, tabs in entries:
        ids = re.findall(r"\['([a-z0-9-]+)', '[a-z]*', '([^']+)'\]", tabs)
        assert len(ids) >= 2, f"menu entry {key} has a single tab"
        assert all(i in pages for i, _ in ids), key
        labels += [t for _, t in ids]
    assert {t for t in labels if labels.count(t) > 1} <= {'Tổng quan'}   # the entry name already says which overview
    aliases = routes[routes.index("const PATH_ALIASES"):routes.index("};", routes.index("const PATH_ALIASES"))]
    assert all(t in pages for t in re.findall(r": '([a-z0-9-]+)'", aliases))
    html = open(INDEX, encoding="utf-8").read()
    assert not re.findall(r"<(?:th|span|label)\b[^>]*\stitle=", html)


def test_one_name_per_feature_across_menu_pages_and_inbox():
    """Critique 22/11/2026: a feature keeps one name. A non-first tab's page label is the tab name and its title contains it;
    inbox sources that have their own tab (home cards, alerts, Hỏi ICO) carry that tab name."""
    import re
    from app import inbox
    routes = open(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "routes.js"), encoding="utf-8").read()
    pages = {m.group(1): (m.group(2), m.group(3))
             for m in re.finditer(r"\{ id: '([a-z0-9-]+)'.*?label: '([^']+)', title: '([^']+)'", routes, re.S)}
    menu = routes[routes.index("const MENU = ["):routes.index("const PATH_ALIASES")]
    tabs = {}
    for _key, entry in re.findall(r"\{ key: '([a-z]+)', label: '[^']+'.*?tabs: \[(.*?)\] \}", menu, re.S):
        for i, (pid, tab) in enumerate(re.findall(r"\['([a-z0-9-]+)', '[a-z]*', '([^']+)'\]", entry)):
            tabs[pid] = tab
            if i:
                label, title = pages[pid]
                assert label == tab and tab.lower() in title.lower(), (pid, label, title, tab)
    own_tab = {"datastore": "infra-ds", "snapshot": "infra-snap", "alarm": "infra-alarm", "health": "infra-health",
               "storage": "infra-storage", "hardware": "hardware", "config": "infra-config", "lifecycle": "infra-lifecycle",
               "contention": "cap-contention", "dr": "bk-dr", "xcheck": "assets-xcheck", "endpoint": "infra-endpoint"}
    assert {s: inbox.SOURCE_LABELS[s] for s in own_tab} == {s: tabs[p] for s, p in own_tab.items()}


def test_status_pills_use_master_words():
    """MASTER §3: a pill with a level tone (ok / warn / bad / crit) carries only AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG.
    The reason goes to a ⓘ (3rd argument) or a muted line; a non-status label is a uiTag. Scans literal calls
    `uiPill('<tone>', '<text>'`, `{ cls: '<tone>', text: '<text>' }`, map entries `key: ['<tone>', '<text>'...]` and
    `{ cls: '<tone>', label: '<text>' }`; labels passed through variables (wrappers `bkPill` / `spPill`) are not caught."""
    import pathlib
    import re
    js = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "js"
    words = {"AN TOÀN", "THEO DÕI", "CẢNH BÁO", "VƯỢT NGƯỠNG"}
    pats = (r"uiPill\('(?:ok|warn|bad|crit)',\s*(['`])(.*?)\1", r"cls:\s*'(?:ok|warn|bad|crit)',\s*text:\s*(['`])(.*?)\1",
            r"\w+:\s*\[\s*'(?:ok|warn|bad|crit)',\s*(['`])(.*?)\1", r"cls:\s*'(?:ok|warn|bad|crit)',\s*label:\s*(['`])(.*?)\1",
            r"cls:\s*'(?:ok|warn|bad|crit)',\s*word:\s*(['`])(.*?)\1")
    skip = {"ok", "warn", "bad", "crit", "info", "na", "●", "≠"}   # tone lists (`hot: ['crit', 'bad']`) and xcheck glyph cells
    # Pending a product decision (T-41): spend_* contract / payment states and backup.js job outcomes keep free labels in maps.
    held = lambda f, i: i >= 2 and (f.name.startswith("spend") or f.name == "backup.js")
    bad = []
    for f in sorted(js.rglob("*.js")):
        src = f.read_text(encoding="utf-8")
        for i, pat in enumerate(pats):
            for m in re.finditer(pat, src):
                if m.group(2) not in words and m.group(2) not in skip and not held(f, i):
                    bad.append(f"{f.relative_to(js)}:{src.count(chr(10), 0, m.start()) + 1} {m.group(2)!r}")
    assert bad == [], "\n".join(bad)


def test_license_engine_texts_stay_hashed_display_is_vietnamese():
    """assess.py texts are part of result_hash (saved snapshots must recompute to the same hash): only the display changes."""
    import pathlib
    from app.licensing.assess import display_text
    assert display_text("Rule 'WS' v1 chưa được xác minh (needs_verification).") == "Quy tắc 'WS' v1 chưa được xác minh."
    assert display_text("bằng chứng (confidence medium/low) — xác nhận hoặc override.") == \
        "bằng chứng (độ tin cậy trung bình / thấp) — xác nhận hoặc ghi đè thủ công."
    src = (pathlib.Path(__file__).resolve().parents[1] / "app" / "licensing" / "assess.py").read_text(encoding="utf-8")
    assert "(needs_verification)" in src and "override thủ công" in src


def test_routes_callif_targets_are_defined_in_loaded_scripts():
    """callIf() silently ignores a missing function — a renamed render function would leave a blank page."""
    import re
    js = os.path.join(os.path.dirname(INDEX), "js")
    with open(INDEX, encoding="utf-8") as fh:
        eager = re.findall(r'<script src="(js/[^"?]+)', fh.read())
    with open(os.path.join(js, "routes.js"), encoding="utf-8") as fh:
        routes = fh.read()
    mods = {k: re.findall(r"'(\w+)'", v) for k, v in re.findall(r"^  (\w+): \[([^\]]*)\]", routes.split("const MODULES")[1].split("};")[0], re.M)}

    def defined(files):
        src = ""
        for f in files:
            with open(os.path.join(os.path.dirname(INDEX), f), encoding="utf-8") as fh:
                src += fh.read()
        return src

    base = defined(eager)
    missing = []
    for line in routes.splitlines():
        names = re.findall(r"callIf\('(\w+)'", line)
        if not names:
            continue
        used = set(re.findall(r"module: '(\w+)'|uiRequire\('(\w+)'\)", line))
        src = base + defined(f"js/views/{f}.js" for u in used for m in u if m for f in mods.get(m, []))
        for n in names:
            if not re.search(rf"(function\s+{n}\b|(?:const|let|var)\s+{n}\b|window\.{n}\s*=)", src):
                missing.append(n)
    assert not missing, f"callIf targets without a definition: {missing}"


def test_lucide_subset_has_every_icon_the_frontend_uses():
    """index.html loads the icon subset (vendor/tools/build-lucide-subset.js); an icon missing from it renders as nothing."""
    import glob
    import json
    import re
    root = os.path.join(os.path.dirname(INDEX))
    assert "lucide-subset-" in open(INDEX, encoding="utf-8").read()
    sub = open(glob.glob(os.path.join(root, "vendor", "lucide-subset-*.js"))[0], encoding="utf-8").read()
    have = set(json.loads(re.search(r"var icons = (\{.*\});", sub).group(1)))
    used = set()
    for f in [INDEX, *glob.glob(os.path.join(root, "js", "**", "*.js"), recursive=True)]:
        src = open(f, encoding="utf-8").read()
        used |= set(re.findall(r'data-lucide="([a-z0-9-]+)"', src))
        if f.endswith("routes.js"):
            used |= set(re.findall(r"\bicon: '([a-z0-9-]+)'", src))
    used |= {"thumbs-up", "thumbs-down", "box", "arrow-up-right"}   # icons chosen at run time (build script EXTRA)
    assert used - have == set()


def test_chart_is_only_created_through_the_lazy_helper():
    """Chart.js loads on demand (MODULES.chart): `new Chart(` is allowed only inside ui.js::uiChart."""
    import glob
    import re
    root = os.path.join(os.path.dirname(INDEX))
    assert "chart-4" not in open(INDEX, encoding="utf-8").read()
    bad = []
    for f in glob.glob(os.path.join(root, "js", "**", "*.js"), recursive=True):
        if f.endswith(os.path.join("js", "ui.js")):
            continue
        if re.search(r"new Chart\(|typeof Chart\b", open(f, encoding="utf-8").read()):
            bad.append(os.path.relpath(f, root))
    assert bad == []


def test_echarts_is_only_initialised_through_the_lazy_helper():
    """ECharts loads on demand (MODULES.echarts): `echarts.init(` only inside ui.js::uiEChart, never in index.html."""
    import glob
    import re
    root = os.path.dirname(INDEX)
    assert "echarts" not in open(INDEX, encoding="utf-8").read()
    bad = [os.path.relpath(f, root) for f in glob.glob(os.path.join(root, "js", "**", "*.js"), recursive=True)
           if not f.endswith(os.path.join("js", "ui.js")) and re.search(r"echarts\.init\(|typeof echarts\b", open(f, encoding="utf-8").read())]
    assert bad == []
    assert glob.glob(os.path.join(root, "vendor", "echarts-5.5.1.min.js")) and os.path.exists(os.path.join(root, "vendor", "LICENSE-echarts.txt"))


def test_dialog_message_line_id_is_unique():
    """The detail pane once reused the dialog's message id: dialog errors landed in the pane behind it."""
    js = "".join(f.read_text(encoding="utf-8") for f in (Path(INDEX).parent / "js").rglob("*.js"))
    assert js.count('id="spDialogMsg"') == 1 and js.count('id="spPaneMsg"') == 1


def test_top_level_names_are_unique_across_scripts():
    """Classic scripts share one scope: a const declared twice stops the second file, a function declared twice replaces the first."""
    import re
    from collections import Counter
    js = Path(INDEX).parent / "js"
    names = Counter(n for f in [*js.glob("*.js"), *(js / "views").glob("*.js")] if "worker" not in f.name
                    for n in re.findall(r"^(?:async )?(?:function\*?|const|let|class) ([\w$]+)", f.read_text(encoding="utf-8"), re.M))
    assert [n for n, c in names.items() if c > 1] == []
