"""TCO of a solution option over the case period (docs/design/solution-quotes.md S3) — pure functions, VND.

Owner decisions 23/11/2026: costs come from the vendor quotes, licences and support only (no power / rack / operations);
one exchange rate for the whole case.

Year by year:
- the quote lines are paid in year 1 (hardware, perpetual licences, one-off services, and support / subscriptions bought
  for their term);
- a support / subscription line of T months covers ⌈T/12⌉ years; afterwards it is renewed every year at its yearly price
  (amount ÷ T × 12) — shortcut: same price at renewal, no uplift; enter a support line with the renewal price when known;
- hypervisor licence per core (or socket) per year when the option does not take it from the quote (sizing_advisory._license);
- Windows Server Datacenter: every physical core of every host once (≥ 8 per CPU, ≥ 16 per host), 2-core packs, one-off.
The lines of the host configuration scale with the option's host count (2 servers quoted, 3 planned → × 1,5)."""
import math
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from .. import platforms, sizing_advisory
from ..licensing.rules import WS_DEFAULT_PARAMS
from ..shared.text import vn_g

ONE_OFF = ("hw", "sw", "service")
TERMED = ("support", "subscription")


def hypervisor_license(platform: str, sockets: int, cores_per_socket: int, hosts: int, price_year: Optional[float]) -> Dict[str, Any]:
    """Units (cores, or sockets for socket-licensed platforms) with the vendor minimums, and the yearly cost."""
    pf = platforms.PLATFORMS[platform]
    r = {"profile": {"sockets": sockets, "coresPerSocket": cores_per_socket, "cores": sockets * cores_per_socket}, "hostsTotal": hosts}
    p = SimpleNamespace(platform=platform, license_min_cores_per_socket=pf["license_min_per_socket"], license_price_per_core=price_year)
    return sizing_advisory._license(r, p)


def windows_datacenter_packs(sockets: int, cores_per_socket: int, hosts: int) -> int:
    """2-core packs of Windows Server Datacenter for every host: max(cores, 8 × CPU, 16) per host (licensing/rules)."""
    per_host = max(sockets * cores_per_socket, sockets * WS_DEFAULT_PARAMS["min_cores_per_proc"], WS_DEFAULT_PARAMS["min_cores_per_host"])
    return math.ceil(per_host / 2) * hosts


def schedule(lines: List[Dict[str, Any]], years: int, license_year: float = 0.0, one_off_extra: float = 0.0) -> Dict[str, Any]:
    """lines: [{amount (VND, already scaled), costClass, termMonths}] → yearly rows and totals.
    license_year: hypervisor licence every year; one_off_extra: Windows packs and other one-off costs in year 1."""
    rows = []
    cum = 0.0
    capex = sum(ln["amount"] for ln in lines if ln["costClass"] in ONE_OFF) + one_off_extra
    termed = [ln for ln in lines if ln["costClass"] in TERMED]
    for y in range(1, years + 1):
        first = sum(ln["amount"] for ln in termed) if y == 1 else 0.0
        renew = 0.0
        for ln in termed:
            t = ln.get("termMonths") or 12
            if y > math.ceil(t / 12):
                renew += ln["amount"] * 12 / t
        total = (capex if y == 1 else 0.0) + first + renew + license_year
        cum += total
        rows.append({"year": y, "oneOff": capex if y == 1 else 0.0, "termed": first + renew, "license": license_year,
                     "total": total, "cumulative": cum})
    return {"years": years, "capex": capex, "yearly": rows, "tco": cum,
            "recurring": rows[-1]["total"] if rows else 0.0}                  # the last year: what keeps running


def ty(v: float) -> str:
    """VND amount for a sentence: "3,3 tỷ" / "850 tr"."""
    return f"{vn_g(round(v / 1e9, 2))} tỷ" if abs(v) >= 1e9 else f"{vn_g(round(v / 1e6, 1))} tr"


def compare(options: List[Dict[str, Any]], vm_count: int, vcpu: float, years: int) -> Dict[str, Any]:
    """options: [{label, level, tco (None = not priced), why (why it is not enough), scope (what its TCO covers)}] →
    per-option ratios and gap to the chosen one, the chosen option (cheapest among those enough for the whole period, level
    ok) and the conclusion. A CẢNH BÁO option is short today; a THEO DÕI option needs more hosts before the end and its TCO
    does not include them — neither is ever "the cheapest". The sentence says what the choice costs against a cheaper option
    that is not enough, and when the options do not price the same scope (licence / Windows in one, not in another)."""
    priced = [o for o in options if o.get("tco") is not None]
    able = [o for o in priced if o.get("level") == "ok"]
    best = min(able, key=lambda o: o["tco"]) if able else None
    out = {}
    for o in priced:
        out[o["label"]] = {"perVmMonth": o["tco"] / vm_count / (12 * years) if vm_count else None,
                           "perVcpu": o["tco"] / vcpu if vcpu else None,
                           "vsBest": o["tco"] - best["tco"] if best else None,
                           "vsBestPct": (o["tco"] / best["tco"] - 1) * 100 if best and best["tco"] else None}
    if best is None:
        text = (f"Chưa có phương án nào vừa đủ năng lực cả {years} năm vừa có giá — TCO của phương án THEO DÕI chưa gồm host mở rộng."
                if priced else "Chưa tính được TCO — gắn báo giá hãng (và tỷ giá nếu báo giá bằng USD).")
    else:
        b = best["label"]
        text = (f"Phương án {b} là phương án duy nhất đủ {years} năm" if len(able) == 1
                else f"Phương án {b} có TCO {years} năm thấp nhất trong {len(able)} phương án đủ cả kỳ")
        headline = text + f" (TCO {ty(best['tco'])})."
        cheaper = sorted((o for o in priced if o["tco"] < best["tco"]), key=lambda o: o["tco"])
        detail = []
        if cheaper:
            detail.append("Đắt hơn " + ", ".join(f"{o['label']} {ty(best['tco'] - o['tco'])}" + (f" ({o['why']})" if o.get("why") else "")
                                                for o in cheaper) + ".")
        if len({o.get("scope") or "" for o in priced}) > 1:
            detail.append("Phạm vi chi phí khác nhau: " + "; ".join(f"{o['label']} {o.get('scope') or 'chỉ báo giá'}" for o in priced) + ".")
        return {"best": best["label"], "byLabel": out, "headline": headline, "detail": " ".join(detail),
                "text": " ".join([headline, *detail]), "able": len(able), "total": len(options)}
    return {"best": None, "byLabel": out, "text": text, "headline": text, "detail": "", "able": len(able), "total": len(options)}
