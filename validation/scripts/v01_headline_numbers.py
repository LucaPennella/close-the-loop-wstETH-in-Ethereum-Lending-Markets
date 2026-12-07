"""Recompute the numbers stated in the paper text from the processed data (no network).

Covers the stock at the peak and final snapshots, the coverage and borrower tables, the 5% shock on Core with the
largest accounts removed, liquidations, gross deposit-borrow matching, iterative pairs, the share of 2026 transfer
volume in pool transactions and the April 2026 decomposition. This step uses the deposited-balance classification;
v03 repeats the stock measures on enabled collateral. Writes validation/data/headline_numbers.json and the
per-transaction supply groups read by the later steps (supply_groups_<pool>.parquet).
"""
import os, sys, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "analysis")); import blocks
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
POOLS = ["aave_core", "spark", "aave_lido"]
P = pd.read_parquet(f"{D}/processed/positions.parquet")
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
out = {}

def classify(df, q=0.5):
    return df.has_debt & (df.s_wst >= q) & (df.s_weth_debt >= q)

def wmean_lev(g):
    g = g[np.isfinite(g.lev)]
    return float(np.average(g.lev.clip(upper=50), weights=g.wst)) if len(g) else np.nan

# stock at the peak and final snapshots
peak, fin = pd.Timestamp("2025-05-01"), pd.Timestamp("2026-11-26")
for name, d in [("peak", peak), ("final", fin)]:
    g = P[P.date == d]; L = g[classify(g)]
    sup = float(dm.loc[d, "wst_supply"])
    out[name] = {
        "date": str(d.date()), "blocks": {p: int(g[g.pool == p].block.iloc[0]) for p in POOLS if (g.pool == p).any()},
        "wst_supply": sup, "wst_deposited": float(g.wst.sum()), "wst_classified": float(L.wst.sum()),
        "share_supply_deposited": float(g.wst.sum() / sup), "share_supply_classified": float(L.wst.sum() / sup),
        "share_deposits_classified": float(L.wst.sum() / g.wst.sum()),
        "usd_classified": float((L.wst * L.px_wst).sum()),
        "px_wst": {p: float(g[g.pool == p].px_wst.iloc[0]) for p in POOLS if (g.pool == p).any()},
        "share_deposits_classified_q90": float(g[classify(g, 0.9)].wst.sum() / g.wst.sum()),
    }
# coverage and borrower tables, final snapshot
t1, t2 = {}, {}
ever = P[P.wst > 0].groupby("pool").user.nunique()
for p in POOLS:
    g = P[(P.date == fin) & (P.pool == p)]; L = g[classify(g)].sort_values("wst", ascending=False)
    t1[p] = {"first_snapshot": str(P[P.pool == p].date.min().date()), "ever_observed": int(ever[p]),
             "holders_final": int(len(g)), "with_debt_final": int(g.has_debt.sum()), "classified_final": int(len(L)),
             "n_snapshots": int(P[P.pool == p].date.nunique())}
    tot_debt = float(dm.loc[fin, f"{p}_weth_debt"])
    t2[p] = {"accounts": int(len(L)), "wst": float(L.wst.sum()), "lev_w": wmean_lev(L),
             "hf_lt_105_w": float(L.wst[L.hf < 1.05].sum() / L.wst.sum()),
             "top1": float(L.wst.iloc[0] / L.wst.sum()), "top10": float(L.wst.iloc[:10].sum() / L.wst.sum()),
             "weth_debt_share": float(L.weth_debt.sum() / tot_debt),
             "top10_accounts": L.user.iloc[:10].tolist()}
    # weighted 90th percentile of leverage
    l = L[np.isfinite(L.lev)].sort_values("lev"); cw = np.cumsum(l.wst) / l.wst.sum()
    t2[p]["lev_q90_w"] = float(l.lev.values[np.searchsorted(cw.values, 0.9)])
out["table1"], out["table2"] = t1, t2
out["distinct_classified_addresses_ever"] = int(P[classify(P)].user.nunique())
fc = P[(P.date == fin) & (P.pool == "aave_core") & P.has_debt]
out["core_final_usd_debt_dominant_share_of_levered_wst"] = float(fc[fc.s_weth_debt < 0.5].wst.sum() / fc.wst.sum())

# 5% oracle-price shock on the final Core book (gross wstETH share), dropping the k largest accounts
def shock_share(L, delta):
    hit = L.hf * (1 - delta * L.s_wst) <= 1
    return float(L.wst[hit].sum() / L.wst.sum()), float(hit.mean()), float(L.wst[hit].sum())
L = P[(P.date == fin) & (P.pool == "aave_core")]; L = L[classify(L)].sort_values("wst", ascending=False)
sh = {}
for k in [0, 1, 5, 10]:
    sh[f"excl_top{k}"] = dict(zip(["wst_share", "acct_share", "wst"], shock_share(L.iloc[k:], 0.05)))
out["core_shock5_proxy"] = sh

# liquidations
lq = pd.read_parquet(f"{D}/processed/liquidations_wst.parquet")
c = lq[lq.pool == "aave_core"]
out["core_liquidations"] = {"n": int(len(c)), "by_class_n": c.debt_class.value_counts().to_dict(),
                            "by_class_wst_share": (c.groupby("debt_class").amount.sum() / c.amount.sum()).to_dict()}

