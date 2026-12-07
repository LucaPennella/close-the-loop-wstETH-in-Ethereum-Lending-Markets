"""Write output/review_numbers.tex, one LaTeX macro per number of the validation results (v01-v12 outputs)."""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
O = f"{ROOT}/validation/data"
J = lambda f: json.load(open(f"{O}/{f}"))
EC, XS, NM, FE, AV = J("enabled_collateral.json"), J("exact_shock.json"), J("net_matching.json"), J("funding_path_estimates.json"), J("account_validation.json")
LC = J("leverage_cap.json")
T = pd.read_csv(f"{O}/shock_table.csv")
X = pd.read_csv(f"{O}/account_validation.csv")
P = pd.read_parquet(f"{O}/positions_enabled.parquet")
pct = lambda x, d=1: f"{100 * x:.{d}f}\\%"
num = lambda x: f"{x:,.0f}".replace(",", "{,}")
V = {"aave_core": "Core", "spark": "Spark", "aave_lido": "Lido"}
m = {}
# snapshots
sb = EC["snapshot_blocks"]
m["SnapOffsetMed"] = f"{abs(sb['offset_s_median']):.0f}"; m["SnapOffsetMaxMin"] = f"{sb['abs_offset_s_max'] / 60:.0f}"
# enabled collateral
pn = EC["panel"]
m["FlagOffObs"] = num(pn["all_obs_flag_off"]); m["FlagOffShare"] = pct(pn["all_wst_flag_off_share"], 2)
m["FlagOffLevObs"] = num(pn["levered_obs_flag_off"]); m["FlagOffLevWst"] = num(pn["levered_wst_flag_off"])
m["FlagCheckedObs"] = num(pn["observations"]); m["ClsObs"] = num(pn["classified_obs_deposited"])
# peak on 7 April 2025 (all snapshots, including event dates)
P0 = P[P.date == "2025-04-07"]; dm = pd.read_parquet(f"{ROOT}/data/processed/daily_metrics.parquet")
m["AprPeakShare"] = pct(P0.wst[P0.cls_enabled].sum() / dm.loc["2025-04-07", "wst_supply"])
m["AprPeakWst"] = num(P0.wst[P0.cls_enabled].sum())
# shock sensitivity
hr = XS["hf_reconciliation"]; m["HFMaxErr"] = f"{hr['max_relerr'] * 100:.3f}\\%"; m["HFObs"] = num(hr["n"])
lt = XS["lt_mapping_check_pure_wsteth"]; m["LTMatchOne"] = pct(lt["share_lt_match_1bp"]); m["LTMatchTen"] = pct(lt["share_lt_match_10bp"], 0); m["LTPureObs"] = num(lt["n"])
ov = XS["omega_vs_proxy_classified"]; m["OmegaGtShare"] = pct(ov["share_omega_gt_s_by_1pp"])
for p in V:
    f = T[(T.date == "2026-11-26") & (T.method == "exact") & (T.pool == p)]
    W = {0.01: "One", 0.03: "Three", 0.05: "Five", 0.10: "Ten", 0.20: "Twenty", 1: "One", 5: "Five", 10: "Ten"}
    for d in [0.01, 0.03, 0.05, 0.10, 0.20]:
        m[f"Shock{V[p]}{W[d]}"] = pct(f[(f.delta == d) & (f.excl_top == 0)].wst_share_boundary.iloc[0])
    for k in [1, 5, 10]:
        m[f"Shock{V[p]}FiveEx{W[k]}"] = pct(f[(f.delta == 0.05) & (f.excl_top == k)].wst_share_boundary.iloc[0])
    m[f"Shock{V[p]}FiveAcct"] = pct(f[(f.delta == 0.05) & (f.excl_top == 0)].acct_share_boundary.iloc[0])
