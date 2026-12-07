"""Transaction-level check of classified account-venue pairs.

Strata: census (the ten largest classified accounts per venue on 1 May 2025, 18 April 2026 and 26 November 2026),
random (20 other classified accounts per venue at the final snapshot, seed 11) and control (20 unclassified accounts
with WETH debt at the final snapshot, seed 11). For each pair, the receipts of its three largest net construction
groups are labelled with the v09 rules; a pair without such groups has its two largest WETH borrows checked for WETH
that ends with an EOA. Pair labels: confirmed_recursion, confirmed_recursion_multitx (v11), migrated_loop,
alternative_use, consistent_inconclusive (events but no decisive receipt), unverifiable (no supply or borrow events).
Outputs: account_validation.csv (with the transaction hashes behind each label), account_validation.json.
"""
import os, sys, json
import numpy as np, pandas as pd
from types import SimpleNamespace
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, f"{ROOT}/analysis")
import receipts as R
from v09_funding_path import classify, AWETH
from v06_probe_addresses import probe as PROBE
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
P = pd.read_parquet(f"{D}/processed/positions.parquet")
cls = P.has_debt & (P.s_wst >= 0.5) & (P.s_weth_debt >= 0.5)
dates = [pd.Timestamp("2025-05-01"), pd.Timestamp("2026-04-18"), pd.Timestamp("2026-11-26")]
rng = np.random.default_rng(11)
pairs = []
for pool in ["aave_core", "spark", "aave_lido"]:
    census = set()
    for d in dates:
        g = P[(P.pool == pool) & (P.date == d) & cls].nlargest(10, "wst")
        census |= set(g.user)
    fin = P[(P.pool == pool) & (P.date == dates[2])]
    fin_cls = fin[cls.loc[fin.index]]
    rest = sorted(set(fin_cls.user) - census)
    rnd = list(rng.choice(rest, size=min(20, len(rest)), replace=False))
    ctrl_pool = sorted(set(fin[fin.has_debt & ~cls.loc[fin.index] & (fin.weth_debt > 0)].user))
    ctrl = list(rng.choice(ctrl_pool, size=min(20, len(ctrl_pool)), replace=False))
    pairs += [(pool, u, "census") for u in sorted(census)] + [(pool, u, "random") for u in rnd] + [(pool, u, "control") for u in ctrl]
S = pd.DataFrame(pairs, columns=["pool", "user", "stratum"])
# evidence for each pair
need, plan = set(), {}
ev_cache = {p: pd.read_parquet(f"{D}/processed/events_{p}.parquet") for p in ["aave_core", "spark", "aave_lido"]}
NC = {p: pd.read_parquet(f"{O}/net_construction_{p}.parquet") for p in ev_cache}
NG = {p: pd.read_parquet(f"{O}/net_groups_{p}.parquet") for p in ev_cache}
for r in S.itertuples(index=False):
    e = ev_cache[r.pool]; mine = e[e.onBehalfOf == r.user]
    nc = NC[r.pool][NC[r.pool].onBehalfOf == r.user].nlargest(3, "dC")
    bor = mine[(mine.event == "Borrow") & (mine.reserve == WETH)].nlargest(2, "amount")
    plan[(r.pool, r.user)] = (nc, bor, mine)
    need |= set(nc.tx) | set(bor.tx)
R.fetch(sorted(need), workers=int(os.getenv("WORKERS", 4)))
addrs = set()
for tx in need:
    try:
        d = R.decode(tx); addrs |= {x for row in d["weth"] + d["wst"] + d["steth"] for x in row[1:3]}
    except Exception:
        pass
probe = PROBE(sorted(addrs))
spt = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")[["block", "spt"]].dropna().sort_values("block")

def borrow_tx_check(pool, tx, user, amt):
    d = R.decode(tx)
    net = {}
    for li, f, to, v in d["weth"]:
        net[f] = net.get(f, 0) - v; net[to] = net.get(to, 0) + v
    for li, dst, v in d["wrap"]:
        net[dst] = net.get(dst, 0) + v
    for li, src, v in d["unwrap"]:
        net[src] = net.get(src, 0) - v
    to_eoa = sum(v for k, v in net.items() if v > 0 and probe.get(k, {}).get("code_len") in (0, 23) and k != user)
    wst_in_user = sum(v for li, f, to, v in d["wst"] if to == user)
    unwrapped_no_stake = sum(v for _, _, v in d["unwrap"]) > 0.5 * amt and not d["submitted"]
    return to_eoa, wst_in_user, unwrapped_no_stake