# gross deposit-borrow matching, unwinds and iterative pairs
spt = dm[["block", "spt"]].dropna().sort_values("block")
match, unwind, iterative = {}, {}, {}
for p in POOLS:
    e = pd.read_parquet(f"{D}/processed/events_{p}.parquet")
    sup = e[(e.event == "Supply") & (e.reserve == WST)]; wd = e[(e.event == "Withdraw") & (e.reserve == WST)]
    bor = e[(e.event == "Borrow") & (e.reserve == WETH)]; rep = e[(e.event == "Repay") & (e.reserve == WETH)]
    def ratio_table(dep, debt):
        g = dep.groupby(["tx", "onBehalfOf"]).agg(block=("block", "min"), wst=("amount", "sum")).reset_index()
        b = debt.groupby(["tx", "onBehalfOf"]).amount.sum().rename("weth")
        g = g.join(b, on=["tx", "onBehalfOf"]); g["weth"] = g.weth.fillna(0)
        g = pd.merge_asof(g.sort_values("block"), spt, on="block", direction="backward")
        g["ratio"] = g.weth / (g.wst * g.spt)
        tot = g.wst.sum()
        r = {"any": float(g.wst[g.weth > 0].sum() / tot)}
        for q in [0.25, 0.5, 0.75, 0.9]:
            r[str(q)] = float(g.wst[g.ratio >= q].sum() / tot)
        return r, g
    match[p], G = ratio_table(sup, bor)
    unwind[p], _ = ratio_table(wd, rep)
    G.to_parquet(f"{O}/supply_groups_{p}.parquet")
    # iterative: remove same-tx pairs, order by block/log index, sessions by max gap
    atomic_keys = set(map(tuple, G.loc[G.weth > 0, ["tx", "onBehalfOf"]].values))
    ev = pd.concat([sup.assign(k="S"), bor.assign(k="B")])[["block", "li", "tx", "onBehalfOf", "k", "amount"]]
    ev = ev[[(t, o) not in atomic_keys for t, o in zip(ev.tx, ev.onBehalfOf)]].sort_values(["onBehalfOf", "block", "li"])
    it = {}
    for gap in [30, 100, 300, 1000]:
        x = ev.copy(); x["gap"] = x.groupby("onBehalfOf").block.diff()
        x["sess"] = ((x.gap.isna()) | (x.gap > gap)).cumsum()
        # adjacent S->B pairs in distinct transactions
        nxt_k = x.groupby("sess").k.shift(-1); nxt_tx = x.groupby("sess").tx.shift(-1)
        x["pair_start"] = (x.k == "S") & (nxt_k == "B") & (nxt_tx != x.tx)
        npairs = x.groupby("sess").pair_start.sum()
        keep = npairs[npairs >= 2].index
        s = x[x.sess.isin(keep) & x.pair_start]
        it[str(gap)] = float(s.amount.sum() / sup.amount.sum())
    iterative[p] = it
out["table3_match"], out["unwind"], out["iterative"] = match, unwind, iterative

# wstETH transfer volume in pool transactions, 2026
pool_tx, matched_tx = set(), set()
for p in POOLS:
    e = pd.read_parquet(f"{D}/processed/events_{p}.parquet", columns=["tx", "event", "reserve", "onBehalfOf"])
    pool_tx |= set(e.tx)
    for dep_ev, debt_ev, dr, br in [("Supply", "Borrow", WST, WETH), ("Withdraw", "Repay", WST, WETH)]:
        a = set(zip(*e[(e.event == dep_ev) & (e.reserve == dr)][["tx", "onBehalfOf"]].values.T))
        b = set(zip(*e[(e.event == debt_ev) & (e.reserve == br)][["tx", "onBehalfOf"]].values.T))
        matched_tx |= {t for t, _ in a & b}
t = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["block", "tx", "amount"])
b26 = blocks.block_of_date(pd.Timestamp("2026-01-01").date())
t = t[t.block >= b26]
out["transfers_2026"] = {"share_vol_pool_tx": float(t.amount[t.tx.isin(pool_tx)].sum() / t.amount.sum()),
                         "share_vol_matched_tx": float(t.amount[t.tx.isin(matched_tx)].sum() / t.amount.sum())}

# decomposition of the change in classified wstETH, 18 April to 20 May 2026
t0, t1 = pd.Timestamp("2026-04-18"), pd.Timestamp("2026-05-20")
dec = {}
for p in POOLS:
    a = P[(P.pool == p) & (P.date == t0)].set_index("user"); b = P[(P.pool == p) & (P.date == t1)].set_index("user")
    ca, cb = classify(a), classify(b)
    A0, B1 = a[ca].wst, b[cb].wst
    cont = A0.index.intersection(B1.index)
    left = A0.index.difference(B1.index)
    left_present = left.intersection(b.index); left_absent = left.difference(b.index)
    entrants = B1.index.difference(A0.index)
    dec[p] = {"start": float(A0.sum()), "end": float(B1.sum()),
              "continuing_change": float((B1[cont] - A0[cont]).sum()),
              "leavers_balance_change": float((b.loc[left_present, "wst"] - A0[left_present]).sum()),
              "leavers_still_held_removed": float(-b.loc[left_present, "wst"].sum()),
              "absent_start_balances": float(-A0[left_absent].sum()),
              "entrants": float(B1[entrants].sum())}
    dec[p]["sum_components"] = sum(v for k, v in dec[p].items() if k not in ("start", "end"))
    dec[p]["end_minus_start"] = dec[p]["end"] - dec[p]["start"]
out["april_decomposition"] = dec
json.dump(out, open(f"{O}/headline_numbers.json", "w"), indent=1, default=float)
print(json.dumps({k: v for k, v in out.items() if k != "table2"}, indent=1, default=float)[:6000])
print(json.dumps({p: {k: v for k, v in out["table2"][p].items() if k != "top10_accounts"} for p in POOLS}, indent=1))
