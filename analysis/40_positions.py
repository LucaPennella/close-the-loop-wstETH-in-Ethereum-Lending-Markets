"""Position-level leverage, health and loop classification from the snapshots."""
import os, glob, json, zipfile
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
def snapshots():
    files = sorted(glob.glob(f"{D}/raw/snapshots/*.json"))
    if files:                                                     # folder written by 08_collect_position_snapshots
        for f in files:
            yield json.load(open(f))
    else:                                                         # archived copy shipped with the repository
        with zipfile.ZipFile(f"{D}/raw/snapshots.zip") as z:
            for n in sorted(x for x in z.namelist() if x.endswith(".json")):
                yield json.loads(z.read(n))
rows = []
for s in snapshots():
    df = pd.DataFrame(s["rows"], columns=s["cols"])
    if df.empty:
        continue
    df["pool"], df["date"], df["block"], df["px_wst"], df["px_weth"] = s["pool"], pd.Timestamp(s["date"]), s["block"], s["px_wst"], s["px_weth"]
    rows.append(df)
P = pd.concat(rows, ignore_index=True)
P["weth_debt"] = P.weth_debt.fillna(0)
P["wst_usd"] = P.wst * P.px_wst
P["weth_debt_usd"] = P.weth_debt * P.px_weth
P["s_wst"] = (P.wst_usd / P.coll_usd).clip(0, 1)                    # share of collateral that is wstETH
P["s_weth_debt"] = np.where(P.debt_usd > 0, (P.weth_debt_usd / P.debt_usd).clip(0, 1), 0)
P["has_debt"] = P.debt_usd > 1.0  # > 1 USD
# classes: wstETH-ETH carry loop (wstETH is the main collateral and WETH the main debt); wstETH as minor
# collateral inside another ETH loop (e.g. weETH/rsETH); directional leverage (mostly non-WETH debt); unlevered
P["cls"] = np.select([~P.has_debt, (P.s_weth_debt >= 0.5) & (P.s_wst >= 0.5), P.s_weth_debt >= 0.5],
                     ["unlevered", "eth_loop", "mixed_eth"], "other_debt")
P["equity_usd"] = P.coll_usd - P.debt_usd
P["lev"] = np.where(P.equity_usd > 0, P.coll_usd / P.equity_usd, np.nan)
P["ltv_used"] = P.debt_usd / P.coll_usd
P["hf"] = np.where(P.has_debt, P.hf, np.inf)
# shock needed to reach HF=1 if only the wstETH price (vs. debt) falls: HF*(1 - d*s_wst) = 1
P["delta_wst"] = np.where(P.has_debt, (1 - 1 / P.hf) / P.s_wst.replace(0, np.nan), np.inf)
# exchange rate wstETH/ETH implied by the oracle vs. the on-chain exchange rate
P = P.merge(dm[["spt", "apr_stake_30d", "aave_core_rb", "spark_rb", "aave_lido_rb", "aave_core_rs_wst", "spark_rs_wst", "aave_lido_rs_wst"]].reset_index(), on="date", how="left")
P["oracle_ratio"] = (P.px_wst / P.px_weth) / P.spt
P["rb"] = np.select([P.pool == "aave_core", P.pool == "spark"], [P.aave_core_rb, P.spark_rb], P.aave_lido_rb)
P["rs"] = np.select([P.pool == "aave_core", P.pool == "spark"], [P.aave_core_rs_wst, P.spark_rs_wst], P.aave_lido_rs_wst)
P = P.drop(columns=["aave_core_rb", "spark_rb", "aave_lido_rb", "aave_core_rs_wst", "spark_rs_wst", "aave_lido_rs_wst"])
P.to_parquet(f"{D}/processed/positions.parquet")
# aggregate per snapshot
def wavg(x, w):
    m = np.isfinite(x) & np.isfinite(w)
    return float(np.average(x[m], weights=w[m])) if m.any() and w[m].sum() > 0 else np.nan
def agg(g):
    lp = g[g.cls == "eth_loop"]; w = lp.wst
    return pd.Series({
        "n": len(g), "n_loop": len(lp), "n_other": int((g.cls == "other_debt").sum()), "n_mixed": int((g.cls == "mixed_eth").sum()),
        "wst_mixed": g.loc[g.cls == "mixed_eth", "wst"].sum(), "wst_unlev": g.loc[g.cls == "unlevered", "wst"].sum(),
        "wst_total": g.wst.sum(), "wst_loop": w.sum(), "wst_other": g.loc[g.cls == "other_debt", "wst"].sum(),
        "loop_share": w.sum() / g.wst.sum(), "weth_debt_loop": lp.weth_debt.sum(),
        "lev_w": wavg(lp.lev.clip(upper=50).values, w.values),
        "lev_med": lp.lev.median() if len(lp) else np.nan,
        "hf_w": wavg(lp.hf.clip(upper=10).values, w.values),
        "n_negequity": int((g.equity_usd <= 0).sum()),
        "share_lev_gt5": w[lp.lev > 5].sum() / w.sum() if len(lp) else np.nan,
        "share_lev_gt10": w[lp.lev > 10].sum() / w.sum() if len(lp) else np.nan,
        "share_hf_lt105": w[lp.hf < 1.05].sum() / w.sum() if len(lp) else np.nan,
        "share_hf_lt102": w[lp.hf < 1.02].sum() / w.sum() if len(lp) else np.nan,
        "top10_share": w.nlargest(10).sum() / w.sum() if len(lp) else np.nan,
        "top1_share": w.max() / w.sum() if len(lp) else np.nan,
        "oracle_ratio": g.oracle_ratio.median(), "px_wst": g.px_wst.iloc[0], "px_weth": g.px_weth.iloc[0],
        "emode_share_loop": (w[lp.emode > 0].sum() / w.sum()) if len(lp) else np.nan,
    })
A = P.groupby(["pool", "date"]).apply(agg, include_groups=False).reset_index()
A.to_parquet(f"{D}/processed/positions_agg.parquet")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(A[["pool", "date", "n", "n_loop", "wst_total", "wst_loop", "loop_share", "lev_w", "lev_med", "hf_w", "share_lev_gt10", "share_hf_lt105", "top10_share", "oracle_ratio"]].round(3).to_string())
