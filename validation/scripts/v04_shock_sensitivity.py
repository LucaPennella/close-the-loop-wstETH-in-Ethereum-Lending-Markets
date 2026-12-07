"""Oracle-shock sensitivity with threshold-weighted wstETH shares.

LT_w is the threshold that applies to an account's wstETH: its e-mode threshold if the category accepts wstETH as
collateral (collateral bitmap on v3.2, reserve e-mode category on v3.0/3.1), otherwise the reserve threshold. With
C_w = P_w W^e, C the enabled collateral and LTbar the reported weighted threshold, omega = C_w LT_w / (C LTbar), and a
relative price drop delta gives HF' = HF (1 - omega delta). The simpler weight s = min(1, P_w W / C) is kept for
comparison. Two checks: HF * D = C * LTbar, and LTbar = LT_w for accounts that hold only wstETH.
An account is at the boundary when HF' <= 1 and eligible for liquidation when HF' < 1.
Outputs: exact_shock.json, shock_table.csv (venue, date, shock, weight, largest accounts removed), leverage_cap.json.
"""
import os, json, glob
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
O = f"{ROOT}/validation/data"
X = pd.read_parquet(f"{O}/positions_enabled.parquet")
reads = {(r["pool"], r["date"]): r for r in (json.load(open(f)) for f in glob.glob(f"{O}/reads/*.json"))}
def lt_w(pool, date, emode):
    r = reads[(pool, str(date.date()))]
    base = r["wst_reserve_lt"]
    if not emode:
        return base
    e = r["emode"].get(str(int(emode)))
    if not e:
        return base
    if e["v"] == "3.2":
        return e["lt"] if (e.get("collateral_bitmap") or 0) >> r["id_wst"] & 1 else base
    return e["lt"] if r["wst_reserve_emode_v30"] == int(emode) else base
L = X[X.has_debt].copy()
keys = L[["pool", "date", "emode"]].drop_duplicates()
m = {(p, d, e): lt_w(p, d, e) for p, d, e in keys.itertuples(index=False)}
L["lt_w"] = [m[(p, d, e)] for p, d, e in zip(L.pool, L.date, L.emode)]
L["omega"] = np.where(L.coll_usd * L["lt"] > 0, L.wst_enabled * L.px_wst * L.lt_w / (L.coll_usd * L["lt"]), 0.0)
L["hf_identity_relerr"] = np.abs(L.hf * L.debt_usd - L.coll_usd * L["lt"]) / (L.coll_usd * L["lt"])
out = {}
ok = L[np.isfinite(L.hf) & (L.hf < 1e5)]
out["hf_reconciliation"] = {"n": int(len(ok)), "median_relerr": float(ok.hf_identity_relerr.median()),
                            "p99_relerr": float(ok.hf_identity_relerr.quantile(0.99)), "max_relerr": float(ok.hf_identity_relerr.max()),
                            "share_within_1e-3": float((ok.hf_identity_relerr <= 1e-3).mean())}
pure = L[L.s_wst_e >= 0.999]
out["lt_mapping_check_pure_wsteth"] = {"n": int(len(pure)), "share_lt_match_1bp": float((np.abs(pure["lt"] - pure.lt_w) <= 1e-4).mean()),
                                       "share_lt_match_10bp": float((np.abs(pure["lt"] - pure.lt_w) <= 1e-3).mean())}
cls = L[L.cls_enabled].copy()
out["omega_vs_proxy_classified"] = {"share_omega_gt_s_by_1pp": float((cls.omega > cls.s_wst + 0.01).mean()),
                                    "share_omega_lt_s_by_1pp": float((cls.omega < cls.s_wst - 0.01).mean()),
                                    "median_abs_diff": float(np.median(np.abs(cls.omega - cls.s_wst))),
                                    "max_omega": float(cls.omega.max())}
