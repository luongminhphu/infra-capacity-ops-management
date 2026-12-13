"""Pure endpoint (Sophos) <-> VM matching by score, with a reason. No DB: the caller builds the inputs (E-02)."""
from __future__ import annotations

import ipaddress
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..shared.identity import is_noise_ip, is_noise_mac, norm_fqdn, norm_ip, norm_mac, short_name

MAC_SCORE, FQDN_SCORE, NAME_SCORE, IP_SCORE, IP_MAX, IPAM_SCORE = 100, 60, 40, 30, 60, 20
ACCEPT, GAP = 60, 30


def _nets(cidrs: Iterable[Any]) -> list:
    out = []
    for c in cidrs or ():
        try:
            out.append(c if hasattr(c, "network_address") else ipaddress.ip_network(str(c).strip(), strict=False))
        except ValueError:
            continue
    return out


def _macs(vals: Iterable[Any]) -> set:
    return {m for m in (norm_mac(v) for v in vals or ()) if m and not is_noise_mac(m)}


def _ips(vals: Iterable[Any], nets: list) -> set:
    return {i for i in (norm_ip(v) for v in vals or ()) if i and not is_noise_ip(i, nets)}


def _is_name(h: str) -> bool:
    return bool(h) and not norm_ip(h)


def prepare_vms(vms: List[Dict[str, Any]], noise_cidrs: Iterable[Any] = ()) -> List[Dict[str, Any]]:
    """VM inputs with their normalised MACs / IPs / names; build once and pass as match(prepared=) to several matches."""
    nets = _nets(noise_cidrs)
    return [{**v, "_macs": _macs(v.get("macs")), "_ips": _ips(v.get("ips"), nets),
             "_names": {s for s in (short_name(v.get("name")), short_name(v.get("guestHostname"))) if _is_name(s)},
             "_fqdn": norm_fqdn(v.get("guestHostname")), "_on": bool(v.get("powered")) and not v.get("template")} for v in vms]


