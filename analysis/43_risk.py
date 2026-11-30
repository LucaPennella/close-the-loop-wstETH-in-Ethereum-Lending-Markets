"""Risk metrics for ETH-carry loops: exchange-rate shock to liquidation, carry clock, debt share."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
P = pd.read_parquet(f"{D}/processed/positions.parquet")
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
L = P[P.cls == "eth_loop"].copy()
L["net_yield"] = L.apr_stake_30d + L.rs.fillna(0)      # yield on wstETH collateral (staking + supply rate)
L["drift"] = L.rb - L.net_yield                          # >0: HF decays at this continuous rate
grid = np.array([0.0025, 0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.10, 0.15, 0.20])
res = {"shock_grid": grid.tolist(), "curves": {}, "carry": {}, "debt_share": {}, "lev_dist": {}}
for (pool, date), g in L.groupby(["pool", "date"]):
    w = g.wst.values; d = g.delta_wst.replace([np.inf], np.nan).fillna(9).values
    res["curves"].setdefault(pool, {})[str(date.date())] = [float(w[d <= x].sum() / w.sum()) for x in grid]
# carry clock under scenario spreads, last snapshot per pool
for pool, g0 in L.groupby("pool"):
    last = g0.date.max(); g = g0[g0.date == last]; w = g.wst.values; lnhf = np.log(g.hf.clip(lower=1.0000001).values)
    sc = {}
    for spread in [0.02, 0.05, 0.10, 0.20, 0.50]:
        T = lnhf / spread * 365  # days
        sc[f"{int(spread*100)}pp"] = {"share_30d": float(w[T <= 30].sum() / w.sum()), "share_90d": float(w[T <= 90].sum() / w.sum()),
                                     "median_days_w": float(np.median(np.repeat(T, np.maximum(1, (w / w.sum() * 1000).astype(int)))))}
    res["carry"][pool] = {"date": str(last.date()), "scenarios": sc}
# share of each pool's WETH variable debt owed by ETH-carry loops
for (pool, date), g in L.groupby(["pool", "date"]):
    tot = dm.loc[date, f"{pool}_weth_debt"] if date in dm.index else np.nan
    res["debt_share"].setdefault(pool, {})[str(date.date())] = float(g.weth_debt.sum() / tot) if tot else None
# leverage distribution at last snapshot
for pool, g0 in L.groupby("pool"):
    g = g0[g0.date == g0.date.max()]
    w = g.wst / g.wst.sum(); lev = g.lev.clip(upper=60)
    o = np.argsort(lev.values)
    res["lev_dist"][pool] = {"lev_sorted": lev.values[o].tolist(), "cum_w": np.cumsum(w.values[o]).tolist(),
                             "q50_w": float(lev.values[o][np.searchsorted(np.cumsum(w.values[o]), 0.5)]),
                             "q90_w": float(lev.values[o][min(len(o)-1, np.searchsorted(np.cumsum(w.values[o]), 0.9))])}
json.dump(res, open(f"{D}/processed/risk_summary.json", "w"), indent=1)
for pool in res["curves"]:
    k = sorted(res["curves"][pool])[-1]; print(pool, k, dict(zip(grid, np.round(res["curves"][pool][k], 3))))
print(json.dumps(res["carry"], indent=1))
for p in res["debt_share"]:
    ks = sorted(res["debt_share"][p]); print(p, {k: round(res["debt_share"][p][k], 3) for k in ks[::6] + [ks[-1]]})
print({p: (round(v["q50_w"], 2), round(v["q90_w"], 2)) for p, v in res["lev_dist"].items()})
