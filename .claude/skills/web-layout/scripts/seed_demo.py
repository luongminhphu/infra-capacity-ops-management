#!/usr/bin/env python3
"""Seed a running ICO demo with the non-Chi-phí data the list -> detail pages need (Dell OME, ServiceDesk Plus, systems, rollout plans, thresholds).

usage, in this order (the quote requests and projects come from seed_spend.py):
  1. ICO_PASS='<admin password>' bash .claude/skills/web-layout/scripts/run_demo.sh   # background; wait until the vCenter sync has finished
  2. ICO_PASS='<admin password>' python3 .claude/skills/web-layout/scripts/seed_demo.py [--url http://localhost:8765] [--user admin]
  3. ICO_PASS='<admin password>' python3 .claude/skills/web-layout/scripts/seed_spend.py [--url ...]

Only the public API, only the standard library. Safe to run again: each record is looked up by name / key first.
Sources are created in demo mode (Cài đặt → Nguồn dữ liệu) and read once; ServiceDesk Plus gives 5 requests in the default filter
(`status=review`) and 60 parsed ones outside it (deep links to an item that is not in the filtered list); one retired system gives `#/systems?id=<id>` outside the list (id 5 in a fresh demo).
Thresholds: the demo estate is well inside the default limits, so `#/capacity/compliance` has only info-level findings; the default policy is read
first and only cpu_overcommit_max = 2 and ram_overcommit_max = 0.6 are changed (the other settings are left as they are), which gives it >= 2
findings above info level.
"""
import argparse
import datetime as dt
import os
import sys

from seed_spend import Api

TODAY = dt.date.today()
OWNER = {"ownerEmail": "khoi.nguyen@example.vn", "ownerName": "Nguyễn Minh Khôi"}


def source(a, kind, key, name):
    """Create the demo source when absent, read it while it has no data; returns the source id."""
    row = next((x for x in a.get("/api/admin/sources")["items"] if x["kind"] == kind and x["key"] == key and x.get("id")), None)
    row = row or a.post("/api/admin/sources", {"kind": kind, "key": key, "name": name, "demo": True})
    return row["id"]


def read(a, sid):
    res = a.post(f"/api/admin/sources/{sid}/sync")
    if not res["ok"]:
        sys.exit(f"Đồng bộ nguồn {sid} lỗi: {res['error']}")


def systems(a):
    """>= 4 active systems, each with VMs, the first new one with an owner (the demo already has two)."""
    have = {x["name"]: x for x in a.get("/api/systems", status="active")["items"]}
    free = iter([v["ciId"] for v in a.get("/api/systems/coverage")["items"]])
    for n, crit, extra in (("Hệ thống nội bộ A (demo)", 3, OWNER), ("Hệ thống nội bộ B (demo)", 4, {})):
        s = have.get(n) or a.post("/api/systems", {"name": n, "criticality": crit, **extra})
        if not s.get("vmCount"):
            a.post(f"/api/systems/{s['id']}/members", {"ciIds": [next(free) for _ in range(3)]})


def thresholds(a):
    """Tighten the two overcommit limits (idempotent: skipped when already set); everything else of the policy is kept."""
    want = {"cpu_overcommit_max": 2, "ram_overcommit_max": 0.6}
    cur = a.get("/api/settings")
    if any(cur.get(k) != v for k, v in want.items()):
        a.put("/api/settings", want)


def retired(a):
    """One retired system: outside the default list (status=active), so `#/systems?id=<its id>` is a deep link to an item that is not listed."""
    n = "Hệ thống đã ngừng (demo)"
    if not any(x["name"] == n for x in a.get("/api/systems", status="retired")["items"]):
        a.put(f"/api/systems/{a.post('/api/systems', {'name': n, 'criticality': 4})['id']}", {"status": "retired"})


def rollout(a):
    """Two plans: the first is closed so its hosts are free for the second (a host lies in one running plan only)."""
    params = {"startDate": TODAY.isoformat(), "weekdays": [0, 1, 2, 3, 4], "startTime": "22:00", "endTime": "05:00"}
    have = {p["title"]: p for p in a.get("/api/rollout")["items"]}
    t1, t2 = "Nâng cấp ESXi đợt 1 (demo)", "Nâng cấp ESXi và firmware (demo)"
    if t1 not in have:
        a.post(f"/api/rollout/{a.post('/api/rollout', {'title': t1, 'scope': 'esxi', 'params': params})['id']}/close")
    if t2 not in have:
        a.post("/api/rollout", {"title": t2, "scope": "both", "params": params})


def counts(a):
    return {
        "OME (#/health/servers)": len(a.get("/api/hardware")["items"]),
        "demand, bộ lọc mặc định": len(a.get("/api/itsm/requests")["items"]),
        "demand, ngoài bộ lọc (parsed)": len(a.get("/api/itsm/requests", status="parsed")["items"]),
        "systems": len(a.get("/api/systems", status="active")["items"]),
        "ransomware": len(a.get("/api/ransomware")["systems"]),
        "rollout": len(a.get("/api/rollout")["items"]),
        "quote": len(a.get("/api/spend/quotes")),
        "renovation": len(a.get("/api/spend/renovations")),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", default="http://localhost:8765")
    ap.add_argument("--user", default="admin")
    args = ap.parse_args()
    password = os.environ.get("ICO_PASS")
    if not password:
        sys.exit("Đặt ICO_PASS = mật khẩu admin của demo.")
    a = Api(args.url)
    a.call("POST", "/api/auth/login", {"username": args.user, "password": password})
    ome, sdp = source(a, "ome", "ome-demo", "Dell OME (demo)"), source(a, "sdp", "sdp-demo", "ServiceDesk Plus (demo)")
    if not a.get("/api/hardware")["items"]:
        read(a, ome)
    if not a.get("/api/itsm/requests", status="all")["items"]:
        read(a, sdp)
    systems(a)
    retired(a)
    rollout(a)
    thresholds(a)
    for k, v in counts(a).items():
        print(f"{k:<34}{v}")


if __name__ == "__main__":
    main()
