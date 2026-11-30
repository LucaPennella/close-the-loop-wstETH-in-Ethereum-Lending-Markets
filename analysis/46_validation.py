"""Validation of the position reconstruction against protocol totals."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
A = pd.read_parquet(f"{D}/processed/positions_agg.parquet"); dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
A = A.merge(dm[["aave_core_wst", "spark_wst", "aave_lido_wst"]].reset_index(), on="date", how="left")
A["onchain"] = np.select([A.pool == "aave_core", A.pool == "spark"], [A.aave_core_wst, A.spark_wst], A.aave_lido_wst)
A["rel_err"] = (A.wst_total - A.onchain) / A.onchain
v = {"snapshots": int(len(A)), "median_abs_rel_err": float(A.rel_err.abs().median()), "max_abs_rel_err": float(A.rel_err.abs().max()),
     "share_within_0.1pct": float((A.rel_err.abs() < 1e-3).mean()), "worst": A.loc[A.rel_err.abs().idxmax(), ["pool", "date", "rel_err"]].astype(str).to_dict(),
     "neg_equity_position_snapshots": int(A.n_negequity.sum())}
v["oracle_ratio_min"] = float(A.oracle_ratio.min()); v["oracle_ratio_first_ge_0.9995"] = {p: str(A[(A.pool == p) & (A.oracle_ratio >= 0.9995)].date.min().date()) for p in ["aave_core", "spark", "aave_lido"]}
v["oracle_ratio_last_below_0.9995"] = {p: (str(A[(A.pool == p) & (A.oracle_ratio < 0.9995)].date.max().date()) if (A[(A.pool == p)].oracle_ratio < 0.9995).any() else None) for p in ["aave_core", "spark", "aave_lido"]}
json.dump(v, open(f"{D}/processed/validation.json", "w"), indent=1); print(json.dumps(v, indent=1))
