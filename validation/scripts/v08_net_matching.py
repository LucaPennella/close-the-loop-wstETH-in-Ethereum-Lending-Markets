"""Net deposit-borrow matching per venue, transaction and beneficiary.

Many same-transaction deposit-borrow groups also withdraw wstETH (position migrations, e-mode switches, flash-loan
rebalances), so gross matching overstates construction. Each group is therefore netted: dC = supplied - withdrawn
wstETH, dD = borrowed - repaid WETH. Net construction means dC > 0 and dD > 0, with rho = dD / (dC * rate), which
equals 1 - 1/L for the added collateral; net unwinds have dC < 0 and dD < 0. Shares are taken over net deposits (the
sum of positive dC). The E2 flag of v07 is attached to the construction groups.
Outputs: net_matching.json, net_groups_<pool>.parquet, net_construction_<pool>.parquet.
"""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
spt = dm[["block", "spt"]].dropna().sort_values("block")
out = {}
for pool in ["aave_core", "spark", "aave_lido"]:
    e = pd.read_parquet(f"{D}/processed/events_{pool}.parquet")
    k = ["tx", "onBehalfOf"]
    S = e[(e.event == "Supply") & (e.reserve == WST)].groupby(k).agg(block=("block", "min"), S=("amount", "sum"))
    W = e[(e.event == "Withdraw") & (e.reserve == WST)].groupby(k).agg(blockw=("block", "min"), W=("amount", "sum"))
    B = e[(e.event == "Borrow") & (e.reserve == WETH)].groupby(k).amount.sum().rename("B")
    R = e[(e.event == "Repay") & (e.reserve == WETH)].groupby(k).amount.sum().rename("R")
    g = S.join(W, how="outer").join(B, how="outer").join(R, how="outer").fillna(0).reset_index()
    g = g[(g.S > 0) | (g.W > 0)]
    g["block"] = np.where(g.block > 0, g.block, g.blockw).astype(int)
    g = pd.merge_asof(g.sort_values("block"), spt, on="block", direction="backward")
    g["dC"], g["dD"] = g.S - g.W, g.B - g.R
    g["rho"] = np.where(g.dC > 0, g.dD / (g.dC * g.spt), np.nan)
    g["roundtrip"] = np.minimum(g.S, g.W)
    gross = g.S.sum(); netdep = g.dC.clip(lower=0).sum(); netwd = (-g.dC).clip(lower=0).sum()
    gross_atomic = g.S[(g.S > 0) & (g.B > 0)].sum()
    cons = g[(g.dC > 0) & (g.dD > 0)]
    unw = g[(g.dC < 0) & (g.dD < 0)]
    r = {"gross_supply": float(gross), "gross_atomic_share": float(gross_atomic / gross),
         "roundtrip_share_of_gross_supply": float(g.roundtrip.sum() / gross),
         "roundtrip_share_of_gross_atomic": float(g.roundtrip[(g.S > 0) & (g.B > 0)].sum() / gross_atomic),
         "net_deposit_volume": float(netdep), "net_deposit_over_gross": float(netdep / gross),
         "net_construction_share": float(cons.dC.sum() / netdep), "net_construction_groups": int(len(cons)),
         "net_construction_accounts": int(cons.onBehalfOf.nunique())}
    for q in [0.25, 0.5, 0.75, 0.9]:
        r[f"net_construction_share_rho_ge_{q}"] = float(cons.dC[cons.rho >= q].sum() / netdep)
    r["net_unwind_share"] = float((-unw.dC).sum() / netwd)
    for q in [0.5]:
        ru = (-unw.dD) / ((-unw.dC) * unw.spt)
        r[f"net_unwind_share_rho_ge_{q}"] = float((-unw.dC)[ru >= q].sum() / netwd)
    # E2 flag from v07 (computed on gross groups), attached to the net construction groups
    ev2 = pd.read_parquet(f"{O}/atomic_evidence_{pool}.parquet")[["tx", "onBehalfOf", "acquired_wst", "src_mint", "src_amm", "src_own", "src_lending", "src_venue_withdrawal", "src_fluid_ambiguous", "src_other", "src_unprobed"]]
    cons = cons.merge(ev2, on=["tx", "onBehalfOf"], how="left")
    cons["acquired_wst"] = cons.acquired_wst.fillna(0)
    cons["E2"] = (np.minimum(cons.acquired_wst, cons.dC) * cons.spt) >= 0.5 * cons.dD
    hi = cons[cons.rho >= 0.5]
    r["E2_share_of_net_rho_ge_0.5"] = float(hi.dC[hi.E2].sum() / netdep)
    r["E2_share_within_net_rho_ge_0.5"] = float(hi.dC[hi.E2].sum() / hi.dC.sum()) if len(hi) else None
    src = {c[4:]: float(hi[c].fillna(0).sum()) for c in hi.columns if c.startswith("src_")}
    tot = sum(src.values())
    r["source_mix_net_rho_ge_0.5"] = {k: v / tot for k, v in src.items()} if tot else {}
    c = cons.groupby("onBehalfOf").dC.sum().sort_values(ascending=False)
    r["net_top1_share"] = float(c.iloc[0] / c.sum()); r["net_top10_share"] = float(c.iloc[:10].sum() / c.sum())
    rest = cons[~cons.onBehalfOf.isin(c.index[:10])]; g_rest = g[~g.onBehalfOf.isin(c.index[:10])]
    r["net_construction_share_excl_top10"] = float(rest.dC.sum() / g_rest.dC.clip(lower=0).sum())
    r["net_construction_share_rho_ge_0.5_excl_top10"] = float(rest.dC[rest.rho >= 0.5].sum() / g_rest.dC.clip(lower=0).sum())
    # quarterly series for fig_mechanics
    import sys; sys.path.insert(0, f"{ROOT}/analysis"); import blocks
    g["q"] = pd.PeriodIndex(pd.to_datetime([blocks.ts_of(b) for b in g.block], unit="s"), freq="Q")
    cons2 = g[(g.dC > 0) & (g.dD > 0)]
    qs = pd.DataFrame({"net_dep": g.dC.clip(lower=0).groupby(g.q).sum(),
                       "net_cons": cons2.dC.groupby(cons2.q).sum(),
                       "net_cons_rho50": cons2.dC[cons2.rho >= 0.5].groupby(cons2.q[cons2.rho >= 0.5]).sum(),
                       "gross": g.S.groupby(g.q).sum(), "gross_atomic": g.S[(g.S > 0) & (g.B > 0)].groupby(g.q[(g.S > 0) & (g.B > 0)]).sum()}).fillna(0)
    qs.index = qs.index.astype(str); r["quarterly"] = qs.to_dict(orient="index")
    out[pool] = r
    g.to_parquet(f"{O}/net_groups_{pool}.parquet"); cons.to_parquet(f"{O}/net_construction_{pool}.parquet")
json.dump(out, open(f"{O}/net_matching.json", "w"), indent=1)
print(json.dumps({p: {k: v for k, v in r.items() if k != "quarterly"} for p, r in out.items()}, indent=1))