m["LevMaxFinal"] = f"{max(v['max_lev'] for v in LC.values()):.1f}"
# net matching and funding paths
for p in V:
    r = NM[p]
    m[f"RoundTrip{V[p]}"] = pct(r["roundtrip_share_of_gross_atomic"]); m[f"NetDepGross{V[p]}"] = pct(r["net_deposit_over_gross"])
    m[f"NetCons{V[p]}"] = pct(r["net_construction_share"]); m[f"NetConsHalf{V[p]}"] = pct(r["net_construction_share_rho_ge_0.5"])
    m[f"NetConsNine{V[p]}"] = pct(r["net_construction_share_rho_ge_0.9"]); m[f"NetUnw{V[p]}"] = pct(r["net_unwind_share"])
    m[f"NetTopTen{V[p]}"] = pct(r["net_top10_share"], 0); m[f"NetExTen{V[p]}"] = pct(r["net_construction_share_excl_top10"])
    m[f"NetConsAcc{V[p]}"] = num(r["net_construction_accounts"]); m[f"EtwoHalf{V[p]}"] = pct(r["E2_share_within_net_rho_ge_0.5"], 0)
    e = FE[p]; m[f"FPRec{V[p]}"] = pct(e["estimate"]["E3_recursion"], 0); m[f"FPMig{V[p]}"] = pct(e["estimate"]["loop_migration"], 0)
    m[f"FPInc{V[p]}"] = pct(e["estimate"]["inconclusive"], 0)
    m[f"FPRecCI{V[p]}"] = f"{100 * e['ci95']['E3_recursion'][0]:.0f}--{100 * e['ci95']['E3_recursion'][1]:.0f}"
    m[f"FPMigCI{V[p]}"] = f"{100 * e['ci95']['loop_migration'][0]:.0f}--{100 * e['ci95']['loop_migration'][1]:.0f}"
    m[f"FPSampVol{V[p]}"] = pct(e["sampled_volume_share"], 0)
m["FPSampleN"] = num(sum(FE[p]["sampled_groups"] for p in V))
# account validation (census labels on census pairs only)
cen = X[X.stratum == "census"]; lab = dict(zip(zip(cen.pool, cen.user), cen.label))
for tag, d in [("Peak", "2025-05-01"), ("Pre", "2026-04-18"), ("Fin", "2026-11-26")]:
    g = P[(P.date == d) & P.cls_enabled]
    L = pd.Series([lab.get((p, u)) for p, u in zip(g.pool, g.user)], index=g.index)
    w = g.wst / g.wst.sum()
    m[f"Cov{tag}"] = pct(w[L.notna()].sum())
    for k, n in [("confirmed_recursion", "Atom"), ("confirmed_recursion_multitx", "Multi"), ("migrated_loop", "Mig"),
                 ("consistent_inconclusive", "Inc"), ("alternative_use", "Alt")]:
        m[f"Lab{n}{tag}"] = pct(w[L == k].sum())
    m[f"LabRec{tag}"] = pct(w[L.isin(["confirmed_recursion", "confirmed_recursion_multitx"])].sum())
    m[f"LabLoop{tag}"] = pct(w[L.isin(["confirmed_recursion", "confirmed_recursion_multitx", "migrated_loop"])].sum())
    m[f"Bound{tag}"] = pct(w[L.isna() | (L == "consistent_inconclusive") | (L == "alternative_use")].sum())
m["CensusPairs"] = num(len(cen)); m["CensusAccounts"] = num(cen.user.nunique())
r = X[X.stratum == "random"]; c = X[X.stratum == "control"]
m["RandN"] = num(len(r)); m["RandConf"] = num(r.label.isin(["confirmed_recursion", "confirmed_recursion_multitx", "migrated_loop"]).sum())
m["RandConfShare"] = pct(AV["random"]["confirmed_rate"]); m["RandConfCI"] = f"{100 * AV['random']['confirmed_wilson95'][0]:.0f}--{100 * AV['random']['confirmed_wilson95'][1]:.0f}\\%"
m["RandAlt"] = num((r.label == "alternative_use").sum()); m["RandAltCI"] = f"{100 * AV['random']['alternative_use_wilson95'][0]:.1f}--{100 * AV['random']['alternative_use_wilson95'][1]:.1f}\\%"
m["RandInc"] = num((r.label == "consistent_inconclusive").sum())
m["CtrlN"] = num(len(c)); m["CtrlConf"] = num(c.label.isin(["confirmed_recursion", "confirmed_recursion_multitx", "migrated_loop"]).sum())
for k, v in [("RandAtom", "confirmed_recursion"), ("RandMulti", "confirmed_recursion_multitx"), ("RandMig", "migrated_loop")]:
    m[k] = num((r.label == v).sum())
for k, v in [("CenAtom", "confirmed_recursion"), ("CenMulti", "confirmed_recursion_multitx"), ("CenMig", "migrated_loop"), ("CenInc", "consistent_inconclusive"), ("CenAlt", "alternative_use")]:
    m[k] = num((cen.label == v).sum())
m["ReceiptsN"] = num(len(os.listdir(f"{O}/receipts")))
assert all(k.isalpha() for k in m), [k for k in m if not k.isalpha()]
out = f"{ROOT}/output/review_numbers.tex"; os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w") as f:
    f.write("% Auto-generated by validation/scripts/v15_numbers.py -- do not edit by hand.\n")
    for k, v in m.items():
        f.write(f"\\newcommand{{\\r{k}}}{{{v}\\xspace}}\n")
print(len(m), "macros"); print({k: m[k] for k in list(m)[:200]})
