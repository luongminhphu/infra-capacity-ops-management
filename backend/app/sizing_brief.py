"""Data of the short Sizing proposal (S-02): one pure function that turns a sizing result — already passed through
`report_view.customer_view` and `report_sizing_full._apply_report_options` (without `sections`) — into every number
the pages print. Nothing is re-scored: hosts, licence units, TCO and failure levels come from the engine rows; the
only own rules are "which candidate is cheapest / has the fewest licences" and which optimisation cards have real numbers.
Cards are built from the findings that are still in the result, so a finding hidden in the report options leaves no card.
Figures follow `report_pdf.svg_as_is_to_be` (kind computed with `labels` and `unit`)."""
from typing import Any, Dict, List, Optional

from .shared.text import vn_g, vn_num
from .shared.money import money_txt
from .sizing import _ram_label, cheapest, no_fit
from .sizing_advisory import SIZE_BUCKETS

ROLE_LABEL = {"recommended": "Đề xuất", "cheapest": "Rẻ nhất", "fewestLicense": "Ít license nhất"}
FIG_LABELS = ["Phương án đề xuất", "Phương án thay thế"]
CARD_LABELS = {"meaning": "Tình hình", "impact": "Lợi ích", "action": "Cần cân nhắc", "timeframe": None}
# What the person reading should know if an assumption is wrong: only these three have a sweep in `analysis.sensitivity`.
SENSITIVE = {"growth": ("growth", "up", "Nếu tăng trưởng đạt {x}% (thay vì {cur}%)"),
             "cpuShare": ("cpuRatio", "down", "Nếu chỉ chia sẻ {x} vCPU / thread (thay vì {cur})"),
             "safety": ("maxUtil", "down", "Nếu chỉ dùng tối đa {x}% mỗi host (thay vì {cur}%)")}


def _cfg(p: Dict[str, Any]) -> str:
    return f"{int(p['sockets'])}×{int(p['coresPerSocket'])} core · {_ram_label(p['ramGB'])} RAM"


def _tco(r: Dict[str, Any]) -> Optional[float]:
    return r["advisory"]["costs"]["tco"]


def _level(r: Dict[str, Any]) -> str:
    """A3: below N+x -> VƯỢT NGƯỠNG; at the limit or little room to grow -> THEO DÕI; else AN TOÀN."""
    return "crit" if not r["failure"]["ok"] else "warn" if r.get("tight") else "ok"


def _column(r: Dict[str, Any], roles: List[str]) -> Dict[str, Any]:
    p, f, lic = r["profile"], r["failure"], r["advisory"]["license"]
    return {"key": r["key"], "name": p["name"], "roles": roles, "roleLabels": [ROLE_LABEL[x] for x in roles], "config": _cfg(p),
            "hosts": r["hostsTotal"], "tco": _tco(r), "budget": r["budget"], "licenseTotal": lic["coresTotal"], "licenseUnit": lic["unit"],
            "cpuFailPct": f["cpuPct"], "ramFailPct": f["ramPct"], "failOk": f["ok"], "level": _level(r),
            "extraVms": r["spare"]["extraAvgVms"], "noFit": no_fit(r)}


def _res_level(pct: Optional[float], params: Dict[str, Any]) -> Optional[str]:
    """Level of one resource after losing the redundant hosts: over the target = crit; at the planned maximum (the
    engine's `atLimit` margin) = warn."""
    if pct is None:
        return None
    margin = params["advisory"].get("failover_margin_pct", 2.0)
    return "crit" if pct > 100.0 + 1e-6 else "warn" if pct >= params["max_util_pct"] - margin else "ok"


def _scope(best: Dict[str, Any]) -> Optional[str]:
    """What the TCO figure contains: all parts, or licence / hardware only (printed as such, never as the full cost)."""
    c = best["advisory"]["costs"]
    if c["tco"] is None:
        return None
    if c["hardware"] is not None and c["license"] is not None:
        return f"Chi phí {c['years']} năm"
    return f"Chỉ license {c['years']} năm" if c["hardware"] is None else f"Chỉ phần cứng {c['years']} năm"


