"""Robustness of the loop classification and turnover attribution of wstETH transfers."""
import os, json, sys
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(__file__)); import blocks
D = os.path.join(os.path.dirname(__file__), "..", "data")
P = pd.read_parquet(f"{D}/processed/positions.parquet")
cust = pd.read_parquet(f"{D}/processed/custody_daily.parquet"); cust["date"] = pd.to_datetime(cust.date); cust = cust.set_index("date")
out = {"threshold_sensitivity": {}}
last = P[P.date == "2026-11-26"]; peak = P[P.date == "2025-05-01"]
for name, g in [("2026-11-26", last), ("2025-05-01", peak)]:
    sup = cust.supply.loc[pd.Timestamp(name)]
    r = {}
    for th in [0.3, 0.5, 0.7, 0.9]:
        m = g.has_debt & (g.s_weth_debt >= th) & (g.s_wst >= th)
        r[str(th)] = float(g.loc[m, "wst"].sum() / sup)
    out["threshold_sensitivity"][name] = r
# turnover: annual transfer volume / average supply, split by lending-pool transactions
allpool = set()
for p in ["aave_core", "spark", "aave_lido"]:
    allpool |= set(pd.read_parquet(f"{D}/processed/events_{p}.parquet", columns=["tx"]).tx)
t = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["block", "tx", "from", "to", "amount"])
Z = "0x0000000000000000000000000000000000000000"
t = t[(t.block >= 16_490_000) & (t["from"] != Z) & (t["to"] != Z)]  # exclude mint/burn (wrapping)
t["year"] = pd.to_datetime([blocks.ts_of(b) for b in t.block.values], unit="s").year
t["pool"] = t.tx.isin(allpool)
res = {}
for y, g in t.groupby("year"):
    s = cust.supply.loc[str(y)].mean()
    days = cust.supply.loc[str(y)].shape[0]
    ann = 365 / days
    res[int(y)] = {"turnover_all": float(g.amount.sum() / s * ann), "turnover_ex_pool": float(g.loc[~g.pool, "amount"].sum() / s * ann),
                   "avg_supply": float(s), "days": int(days)}
out["turnover"] = res
json.dump(out, open(f"{D}/processed/robustness_turnover.json", "w"), indent=1); print(json.dumps(out, indent=1))
