"""Daily protocol metrics: staking yield, WETH borrow rates, carry spread, pool totals, Sky CR."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
L = [json.loads(l) for l in open(f"{D}/raw/daily_state.jsonl")]
rows = []
for r in L:
    x = {"date": pd.Timestamp(r["date"]), "block": r["block"], "spt": r.get("spt"), "wst_supply": r.get("wst_supply")}
    for p in ["aave_core", "spark", "aave_lido"]:
        x[f"{p}_wst"] = r.get(f"{p}:a_wst_supply"); x[f"{p}_weth_debt"] = r.get(f"{p}:weth_debt")
        rd = r.get(f"{p}:rd_weth"); x[f"{p}_rb"] = rd["varRate"] if rd else np.nan
        rw = r.get(f"{p}:rd_wst"); x[f"{p}_rs_wst"] = rw["liqRate"] if rw else np.nan
        x[f"{p}_wst_cfg"] = int(rw["config"]) if rw else None
    for ilk in ["WSTETH-A", "WSTETH-B"]:
        v, s = r.get(f"{ilk}:vat"), r.get(f"{ilk}:spot")
        jb = r.get(f"{ilk}:join_bal")
        if v and s and jb is not None:
            debt = v["Art"] * v["rate"]; px = v["spot"] * s["mat"]
            x[f"{ilk}_debt"] = debt; x[f"{ilk}_coll"] = jb; x[f"{ilk}_cr"] = jb * px / debt if debt > 0 else np.nan
            x[f"{ilk}_mat"] = s["mat"]; x[f"{ilk}_px"] = px
    rows.append(x)
d = pd.DataFrame(rows).sort_values("date").drop_duplicates("date").set_index("date")
# staking yield from the wstETH exchange rate (30-day trailing, continuously compounded, annualised)
d["apr_stake_30d"] = np.log(d.spt / d.spt.shift(30)) * 365 / 30
d["apr_stake_7d"] = np.log(d.spt / d.spt.shift(7)) * 365 / 7
for p in ["aave_core", "spark", "aave_lido"]:
    d[f"{p}_carry"] = d.apr_stake_30d + d[f"{p}_rs_wst"].fillna(0) - d[f"{p}_rb"]
    cfg = d[f"{p}_wst_cfg"].dropna().astype(object)
    d.loc[cfg.index, f"{p}_wst_ltv"] = [ (int(c) & 0xFFFF) / 1e4 for c in cfg]
    d.loc[cfg.index, f"{p}_wst_lt"] = [ ((int(c) >> 16) & 0xFFFF) / 1e4 for c in cfg]
d = d.drop(columns=[c for c in d.columns if c.endswith("_cfg")])
d.to_parquet(f"{D}/processed/daily_metrics.parquet")
# summary statistics used in the text
s = {}
for p in ["aave_core", "spark", "aave_lido"]:
    c = d[f"{p}_carry"].dropna()
    if len(c):
        s[p] = {"days": int(len(c)), "neg_carry_share": float((c < 0).mean()), "mean_carry": float(c.mean()), "min_carry": float(c.min()),
                "min_date": str(c.idxmin().date()), "mean_rb": float(d[f"{p}_rb"].dropna().mean()), "max_rb": float(d[f"{p}_rb"].max()),
                "max_rb_date": str(d[f"{p}_rb"].idxmax().date())}
s["apr_stake_mean_2023_2026"] = float(d.loc["2023-02-01":, "apr_stake_30d"].mean())
s["apr_stake_last"] = float(d.apr_stake_30d.dropna().iloc[-1])
for ilk in ["WSTETH-A", "WSTETH-B"]:
    s[ilk] = {"cr_median": float(d[f"{ilk}_cr"].median()), "mat": float(d[f"{ilk}_mat"].dropna().iloc[-1]),
              "debt_last": float(d[f"{ilk}_debt"].dropna().iloc[-1]), "coll_last": float(d[f"{ilk}_coll"].dropna().iloc[-1]),
              "coll_max": float(d[f"{ilk}_coll"].max()), "coll_max_date": str(d[f"{ilk}_coll"].idxmax().date())}
json.dump(s, open(f"{D}/processed/daily_summary.json", "w"), indent=1)
print(json.dumps(s, indent=1))