def _basis_label(result: Dict[str, Any], best: Dict[str, Any]) -> str:
    return {"tco": f"TCO {best['advisory']['costs']['years']} năm", "budget": "chi phí phần cứng",
            "cores": f"số {best['advisory']['license']['unit']} license"}[result["costBasis"]]


def ranking_rule(result: Dict[str, Any], best: Dict[str, Any]) -> str:
    """The order the engine ranks the options in (`sizing._rank_key`), as the reports print it."""
    label = _basis_label(result, best)
    return "Thứ tự chọn: " + (f"{label} thấp nhất → ít host nhất → không sát ngưỡng → điểm tổng hợp cao nhất."
                              if result["params"].get("optimize_for") == "cost"
                              else f"ít host nhất → không sát ngưỡng → {label} thấp nhất → điểm tổng hợp cao nhất.")


def _options(result: Dict[str, Any], rows: List[Dict[str, Any]], best: Dict[str, Any]) -> Dict[str, Any]:
    cands = [r for r in rows if not r.get("suggested") and r["hostsTotal"]]
    basis = result["costBasis"]
    sel = result.get("selection") or {}
    # roles go by row (two profiles may share a key); an option that cannot hold the biggest VM or fails N+x is never "cheapest"
    elig = [r for r in cands if r is best or (r["failure"]["ok"] and not no_fit(r))]
    roles: Dict[int, List[str]] = {id(best): ["recommended"]}
    cheap = cheapest(elig, best, basis) if basis in ("tco", "budget") and len(elig) > 1 else None
    if cheap is not None:
        roles.setdefault(id(cheap), []).append("cheapest")
    if len(elig) > 1:
        few = min(elig, key=lambda r: (r["advisory"]["license"]["coresTotal"], r is not best, r["profile"]["name"]))
        roles.setdefault(id(few), []).append("fewestLicense")
    cols = [_column(r, roles[id(r)]) for r in cands if id(r) in roles]
    cols.sort(key=lambda c: "recommended" not in c["roles"])
    unit = best["advisory"]["license"]["unit"]
    note = None
    if sel.get("manual"):
        note = f"Phương án được chọn theo yêu cầu: {best['profile']['name']}, {vn_num(best['hostsTotal'])} host"
        if sel.get("changedHosts"):
            note += f" (tính toán {vn_num(sel['hostsComputed'])} host, thêm dư địa)"
    return {"columns": cols, "basis": basis, "basisLabel": _basis_label(result, best), "cheapestShown": cheap is not None,
            "basisNote": result.get("costBasisNote") or ("" if basis != "cores" else "Chưa có giá phần cứng — so theo số host và license."),
            "rule": ranking_rule(result, best), "why": result["recommendation"].get("why") or "", "selectionNote": note, "licenseUnit": unit}