rows = []
dates = [pd.Timestamp("2025-04-07"), pd.Timestamp("2025-05-01"), pd.Timestamp("2026-04-18"), pd.Timestamp("2026-11-26")]
for d in dates:
    for pool in ["aave_core", "spark", "aave_lido"]:
        g = cls[(cls.pool == pool) & (cls.date == d)].sort_values("wst_enabled", ascending=False)
        for k in [0, 1, 5, 10]:
            h = g.iloc[k:]
            if not len(h):
                continue
            for delta in [0.01, 0.03, 0.05, 0.10, 0.20]:
                for meth, w in [("proxy", h.s_wst), ("exact", h.omega)]:
                    hf1 = h.hf * (1 - w * delta)
                    rows.append({"date": str(d.date()), "pool": pool, "excl_top": k, "delta": delta, "method": meth,
                                 "accounts": int(len(h)), "wst": float(h.wst_enabled.sum()),
                                 "wst_share_boundary": float(h.wst_enabled[hf1 <= 1].sum() / h.wst_enabled.sum()),
                                 "acct_share_boundary": float((hf1 <= 1).mean()),
                                 "wst_share_eligible": float(h.wst_enabled[hf1 < 1].sum() / h.wst_enabled.sum()),
                                 "wst_boundary": float(h.wst_enabled[hf1 <= 1].sum())})
T = pd.DataFrame(rows); T.to_csv(f"{O}/shock_table.csv", index=False)
piv = T[(T.excl_top == 0)].pivot_table(index=["date", "pool", "delta"], columns="method", values="wst_share_boundary")
out["max_abs_diff_exact_vs_proxy_wst_share"] = float((piv.exact - piv.proxy).abs().max())
# accounts whose boundary status differs between methods
diff = {}
for d in dates:
    g = cls[cls.date == d]
    for delta in [0.01, 0.03, 0.05, 0.10, 0.20]:
        a = g.hf * (1 - g.s_wst * delta) <= 1; b = g.hf * (1 - g.omega * delta) <= 1
        diff[f"{d.date()}_{delta}"] = {"status_changes": int((a != b).sum()), "wst_changes": float(g.wst_enabled[a != b].sum())}
out["status_changes"] = diff
f = T[(T.date == "2026-11-26") & (T.delta == 0.05) & (T.method == "exact")]
out["final_5pct_exact"] = f[["pool", "excl_top", "accounts", "wst_share_boundary", "acct_share_boundary", "wst_boundary"]].to_dict(orient="records")
json.dump(out, open(f"{O}/exact_shock.json", "w"), indent=1, default=float)
# leverage: positions above the 50x cap and positions with non-positive equity
lc = {}
for d in [pd.Timestamp("2025-05-01"), pd.Timestamp("2026-11-26")]:
    for pool in ["aave_core", "spark", "aave_lido"]:
        g = cls[(cls.pool == pool) & (cls.date == d)]
        fin = g[np.isfinite(g.lev)]
        def wq(v, w, q):
            o = np.argsort(v); cw = np.cumsum(w[o]) / w.sum(); return float(v[o][np.searchsorted(cw, q)])
        lc[f"{pool}_{d.date()}"] = {"n": int(len(g)), "n_nonpositive_equity": int((~np.isfinite(g.lev)).sum()),
                                    "wst_nonpositive_equity": float(g.wst[~np.isfinite(g.lev)].sum()),
                                    "n_capped": int((fin.lev > 50).sum()), "wst_capped": float(fin.wst[fin.lev > 50].sum()),
                                    "lev_w_capped": float(np.average(fin.lev.clip(upper=50), weights=fin.wst)),
                                    "lev_w_uncapped": float(np.average(fin.lev, weights=fin.wst)),
                                    "q50_w": wq(fin.lev.values, fin.wst.values, 0.5), "q90_w": wq(fin.lev.values, fin.wst.values, 0.9),
                                    "max_lev": float(fin.lev.max())}
json.dump(lc, open(f"{O}/leverage_cap.json", "w"), indent=1, default=float)
print(json.dumps(out, indent=1, default=float)[:5000]); print(json.dumps(lc, indent=1))
print(T[(T.date == "2026-11-26") & (T.excl_top == 0)].pivot_table(index=["pool", "delta"], columns="method", values="wst_share_boundary").round(3))
print(T[(T.date == "2025-05-01") & (T.excl_top == 0)].pivot_table(index=["pool", "delta"], columns="method", values="wst_share_boundary").round(3))
