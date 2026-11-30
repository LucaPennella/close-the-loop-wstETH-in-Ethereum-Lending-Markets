"""April 2026 rsETH shock: position-level tracking of ETH-carry loops across venues."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
P = pd.read_parquet(f"{D}/processed/positions.parquet"); dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
A = pd.read_parquet(f"{D}/processed/positions_agg.parquet")
t0, t1 = pd.Timestamp("2026-04-18"), pd.Timestamp("2026-05-20")
out = {}
for p in ["aave_core", "spark", "aave_lido"]:
    a0 = A[(A.pool == p) & (A.date == t0)].iloc[0]; a1 = A[(A.pool == p) & (A.date == t1)].iloc[0]
    out[p] = {"wst_all_t0": float(dm.loc[t0, f"{p}_wst"]), "wst_all_t1": float(dm.loc[t1, f"{p}_wst"]),
              "wst_loop_t0": float(a0.wst_loop), "wst_loop_t1": float(a1.wst_loop), "n_loop_t0": int(a0.n_loop), "n_loop_t1": int(a1.n_loop),
              "rb_max_apr18_may18": float(dm.loc["2026-04-18":"2026-05-18", f"{p}_rb"].max()),
              "days_neg_carry_apr18_may18": int((dm.loc["2026-04-19":"2026-05-18", f"{p}_rb"] > dm.loc["2026-04-19":"2026-05-18", "apr_stake_30d"]).sum())}
L = P[P.cls == "eth_loop"]
c0 = L[(L.pool == "aave_core") & (L.date == t0)].set_index("user")
c1 = P[(P.pool == "aave_core") & (P.date == t1)].set_index("user")
s1 = P[(P.pool == "spark") & (P.date == t1)].set_index("user"); s0 = P[(P.pool == "spark") & (P.date == t0)].set_index("user")
moved = [u for u in c0.index if u in s1.index and s1.loc[u, "cls"] == "eth_loop" and (u not in s0.index or s0.loc[u, "wst"] < s1.loc[u, "wst"])]
out["core_to_spark"] = {"n_addresses": len(moved), "core_loop_wst_t0": float(c0.loc[moved, "wst"].sum()),
                        "core_wst_t1": float(c1.reindex(moved).wst.fillna(0).sum()), "spark_wst_t1": float(s1.loc[moved, "wst"].sum()),
                        "spark_wst_t0": float(s0.reindex(moved).wst.fillna(0).sum())}
top = c0.wst.sort_values(ascending=False)
out["core_loop_t0_top5_share"] = float(top.iloc[:5].sum() / top.sum())
dec = c0.join(c1[["wst"]].rename(columns={"wst": "wst1"}), how="left").fillna({"wst1": 0})
dec["d"] = dec.wst1 - dec.wst
out["core_loop_reduction_by_top5_reducers_share"] = float(dec.d.nsmallest(5).sum() / dec.d[dec.d < 0].sum())
json.dump(out, open(f"{D}/processed/event_rseth.json", "w"), indent=1)
print(json.dumps(out, indent=1))
