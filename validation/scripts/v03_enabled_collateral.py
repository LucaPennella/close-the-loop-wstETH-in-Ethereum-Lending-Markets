"""Deposited vs. enabled wstETH collateral, from the getUserConfiguration reads of v02.

Adds to the position panel the collateral flag (coll_flag), the enabled balance wst_enabled = wst * coll_flag, the
uncapped ratio P_w W / C, the enabled share s_wst_e = P_w W^e / C and the classification on enabled collateral
(cls_enabled), which is the one used in the paper. The stock measures are recomputed on enabled balances and every
observation whose class changes is listed.
Outputs: positions_enabled.parquet, enabled_collateral.json, reclassified_accounts.csv, snapshot_blocks.csv.
"""
import os, sys, json, glob
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
P = pd.read_parquet(f"{D}/processed/positions.parquet")
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
recs, meta = [], []
for f in sorted(glob.glob(f"{O}/reads/*.json")):
    r = json.load(open(f))
    iw, ie = r["id_wst"], r["id_weth"]
    for u, v in r["user_config"].items():
        c = int(v, 16) if v else None
        recs.append((r["pool"], pd.Timestamp(r["date"]), u, None if c is None else (c >> (2 * iw + 1)) & 1,
                     None if c is None else (c >> (2 * ie)) & 1))
    ts = pd.Timestamp(r["date"], tz="UTC").timestamp()
    meta.append({"pool": r["pool"], "date": r["date"], "block": r["block"], "block_ts": r["block_ts"], "offset_s": r["block_ts"] - ts,
                 "id_wst": iw, "id_weth": ie, "wst_reserve_lt": r["wst_reserve_lt"], "wst_reserve_emode_v30": r["wst_reserve_emode_v30"],
                 "n_users": len(r["user_config"]), "n_missing_cfg": sum(v is None for v in r["user_config"].values())})
F = pd.DataFrame(recs, columns=["pool", "date", "user", "coll_flag", "weth_borrow_flag"])
M = pd.DataFrame(meta); M.to_csv(f"{O}/snapshot_blocks.csv", index=False)
X = P.merge(F, on=["pool", "date", "user"], how="left")
assert X.coll_flag.notna().all(), "missing flags"
X["wst_enabled"] = X.wst * X.coll_flag
X["ratio_uncapped"] = np.where(X.coll_usd > 0, X.wst_usd / X.coll_usd, np.inf)
X["s_wst_e"] = np.where(X.coll_usd > 0, X.wst_enabled * X.px_wst / X.coll_usd, 0.0)
X["cls_deposited"] = X.has_debt & (X.s_wst >= 0.5) & (X.s_weth_debt >= 0.5)
X["cls_enabled"] = X.has_debt & (X.s_wst_e >= 0.5) & (X.s_weth_debt >= 0.5)
X.to_parquet(f"{O}/positions_enabled.parquet")
out = {"snapshot_blocks": {"n": int(len(M)), "distinct_dates": int(M.date.nunique()), "offset_s_min": float(M.offset_s.min()),
                           "offset_s_median": float(M.offset_s.median()), "offset_s_max": float(M.offset_s.max()),
                           "abs_offset_s_max": float(M.offset_s.abs().max()), "missing_cfg": int(M.n_missing_cfg.sum())}}
lev = X[X.has_debt]
out["panel"] = {"observations": int(len(X)), "levered_obs": int(len(lev)),
                "levered_obs_flag_off": int((lev.coll_flag == 0).sum()), "levered_wst_flag_off": float(lev.wst[lev.coll_flag == 0].sum()),
                "levered_wst_flag_off_share": float(lev.wst[lev.coll_flag == 0].sum() / lev.wst.sum()),
                "all_obs_flag_off": int((X.coll_flag == 0).sum()), "all_wst_flag_off_share": float(X.wst[X.coll_flag == 0].sum() / X.wst.sum()),
                "classified_obs_deposited": int(X.cls_deposited.sum()), "classified_obs_enabled": int(X.cls_enabled.sum()),
                "classified_obs_flag_off": int((X.cls_deposited & (X.coll_flag == 0)).sum()),
                "classified_wst_flag_off": float(X.wst[X.cls_deposited & (X.coll_flag == 0)].sum()),
                "max_s_wst_e": float(X.s_wst_e[X.coll_usd > 0].max()),
                "p999_s_wst_e": float(X.s_wst_e[X.coll_usd > 1].quantile(0.999))}
