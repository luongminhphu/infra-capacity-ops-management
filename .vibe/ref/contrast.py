"""WCAG contrast of real token pairs in frontend/css/tokens.css (both themes). usage: python3 .vibe/ref/contrast.py"""
import re, sys, pathlib
css = pathlib.Path(__file__).resolve().parents[2].joinpath("frontend/css/tokens.css").read_text()
def block(sel):
    m = re.search(re.escape(sel) + r"\{(.*?)\n\}", css, re.S); return dict(re.findall(r"(--[\w-]+):([^;]+);", m.group(1)))
themes = {"dark": block(':root,[data-theme="dark"]'), "light": block('[data-theme="light"]')}
def rgb(v, t):
    v = v.strip()
    m = re.match(r"var\((--[\w-]+)\)", v)
    if m: return rgb(t[m.group(1)], t)
    if v.startswith("#"): v = v[1:]; return tuple(int(v[i:i+2], 16) for i in (0, 2, 4)) + (1.0,)
    m = re.match(r"rgba?\(([\d.]+),([\d.]+),([\d.]+)(?:,([\d.]+))?\)", v.replace(" ", ""))
    return (float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4) or 1))
def over(fg, bg): a = fg[3]; return tuple(fg[i]*a + bg[i]*(1-a) for i in range(3)) + (1.0,)
def lum(c):
    f = lambda x: (x/255/12.92) if x/255 <= .03928 else ((x/255+.055)/1.055)**2.4
    return .2126*f(c[0]) + .7152*f(c[1]) + .0722*f(c[2])
def ratio(a, b): x, y = sorted((lum(a), lum(b)), reverse=True); return (x+.05)/(y+.05)
bad = 0
def row(theme, label, fg, bg, need):
    global bad
    t = themes[theme]; B = rgb(t[bg], t) if bg in t else rgb(bg, t)
    if B[3] < 1: B = over(B, rgb(t["--bg-surface"], t))
    F = rgb(t[fg], t) if fg in t else rgb(fg, t)
    if F[3] < 1: F = over(F, B)
    r = ratio(F, B); ok = r >= need; bad += not ok
    print(f"{theme:5} {label:46} {r:6.2f} (>= {need}) {'OK' if ok else 'FAIL'}")
for th in themes:
    grounds = ["--bg-app", "--bg-surface", "--bg-surface-2", "--bg-elevated", "--selected-bg"]
    for fg in ["--text-primary", "--text-secondary", "--text-tertiary", "--text-brand"]:
        for bg in grounds: row(th, f"{fg} on {bg}", fg, bg, 4.5)
    for s in ["ok", "warn", "bad", "crit"]:
        row(th, f"--status-{s} on --status-{s}-bg", f"--status-{s}", f"--status-{s}-bg", 4.5)
        row(th, f"--status-{s} on --bg-surface", f"--status-{s}", "--bg-surface", 4.5)
        row(th, f"--status-{s} on --bg-surface-2", f"--status-{s}", "--bg-surface-2", 4.5)
    row(th, "--status-warn-glyph on --bg-surface (glyph)", "--status-warn-glyph", "--bg-surface", 3)
    row(th, "--status-crit-ink on --status-crit-solid", "--status-crit-ink", "--status-crit-solid", 4.5)
    for b in ["--btn-primary-bg", "--btn-primary-bg-hover", "--btn-primary-bg-pressed"]: row(th, f"--btn-primary-fg on {b}", "--btn-primary-fg", b, 4.5)
    for b in ["--btn-secondary-bg", "--btn-secondary-bg-hover"]: row(th, f"--btn-secondary-fg on {b}", "--btn-secondary-fg", b, 4.5)
    row(th, "--btn-ghost-fg on --bg-surface", "--btn-ghost-fg", "--bg-surface", 4.5)
    row(th, "--field-fg on --field-bg", "--field-fg", "--field-bg", 4.5)
    row(th, "--field-placeholder on --field-bg", "--field-placeholder", "--field-bg", 4.5)
    for g in ["--bg-app", "--bg-surface", "--bg-surface-2"]:
        row(th, f"--field-border on {g}", "--field-border", g, 3)
    row(th, "--field-border-focus on --field-bg", "--field-border-focus", "--field-bg", 3)
    row(th, "--focus-ring on --bg-surface", "--focus-ring", "--bg-surface", 3)
    row(th, "--chart-s1 on --bg-surface (graphic)", "--chart-s1", "--bg-surface", 3)
    row(th, "--chart-s2 on --bg-surface (graphic)", "--chart-s2", "--bg-surface", 3)
    row(th, "--chart-s3 on --bg-surface (graphic)", "--chart-s3", "--bg-surface", 3)
    for g in ["--bg-surface", "--bg-surface-2"]:
        row(th, f"--accent on {g}", "--accent", g, 4.5)
    row(th, "--danger-fg on --bg-surface", "--danger-fg", "--bg-surface", 4.5)
    # P-12 heatmap: ink on --chart-seq-n cells (text 4.5); bullet: ink fill vs surface ring, ring vs budget segment (graphic 3)
    # ink chosen per level (css .sr-hm-n): light 1-3 text-primary, 4-5 bg-app; dark 1-2 text-primary, 3-5 bg-app
    for n in range(1, 6):
        fg = "--text-primary" if n <= (3 if th == "light" else 2) else "--bg-app"
        row(th, f"{fg} on --chart-seq-{n} (heatmap cell)", fg, f"--chart-seq-{n}", 4.5)
    row(th, "--text-primary on --bg-surface (bullet fill vs ring)", "--text-primary", "--bg-surface", 3)
    for s in ["--chart-s1", "--chart-s2"]:
        row(th, f"--bg-surface on {s} (bullet ring vs segment)", "--bg-surface", s, 3)
print("FAIL:", bad); sys.exit(1 if bad else 0)