def match(endpoints: List[Dict[str, Any]], vms: List[Dict[str, Any]], ipam: Optional[Dict[str, str]] = None,
          pins: Optional[Dict[Tuple[str, str], Any]] = None, noise_cidrs: Iterable[Any] = (),
          prepared: Optional[List[Dict[str, Any]]] = None) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """{(sourceKey, endpointId): {state, ciKey, score, matchedBy, confidence, reason, candidates}}.
    state: matched | pinned | ambiguous | workstation | none. `prepared` = prepare_vms(vms, noise_cidrs) with the same noise_cidrs (vms is then ignored)."""
    nets, pins = _nets(noise_cidrs), pins or {}
    ipam_n = {norm_ip(k): short_name(v) for k, v in (ipam or {}).items() if norm_ip(k)}
    # data filter: a MAC / IP seen on several powered VMs (or several endpoints) identifies nobody
    pv = prepared if prepared is not None else prepare_vms(vms, noise_cidrs)
    vm_mac = Counter(m for v in pv if v["_on"] for m in v["_macs"])
    vm_ip = Counter(i for v in pv if v["_on"] for i in v["_ips"])
    name_count = Counter(n for v in pv for n in v["_names"])
    pe = []
    for e in endpoints:
        stale = bool(e.get("stale"))
        pe.append({**e, "_macs": _macs(e.get("macs")), "_ips": set() if stale else _ips(e.get("ips"), nets), "_stale": stale})
    ep_mac = Counter(m for e in pe for m in e["_macs"])
    ep_ip = Counter(i for e in pe for i in e["_ips"])
    by_ci = {v["ciKey"]: v for v in pv}
    by_mac, by_name, by_fqdn, by_ip = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)    # only VMs that share a MAC / name are scored
    for n, v in enumerate(pv):
        for i in v["_ips"] if v["_on"] else ():
            by_ip[i].append(n)
        for m in v["_macs"]:
            by_mac[m].append(n)
        for nm in v["_names"]:
            by_name[nm].append(n)
        if v["_fqdn"]:
            by_fqdn[v["_fqdn"]].append(n)
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for e in pe:
        key = (e.get("sourceKey"), e.get("endpointId"))
        res = {"state": "none", "ciKey": None, "score": 0, "matchedBy": [], "confidence": None, "reason": "", "candidates": []}
        out[key] = res
        if key in pins:
            v = by_ci.get(pins[key])
            if v is None:
                res["reason"] = "VM đã ghim không còn"
            else:
                res.update(state="pinned", ciKey=v["ciKey"], matchedBy=["pin"], confidence="high", reason="Ghép tay",
                           candidates=[{"ciKey": v["ciKey"], "name": v.get("name"), "vcenterKey": v.get("vcenterKey"), "score": 0, "signals": ["pin"]}])
            continue
        emacs = {m for m in e["_macs"] if ep_mac[m] == 1 and vm_mac[m] <= 1}
        eips = {i for i in e["_ips"] if ep_ip[i] == 1 and vm_ip[i] <= 1}
        # one endpoint may carry several names (Zabbix: host, visible name, DNS); Sophos only has `hostname`
        hosts = [h for h in dict.fromkeys(norm_fqdn(x) for x in [e.get("hostname"), *(e.get("names") or ())]) if _is_name(h)]
        shorts = {h: short_name(h) for h in hosts}
        cands = []
        near = {n for m in emacs for n in by_mac[m]}
        for h in hosts:
            near |= set(by_name[shorts[h]]) | set(by_fqdn[h])
        for v in (pv[n] for n in sorted(near)):
            sig, score, fqdn, hit = [], 0, False, ""
            if emacs & v["_macs"]:
                sig.append("mac"); score += MAC_SCORE
            for h in hosts:
                if "." in h and h == v["_fqdn"]:
                    fqdn, hit = True, shorts[h]
                    break
                if shorts[h] in v["_names"] and not hit:
                    hit = shorts[h]
            if hit:
                sig.append("hostname"); score += FQDN_SCORE if fqdn else NAME_SCORE
            if not sig:
                continue                       # IP / IPAM only add to a MAC or name hit
            common = eips & v["_ips"]
            if common:
                sig.append("ip"); score += min(IP_MAX, IP_SCORE * len(common))
                if hit and any(ipam_n.get(i) == hit for i in common):
                    sig.append("ipam"); score += IPAM_SCORE
            cands.append({"ciKey": v["ciKey"], "name": v.get("name"), "vcenterKey": v.get("vcenterKey"), "score": score,
                          "signals": sig, "_on": v["_on"], "_high": "mac" in sig or fqdn, "_hit": hit})
        if any(c["_on"] for c in cands):
            cands = [c for c in cands if c["_on"]]
        elif cands and e.get("ipOnly") and {pv[n]["ciKey"] for i in eips for n in by_ip[i]} - {c["ciKey"] for c in cands}:
            # name hits only a powered-off VM while the address belongs to another powered VM (Zabbix): do not guess
            res.update(state="ambiguous", reason="Tên khớp VM đã tắt nhưng IP thuộc VM khác đang bật")
            continue
        ip_only = False
        if not cands and e.get("ipOnly"):          # caller vouches the IP is the main, address-based interface; eips are unique both sides
            cands = [{"ciKey": pv[n]["ciKey"], "name": pv[n].get("name"), "vcenterKey": pv[n].get("vcenterKey"), "score": IP_SCORE,
                      "signals": ["ip"], "_on": True, "_high": False, "_hit": ""} for i in sorted(eips) for n in by_ip[i]]
            ip_only = len(cands) == 1
        cands.sort(key=lambda c: (-c["score"], str(c["name"])))
        top = cands[0] if cands else None
        second = cands[1]["score"] if len(cands) > 1 else 0
        res["candidates"] = [{k: c[k] for k in ("ciKey", "name", "vcenterKey", "score", "signals")} for c in cands[:5]]
        unique_name = bool(top) and len(cands) == 1 and "hostname" in top["signals"] and name_count[top["_hit"]] == 1
        if top and ((top["score"] >= ACCEPT and top["score"] - second >= GAP) or unique_name or ip_only):
            high = top["_high"] and top["score"] >= ACCEPT
            res.update(state="matched", ciKey=top["ciKey"], score=top["score"], matchedBy=top["signals"],
                       confidence="high" if high else "medium",
                       reason="Ghép theo " + " · ".join(top["signals"]))
        elif len(cands) >= 2:
            res.update(state="ambiguous", reason=f"{len(cands)} VM cùng khớp, chưa đủ chênh lệch điểm")
        elif e.get("type") == "computer" and not cands:
            res.update(state="workstation", reason="Máy trạm, không có VM tương ứng")
        else:
            res["reason"] = "Không có tín hiệu MAC hoặc tên đủ tin cậy" if not cands else "Chỉ một VM khớp tên nhưng tên không duy nhất"
    return out


def ip_mismatch(endpoint: Dict[str, Any], vm: Dict[str, Any], matched_by: Iterable[str], noise_cidrs: Iterable[Any] = ()) -> bool:
    """P07: matched by mac / hostname, both IP sets (after static noise filter) non-empty and disjoint. Stale endpoint: False."""
    if endpoint.get("stale") or not set(matched_by or ()) & {"mac", "hostname"}:
        return False
    nets = _nets(noise_cidrs)
    a, b = _ips(endpoint.get("ips"), nets), _ips(vm.get("ips"), nets)
    return bool(a and b and not a & b)
