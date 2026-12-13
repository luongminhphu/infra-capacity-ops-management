"""Micro-benchmark of excel_style._write_rows against the per-cell styling it replaced (P1a). Run: cd backend && python scripts/bench_write_rows.py"""
import sys, time, statistics, datetime as dt
sys.path.insert(0, ".")
from openpyxl import Workbook
from openpyxl.styles import Alignment
from app import excel_style as es
def old(ws, row, header, rows, fmts=None, wrap_cols=()):
    body_font = es._font(10); aligns = {w: Alignment(vertical="top", wrap_text=w) for w in (False, True)}
    for i, r in enumerate(rows, 1):
        for j, v in enumerate(r, 1):
            c = es.guard_formula(ws.cell(row=row + i, column=j, value=v), v)
            c.font = body_font; c.alignment = aligns[j in wrap_cols]
            if fmts and j in fmts: c.number_format = fmts[j]
rows = [[f"vm-{i}", i, i * 1.5, "10.0.0.%d" % (i % 250), "note " * 3, dt.datetime(2026, 1, 1), i % 7, "ok", "x", 0.5, "cl", "ds", "y", 3, "z"] for i in range(20000)]
for name, fn in (("old", old), ("new", es._write_rows)):
    ts = []
    for _ in range(5):
        ws = Workbook().active; t = time.perf_counter(); fn(ws, 1, ["h"] * 15, rows, {10: "0.0%"}, (5,)); ts.append(time.perf_counter() - t)
    print(name, round(statistics.median(ts), 2), "s")