from v11_multitx_evidence import evidence as MULTITX
mt = MULTITX(list(zip(S.pool, S.user)))
rows = []
fin = P[P.date == dates[2]].set_index(["pool", "user"])
for r in S.itertuples(index=False):
    nc, bor, mine = plan[(r.pool, r.user)]
    labs, hashes = [], []
    for x in nc.itertuples(index=False):
        try:
            c = classify(SimpleNamespace(**{**x._asdict(), "pool": r.pool}), probe)
            labs.append(c["label"]); hashes.append(f"{x.tx}:{c['label']}")
        except Exception as ex:
            labs.append("receipt_missing")
    alt = False
    if not labs and len(bor):
        for b in bor.itertuples(index=False):
            try:
                to_eoa, wst_in, unw = borrow_tx_check(r.pool, b.tx, r.user, b.amount)
                if to_eoa >= 0.5 * b.amount:
                    alt = True; hashes.append(f"{b.tx}:weth_to_other_eoa")
                elif unw:
                    hashes.append(f"{b.tx}:unwrapped_eth_needs_trace")
                else:
                    hashes.append(f"{b.tx}:borrow_other")
            except Exception:
                pass
    has_events = len(mine[mine.event.isin(["Supply", "Borrow"])]) > 0
    m = mt.get((r.pool, r.user), {})
    if m.get("multitx_borrow_covered", 0) > 0:
        hashes += [f"{h}:multitx_acquire_and_supply" for h in m["examples"]]
    if "E3_recursion" in labs:
        lab = "confirmed_recursion"
    elif m.get("multitx_borrow_covered", 0) > 0:
        lab = "confirmed_recursion_multitx"
    elif "loop_migration" in labs:
        lab = "migrated_loop"
    elif alt:
        lab = "alternative_use"
    elif has_events:
        lab = "consistent_inconclusive"
    else:
        lab = "unverifiable"
    f = fin.loc[(r.pool, r.user)] if (r.pool, r.user) in fin.index else None
    ng = NG[r.pool][NG[r.pool].onBehalfOf == r.user]
    p = probe.get(r.user) or PROBE([r.user]).get(r.user, {})
    rows.append({"pool": r.pool, "user": r.user, "stratum": r.stratum, "label": lab,
                 "wst_final": float(f.wst) if f is not None else 0.0, "lev_final": float(f.lev) if f is not None and np.isfinite(f.lev) else None,
                 "classified_final": bool(f is not None and f.has_debt and f.s_wst >= 0.5 and f.s_weth_debt >= 0.5),
                 "net_construction_wst": float(NC[r.pool][NC[r.pool].onBehalfOf == r.user].dC.sum()),
                 "net_deposits_wst": float(ng.dC.clip(lower=0).sum()), "n_supply_borrow_events": int(len(mine[mine.event.isin(["Supply", "Borrow"])])),
                 "account_code_len": p.get("code_len"), "account_name": p.get("name"),
                 "multitx_borrow_covered": m.get("multitx_borrow_covered", 0.0), "receipt_labels": ";".join(labs), "evidence": " | ".join(hashes)})
X = pd.DataFrame(rows)
X.to_csv(f"{O}/account_validation.csv", index=False)

def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0, c - h), min(1, c + h)]

out = {}
for st, g in X.groupby("stratum"):
    o = {"pairs": int(len(g)), "labels_n": g.label.value_counts().to_dict(),
         "labels_wst_share": (g.groupby("label").wst_final.sum() / g.wst_final.sum()).round(4).to_dict() if g.wst_final.sum() > 0 else {}}
    if st in ("random", "control"):
        k = int(g.label.isin(["alternative_use"]).sum()); n = len(g)
        o["alternative_use_rate"] = k / n; o["alternative_use_wilson95"] = wilson(k, n)
        k2 = int(g.label.isin(["confirmed_recursion", "confirmed_recursion_multitx", "migrated_loop"]).sum())
        o["confirmed_rate"] = k2 / n; o["confirmed_wilson95"] = wilson(k2, n)
    out[st] = o
# census coverage of classified wstETH at each date
cov = {}
for d in dates:
    for pool in ["aave_core", "spark", "aave_lido"]:
        g = P[(P.pool == pool) & (P.date == d) & cls]
        cen = set(X[(X.pool == pool) & (X.stratum == "census")].user)
        cov[f"{pool}_{d.date()}"] = float(g.wst[g.user.isin(cen)].sum() / g.wst.sum())
    g = P[(P.date == d) & cls]
    cen = set(zip(X[X.stratum == "census"].pool, X[X.stratum == "census"].user))
    m = np.array([(p, u) in cen for p, u in zip(g.pool, g.user)])
    cov[f"all_{d.date()}"] = float(g.wst[m].sum() / g.wst.sum())
    # label shares by classified wstETH at the date (census pairs)
    lab = dict(zip(zip(X.pool, X.user), X.label))
    gl = g.assign(label=[lab.get((p, u)) for p, u in zip(g.pool, g.user)])
    cov[f"labels_wst_{d.date()}"] = (gl.groupby("label").wst.sum() / g.wst.sum()).round(4).to_dict()
out["census_coverage"] = cov
json.dump(out, open(f"{O}/account_validation.json", "w"), indent=1, default=float)
print(json.dumps(out, indent=1, default=float))
print(X.groupby(["stratum", "pool", "label"]).size())