# diagnostic: does the uncapped ratio reveal the disabled cases?
d = lev.assign(over=lev.ratio_uncapped > 1.001)
out["diagnostic_uncapped_ratio"] = {"levered_obs_ratio_gt_1.001": int(d.over.sum()),
                                     "of_which_flag_off": int((d.over & (d.coll_flag == 0)).sum()),
                                     "flag_off_with_ratio_le_1.001": int((~d.over & (d.coll_flag == 0)).sum())}
# stock measures, deposited vs enabled
def stock(date):
    g = X[X.date == date]; sup = float(dm.loc[date, "wst_supply"])
    o = {}
    for k, c, w in [("deposited", "cls_deposited", "wst"), ("enabled", "cls_enabled", "wst_enabled")]:
        L = g[g[c]]
        o[k] = {"wst_classified": float(L[w].sum()), "share_supply": float(L[w].sum() / sup),
                "share_deposits": float(L[w].sum() / g.wst.sum()), "n": int(len(L)),
                "by_pool": {}}
        for p in ["aave_core", "spark", "aave_lido"]:
            Lp = L[L.pool == p].sort_values(w, ascending=False)
            if not len(Lp):
                continue
            tot_debt = float(dm.loc[date, f"{p}_weth_debt"])
            lv = Lp[np.isfinite(Lp.lev)]
            o[k]["by_pool"][p] = {"n": int(len(Lp)), "wst": float(Lp[w].sum()),
                                  "lev_w": float(np.average(lv.lev.clip(upper=50), weights=lv[w])) if len(lv) and lv[w].sum() > 0 else None,
                                  "hf_lt_105_w": float(Lp[w][Lp.hf < 1.05].sum() / Lp[w].sum()),
                                  "top1": float(Lp[w].iloc[0] / Lp[w].sum()), "top10": float(Lp[w].iloc[:10].sum() / Lp[w].sum()),
                                  "weth_debt_share": float(Lp.weth_debt.sum() / tot_debt)}
    return o
for name, d0 in [("peak_2025-05-01", "2025-05-01"), ("pre_2026-04-18", "2026-04-18"), ("final_2026-11-26", "2026-11-26")]:
    out[name] = stock(pd.Timestamp(d0))
# peak date under the enabled definition
agg = X.groupby("date").apply(lambda g: pd.Series({"dep": g.wst[g.cls_deposited].sum(), "en": g.wst_enabled[g.cls_enabled].sum()}), include_groups=False)
agg = agg.join(dm.wst_supply)
agg["sh_dep"], agg["sh_en"] = agg.dep / agg.wst_supply, agg.en / agg.wst_supply
out["peak_by_definition"] = {"deposited": [str(agg.sh_dep.idxmax().date()), float(agg.sh_dep.max())],
                             "enabled": [str(agg.sh_en.idxmax().date()), float(agg.sh_en.max())],
                             "max_abs_diff_share_supply": float((agg.sh_dep - agg.sh_en).abs().max())}
ch = X[X.cls_deposited != X.cls_enabled]
ch[["pool", "date", "user", "wst", "coll_usd", "debt_usd", "coll_flag", "ratio_uncapped", "s_wst", "s_wst_e", "s_weth_debt", "cls_deposited", "cls_enabled"]].to_csv(f"{O}/reclassified_accounts.csv", index=False)
out["reclassified"] = {"obs": int(len(ch)), "dropped": int((ch.cls_deposited & ~ch.cls_enabled).sum()), "added": int((~ch.cls_deposited & ch.cls_enabled).sum()),
                       "dropped_wst": float(ch.wst[ch.cls_deposited & ~ch.cls_enabled].sum()),
                       "distinct_accounts": int(ch.user.nunique())}
json.dump(out, open(f"{O}/enabled_collateral.json", "w"), indent=1, default=float)
print(json.dumps({k: v for k, v in out.items() if not k.startswith(("peak_2", "pre_", "final_"))}, indent=1, default=float))
for k in ["peak_2025-05-01", "final_2026-11-26"]:
    print(k, {d: (round(out[k][d]["share_supply"], 5), out[k][d]["n"], {p: (v["n"], round(v["wst"]), round(v["weth_debt_share"], 4)) for p, v in out[k][d]["by_pool"].items()}) for d in out[k]})
