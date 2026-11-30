"""Rate design and freezes: rate caps over time, realised freezes in April 2026, and the
forced-repayment trade-off (Proposition 3) evaluated on the 18 Apr 2026 loop books."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
R = pd.DataFrame([r for r in json.load(open(f"{D}/raw/weth_rate_models.json")) if "error" not in r]); R["date"] = pd.to_datetime(R.date)
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
L = [json.loads(l) for l in open(f"{D}/raw/daily_state.jsonl")]
S = pd.DataFrame([{"date": r["date"], **{p: r.get(f"{p}:a_weth_supply") for p in ["aave_core", "spark", "aave_lido"]}} for r in L]).set_index("date").sort_index()
S.index = pd.to_datetime(S.index)
P = pd.read_parquet(f"{D}/processed/positions.parquet")
out = {"rmax_path": {}, "freeze": {}, "tradeoff": {}}
for p, g in R.groupby("pool"):
    g = g.sort_values("date")
    out["rmax_path"][p] = {"first": float(g.r_max.iloc[0]), "first_date": str(g.date.iloc[0].date()), "last": float(g.r_max.iloc[-1]),
                           "max": float(g.r_max.max()), "min": float(g.r_max.min()), "min_date": str(g.loc[g.r_max.idxmin(), "date"].date()),
                           "pre_shock": float(g[g.date <= "2026-04-18"].r_max.iloc[-1]),
                           "during": float(g[(g.date >= "2026-04-19") & (g.date <= "2026-05-06")].r_max.min())}
# realised freeze statistics (utilisation from daily state at 00:00 UTC)
for p in ["aave_core", "spark", "aave_lido"]:
    U = (dm[f"{p}_weth_debt"] / S[p]).loc["2026-04-19":"2026-06-30"]
    out["freeze"][p] = {"days_u_ge_099": int((U >= 0.99).sum()), "days_u_ge_0995": int((U >= 0.995).sum()),
                        "first_day_below_095": str(U[U < 0.95].index.min().date()) if (U < 0.95).any() else None,
                        "max_rb": float(dm.loc["2026-04-19":"2026-05-31", f"{p}_rb"].max())}
# Proposition 3 on the 18 Apr 2026 books: forced repayments only (no voluntary deleveraging, no new supply)
y = float(dm.loc["2026-04-18", "apr_stake_30d"])
grid = [0.03, 0.05, 0.0835, 0.10, 0.20, 0.50, 0.75, 1.22]
for p in ["aave_core", "spark", "aave_lido"]:
    g = P[(P.pool == p) & (P.date == "2026-04-18") & (P.cls == "eth_loop")].copy()
    s0, s1 = S.loc["2026-04-18", p], S.loc["2026-04-19", p]                    # WETH supply before / after the run
    debt = dm.loc["2026-04-19", f"{p}_weth_debt"]; u_opt = float(R[(R.pool == p) & (R.date <= "2026-04-18")].sort_values("date").u_opt.iloc[-1])
    dD = max(0.0, debt - u_opt * s1)                                         # debt reduction needed to restore U*
    lnhf = np.log(g.hf.clip(lower=1.0000001).values); w = g.wst.values; d = g.weth_debt.values
    rows = []
    for rmax in grid:
        spread = rmax - y
        T = lnhf / spread * 365 if spread > 0 else np.full(len(g), np.inf)  # days to HF=1 under a full freeze
        o = np.argsort(T); cumd = np.cumsum(d[o])
        H = float(T[o][np.searchsorted(cumd, dD)]) if dD > 0 and cumd[-1] >= dD else (0.0 if dD == 0 else np.inf)
        rows.append({"r_max": rmax, "horizon_days": H, "liq_share_30d": float(w[T <= 30].sum() / w.sum()),
                     "liq_share_7d": float(w[T <= 7].sum() / w.sum())})
    out["tradeoff"][p] = {"y": y, "u_opt": u_opt, "supply_before": float(s0), "supply_after": float(s1), "run_share": float(1 - s1 / s0),
                          "debt": float(debt), "dD_needed": float(dD), "loop_debt": float(d.sum()), "dD_over_loop_debt": float(dD / d.sum()) if d.sum() else None,
                          "grid": rows}
json.dump(out, open(f"{D}/processed/rate_design.json", "w"), indent=1)
print(json.dumps(out["rmax_path"], indent=1)); print(json.dumps(out["freeze"], indent=1))
for p, v in out["tradeoff"].items():
    print(p, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in v.items() if k != "grid"})
    for r in v["grid"]: print("   ", {k: round(x, 3) for k, x in r.items()})
