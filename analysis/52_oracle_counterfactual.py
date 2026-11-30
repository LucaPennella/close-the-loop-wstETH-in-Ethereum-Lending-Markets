"""Counterfactual: what if wstETH had been priced with the stETH/ETH *market* feed instead of the
exchange rate? Applied to every snapshot taken under an exchange-rate oracle."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
f = pd.DataFrame(json.load(open(f"{D}/raw/steth_eth_feed_daily.json")), columns=["date", "block", "m"]).dropna()
f["date"] = pd.to_datetime(f.date); m = f.set_index("date").m
P = pd.read_parquet(f"{D}/processed/positions.parquet")
P = P[(P.oracle_ratio >= 0.9995) & P.has_debt]                     # snapshots priced with the exchange rate
worst = float(m.min()); worst_date = str(m.idxmin().date())
apr26 = float(1 - m.loc["2026-04-18":"2026-05-20"].min())
rows = []
for (pool, date), g in P.groupby(["pool", "date"]):
    fwd = m.loc[date: date + pd.Timedelta(days=30)]
    d30 = float(1 - fwd.min()) if len(fwd) else np.nan
    for name, delta in [("fwd30", d30), ("jun2022", 1 - worst), ("spot", float(1 - m.get(date, np.nan)))]:
        liq = g.hf * (1 - delta * g.s_wst) < 1
        lp = g.cls == "eth_loop"
        rows.append({"pool": pool, "date": date, "scenario": name, "delta": delta,
                     "loop_share": float(g.loc[liq & lp, "wst"].sum() / max(g.loc[lp, "wst"].sum(), 1e-9)),
                     "lev_share": float(g.loc[liq, "wst"].sum() / g.wst.sum()), "wst_liq": float(g.loc[liq, "wst"].sum()),
                     "wst_liq_loop": float(g.loc[liq & lp, "wst"].sum())})
C = pd.DataFrame(rows); C.to_csv(f"{D}/processed/oracle_counterfactual.csv", index=False)
fw = C[C.scenario == "fwd30"]; jr = C[C.scenario == "jun2022"]
agg_f = fw.groupby("date").wst_liq.sum(); agg_j = jr.groupby("date").wst_liq.sum()
out = {"worst_discount": 1 - worst, "worst_date": worst_date, "apr2026_max_discount": apr26,
       "fwd30_max_discount": float(fw.delta.max()), "fwd30_max_discount_date": str(fw.loc[fw.delta.idxmax(), "date"].date()),
       "fwd30_max_wst_liq_all_venues": float(agg_f.max()), "fwd30_max_wst_liq_date": str(agg_f.idxmax().date()),
       "fwd30_median_wst_liq_all_venues": float(agg_f.median()),
       "jun2022_wst_liq_last": float(agg_j.iloc[-1]), "jun2022_wst_liq_max": float(agg_j.max()), "jun2022_wst_liq_max_date": str(agg_j.idxmax().date()),
       "jun2022_loop_share_last": {p: float(jr[(jr.pool == p)].sort_values("date").loop_share.iloc[-1]) for p in jr.pool.unique()},
       "jun2022_lev_share_last": {p: float(jr[(jr.pool == p)].sort_values("date").lev_share.iloc[-1]) for p in jr.pool.unique()},
       "fwd30_loop_share_max": {p: float(fw[fw.pool == p].loop_share.max()) for p in fw.pool.unique()},
       "fwd30_loop_share_max_date": {p: str(fw.loc[fw[fw.pool == p].loop_share.idxmax(), "date"].date()) for p in fw.pool.unique()}}
json.dump(out, open(f"{D}/processed/oracle_counterfactual.json", "w"), indent=1); print(json.dumps(out, indent=1))