def waterfall(demand: Dict[str, Any], params: Dict[str, Any], best: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Host units, in the order the engine computes them (size_profile): demand -> growth -> safety zone -> round up ->
    + redundancy -> `min_hosts` floor -> forced count. The resource with the larger raw need is the one shown."""
    calc = best["calc"]
    cpu_raw, ram_raw = calc["cpuHostsRaw"], calc["ramHostsRaw"]
    if cpu_raw is None or ram_raw is None:
        return None
    use_cpu = cpu_raw >= ram_raw
    res, raw = ("CPU", cpu_raw) if use_cpu else ("RAM", ram_raw)
    # raw = planned / (one-host capacity at the target); the same denominator with the safety zone removed gives the earlier steps
    planned = demand["vcpuPlanned"] if use_cpu else demand["ramPlannedGB"]
    now = demand["vcpu"] if use_cpu else demand["ramGB"]
    one = raw / planned if planned else 0.0
    util = max(0.05, min(1.0, params["max_util_pct"] / 100.0))
    steps = [{"key": "demand", "label": f"Nhu cầu {res} hiện tại", "value": now * one * util},
             {"key": "growth", "label": f"+{vn_g(params['growth_pct'])}% tăng trưởng", "value": planned * one * util},
             {"key": "safety", "label": f"Vùng an toàn {vn_g(100 - params['max_util_pct'])}% (mỗi host dùng tối đa {vn_g(params['max_util_pct'])}%)",
              "value": raw},
             {"key": "round", "label": "Làm tròn lên số host nguyên", "value": best["hostsBase"]}]
    total = best["hostsBase"]
    red = best["redundancy"]
    if red:
        total += red
        steps.append({"key": "redundancy", "label": f"+{red} host dự phòng khi mất host", "value": total})
    if params["min_hosts"] > total:
        total = int(params["min_hosts"])
        steps.append({"key": "floor", "label": f"Tối thiểu {vn_num(total)} host", "value": total})
    if best["hostsTotal"] != total:
        steps.append({"key": "override", "label": "Người lập chọn thêm host", "value": best["hostsTotal"]})
    return {"resource": res, "unit": "host", "steps": steps, "cpuHostsRaw": cpu_raw, "ramHostsRaw": ram_raw, "hosts": best["hostsTotal"]}


STEP_LABEL = {"demand": "Nhu cầu hiện tại", "round": "Làm tròn lên", "override": "Người lập thêm"}


def chart_steps(w: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Bars of `svg_waterfall` for `waterfall()`: short labels, then the installed total."""
    steps = [{**s, "label": STEP_LABEL.get(s["key"], s["label"].split(" (")[0].replace(" khi mất host", ""))} for s in w["steps"]]
    return steps + [{"key": "total", "label": "Lắp đặt", "value": w["hosts"]}]


def _first_worse(sens: Dict[str, Any], name: str, direction: str, base: int):
    """(x, hosts) of the first sweep point past the current value (up / down) that needs more hosts than `base` (the
    proposed count, which may be above the computed one); None when none does."""
    s = next((s for s in sens["series"] if s["name"] == name), None)
    if s is None or sens["current"] not in sens["x"]:
        return None, None
    xs, cur = sens["x"], sens["x"].index(sens["current"])
    idx = range(cur + 1, len(xs)) if direction == "up" else range(cur - 1, -1, -1)
    hit = next((i for i in idx if s["hosts"][i] > base), None)
    return (xs[hit], s["hosts"][hit]) if hit is not None else (None, base)


def _assumptions(params: Dict[str, Any], a: Dict[str, Any], best: Dict[str, Any]) -> List[Dict[str, Any]]:
    ht = max(1.0, params["ht_factor"])
    red, name = params["redundancy"], best["profile"]["name"]
    rows = [
        ("growth", "Tăng trưởng", f"+{vn_g(params['growth_pct'])}% ngay từ đầu; {vn_g(params['annual_growth_pct'])}% / năm cho dự báo",
         "Nhu cầu thực tế thường tăng thêm trong năm đầu vận hành."),
        ("cpuShare", "Chia sẻ CPU", f"{vn_g(params['cpu_ratio'])} vCPU / thread (≈ {vn_g(params['cpu_ratio'] * ht)} vCPU / core)",
         "Phần lớn VM không chạy hết vCPU cùng lúc."),
        ("ramShare", "Chia sẻ RAM", f"{vn_g(params['ram_ratio'])} : 1",
         "Không cấp RAM vượt dung lượng thật để tránh chậm do thu hồi bộ nhớ." if params["ram_ratio"] <= 1 else "Cấp RAM vượt dung lượng thật."),
        ("redundancy", "Dự phòng", f"Mất {red} host vẫn chạy đủ tải; tối thiểu {vn_num(params['min_hosts'])} host" if red
         else f"Không có host dự phòng; tối thiểu {vn_num(params['min_hosts'])} host",
         "Một host hỏng hoặc đang bảo trì thì cụm vẫn gánh được toàn bộ VM."),
        ("safety", "Vùng an toàn", f"{vn_g(100 - params['max_util_pct'])}% (mỗi host dùng tối đa {vn_g(params['max_util_pct'])}%)",
         "Chừa chỗ cho đỉnh tải và hiệu năng ổn định."),
    ]
    out = []
    sens = a.get("sensitivity") or {}
    for key, label, value, why in rows:
        row = {"key": key, "label": label, "value": value, "why": why, "ifWrong": None}
        if key in SENSITIVE and sens:
            sk, direction, tpl = SENSITIVE[key]
            x, hosts = _first_worse(sens[sk], name, direction, best["hostsTotal"])
            cur = sens[sk]["current"]
            if x is not None:
                row["ifWrong"] = tpl.format(x=vn_g(x), cur=vn_g(cur)) + f": cần {vn_num(hosts)} host."
            elif hosts is not None:
                row["ifWrong"] = f"Trong khoảng đã thử vẫn đủ {vn_num(hosts)} host."
        out.append(row)
    return out


def _card(key: str, title: str, meaning: str, impact: str, action: str, rows: List[Dict[str, Any]], unit: str, caption: str) -> Dict[str, Any]:
    return {"key": key, "title": title, "meaning": meaning, "impact": impact, "action": action, "timeframe": "", "priority": "tb",
            "needsDecision": True, "labels": CARD_LABELS,
            "visual": {"kind": "computed", "unit": unit, "labels": FIG_LABELS, "rows": rows, "caption": caption}}


def _optimizations(result: Dict[str, Any], rows: List[Dict[str, Any]], best: Dict[str, Any]) -> Dict[str, Any]:
    a, params = result["analysis"], result["params"]
    ids = [f.get("id") or "" for f in a["findings"]]
    has = lambda part: any(part in i for i in ids)  # noqa: E731
    bf, lic_b = best["failure"], best["advisory"]["license"]
    years = best["advisory"]["costs"]["years"]
    sug = {r.get("suggestedWhy"): r for r in rows if r.get("suggested") and r["hostsTotal"]}
    cards: List[Dict[str, Any]] = []
    manual = bool((result.get("selection") or {}).get("manual"))
    fc = None if manual else sug.get("fewer_cores")
    if fc and has("giam-license") and fc["advisory"]["license"]["coresTotal"] < lic_b["coresTotal"]:
        lic_r, u = fc["advisory"]["license"], lic_b["unit"]
        saved = [x["yearlyCost"] for x in (lic_b, lic_r)]
        money = (f" Tiền license {money_txt(saved[0])} → {money_txt(saved[1])} mỗi năm, tiết kiệm {money_txt((saved[0] - saved[1]) * years)} "
                 f"sau {years} năm (chưa gồm chênh lệch phần cứng).") if None not in saved else " Chưa gồm chênh lệch phần cứng."
        cards.append(_card(
            "fewer_cores", f"Giảm license: dùng CPU {fc['profile']['coresPerSocket']} core thay vì {best['profile']['coresPerSocket']} core",
            f"CPU còn dư: khi mất {best['redundancy']} host chỉ dùng {vn_num(bf['cpuPct'] or 0)}% CPU.",
            f"License {vn_num(lic_b['coresTotal'])} → {vn_num(lic_r['coresTotal'])} {u}; "
            f"{'vẫn' if fc['hostsTotal'] == best['hostsTotal'] else 'chỉ cần'} {fc['hostsTotal']} host, khi mất {fc['redundancy']} host dùng "
            f"{vn_num(fc['failure']['cpuPct'] or 0)}% CPU · {vn_num(fc['failure']['ramPct'] or 0)}% RAM.{money}",
            "Cân nhắc khi chi phí license là ưu tiên; kiểm tra lại yêu cầu hiệu năng của ứng dụng.",
            [{"label": f"License ({u})", "now": lic_b["coresTotal"], "after": lic_r["coresTotal"]}], u, f"{fc['profile']['name']}"))
    mr = None if manual else sug.get("more_ram")
    if mr and has("them-ram") and bf["ramPct"] is not None and mr["failure"]["ramPct"] is not None:
        cards.append(_card(
            "more_ram", f"Thêm RAM: {mr['profile']['name']}",
            f"Khi mất {best['redundancy']} host RAM dùng {vn_num(bf['ramPct'])}% — sát mức tối đa, nhu cầu tăng nhẹ là phải thêm host.",
            f"Cùng {mr['hostsTotal']} host; RAM khi mất host còn {vn_num(mr['failure']['ramPct'])}%, chứa thêm khoảng "
            f"{vn_num(mr['spare']['extraAvgVms'] or 0)} VM (hiện {vn_num(best['spare']['extraAvgVms'] or 0)} VM).",
            "Chọn nếu dự kiến mở rộng ứng dụng; chi phí tăng chủ yếu ở phần RAM.",
            [{"label": "RAM khi mất host (%)", "now": bf["ramPct"], "after": mr["failure"]["ramPct"]}], "%", mr["profile"]["name"]))
    alt_pct = a["thresholds"]["cheaper_alt_pct"]
    cands = [r for r in rows if r is not best and not r.get("suggested") and r["hostsTotal"] and r["failure"]["ok"] and not no_fit(r)
             and _tco(r) is not None]
    alt = min(cands, key=lambda r: (_tco(r), r["profile"]["name"]), default=None)
    if alt and not manual and result["costBasis"] == "tco" and has("co-tco-thap-hon") and _tco(best) and _tco(alt) < _tco(best) * (1 - alt_pct / 100.0):
        cards.append(_card(
            "cheaper_alt", f"Phương án rẻ hơn: {alt['profile']['name']}",
            f"TCO {years} năm thấp hơn {vn_num((1 - _tco(alt) / _tco(best)) * 100)}% ({money_txt(_tco(best))} → {money_txt(_tco(alt))}).",
            f"Cần {vn_num(alt['hostsTotal'])} host thay vì {vn_num(best['hostsTotal'])}, vẫn đạt dự phòng N+{alt['redundancy']}.",
            "Chọn nếu ưu tiên ngân sách hơn số host, không gian tủ rack và công vận hành.",
            [{"label": f"TCO {years} năm", "now": _tco(best), "after": _tco(alt)}], "đ", alt["profile"]["name"]))
    info: List[Dict[str, Any]] = []
    if manual:
        info.append({"key": "manual", "value": 1, "text": "Phương án đã được chọn theo yêu cầu — các đề xuất tối ưu tự động không áp dụng."})
    if has("khong-dung-toi") and lic_b["paddedCores"] > 0:
        info.append({"key": "paddedCores", "value": lic_b["paddedCores"],
                     "text": f"{vn_num(lic_b['paddedCores'])} core license không dùng tới (license tính tối thiểu {params['license_min_cores_per_socket']} core mỗi CPU)."})
    numa = best["advisory"]["numa"]
    if any(f.get("area") in ("NUMA", "Cấu hình VM") for f in a["findings"]) and (numa["wideCpu"] or numa["wideRam"] or numa["noFit"]):
        info.append({"key": "numa", "value": len(numa["wideCpu"]) + len(numa["wideRam"]) + len(numa["noFit"]),
                     "text": f"VM lớn hơn một CPU / một host: {', '.join((numa['noFit'] + numa['wideCpu'] + numa['wideRam'])[:4])}."})
    proj = a.get("projection")
    if proj and proj.get("expandYear") is not None and has("can-mo-rong-truoc-nam"):
        info.append({"key": "expandYear", "value": proj["expandYear"], "text": a.get("expandText") or ""})
    return {"cards": cards, "info": info}


def _groups(a: Dict[str, Any], vms) -> Dict[str, Any]:
    disk = {k: 0.0 for k, *_ in SIZE_BUCKETS}
    for v in vms or []:
        k = next((k for k, _l, c, m in SIZE_BUCKETS if v.vcpu <= c and v.ram_gb <= m), None)
        if k and v.qty > 0:
            disk[k] += v.qty * v.disk_gb
    rows = [{"key": b["key"], "label": b["label"], "count": b["count"], "vcpu": b["vcpu"], "ramGB": b["ramGB"],
             "diskGB": disk[b["key"]] if vms is not None else None} for b in a["workload"]["sizeBuckets"] if b["count"]]
    tot = {k: sum(r[k] for r in rows) for k in ("count", "vcpu", "ramGB")}
    tot["diskGB"] = sum(r["diskGB"] for r in rows) if vms is not None else None
    return {"rows": rows, "total": tot}


def _conclusion(result: Dict[str, Any], best: Dict[str, Any]) -> Dict[str, Any]:
    p, f, lvl = best["profile"], best["failure"], _level(best)
    cpu_lvl, ram_lvl = (_res_level(f[k], result["params"]) for k in ("cpuPct", "ramPct"))
    cards = [{"key": "hosts", "label": "Số host", "value": f"{vn_num(best['hostsTotal'])} host", "raw": best["hostsTotal"], "sub": p["name"], "cls": None},
             {"key": "perHost", "label": "Mỗi host", "value": f"{vn_num(p['cores'])} core · {_ram_label(p['ramGB'])}", "raw": p["cores"],
              "sub": f"{int(p['sockets'])} CPU × {int(p['coresPerSocket'])} core", "cls": None}]
    if best["redundancy"] and f["cpuPct"] is not None:
        cards += [{"key": "cpuFail", "label": f"CPU khi mất {best['redundancy']} host", "value": f"{vn_num(f['cpuPct'])}%", "raw": f["cpuPct"], "sub": "", "cls": cpu_lvl},
                  {"key": "ramFail", "label": f"RAM khi mất {best['redundancy']} host", "value": f"{vn_num(f['ramPct'])}%", "raw": f["ramPct"], "sub": "", "cls": ram_lvl}]
    extra = best["spare"]["extraAvgVms"]
    if extra is not None:
        cards.append({"key": "extraVms", "label": "Chứa thêm", "value": f"~{vn_num(extra)} VM", "raw": extra, "sub": "khi vẫn giữ dự phòng", "cls": None})
    tco = _tco(best)
    if tco is not None:
        cards.append({"key": "tco", "label": _scope(best), "value": money_txt(tco), "raw": tco, "sub": "", "cls": None})
    return {"sentence": result["recommendation"]["headline"], "level": lvl, "noFit": False, "cards": cards}


def sizing_brief(result: Dict[str, Any], vms=None) -> Dict[str, Any]:
    """`vms` (VmSpec list) only adds the storage column of `groups`; every other number comes from `result`."""
    rows, idx = result["results"], result["recommendedIndex"]
    rec = result["recommendation"]
    if idx is None:
        return {"empty": True, "conclusion": {"sentence": rec["headline"], "level": "na", "noFit": False, "cards": []}}
    best, a = rows[idx], result["analysis"]
    proj, sens = a.get("projection"), a.get("sensitivity") or {}
    out = {"empty": False, "conclusion": _conclusion(result, best), "waterfall": waterfall(result["demand"], result["params"], best),
           "costScope": _scope(best), "options": _options(result, rows, best), "assumptions": _assumptions(result["params"], a, best),
           "optimizations": _optimizations(result, rows, best), "groups": _groups(a, vms),
           "growth": {"installed": proj["installed"], "expandYear": proj["expandYear"], "annualGrowthPct": proj["annualGrowthPct"],
                      "points": [{"year": p["year"], "hosts": p["hosts"]} for p in proj["points"]],
                      "sensitivity": {k: {"x": s["x"], "current": s["current"], "hosts": next((x["hosts"] for x in s["series"] if x["name"] == best["profile"]["name"]), None)}
                                      for k, s in sens.items()}} if proj else None}
    if no_fit(best):
        out["conclusion"].update({"noFit": True, "level": "crit", "cards": []})
        out["options"] = out["optimizations"] = out["waterfall"] = None
    return out
