"""Write output/numbers.tex: one LaTeX macro per number taken from the analysis outputs."""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data"); OUT = os.path.join(os.path.dirname(__file__), "..", "output", "numbers.tex")
J = lambda f: json.load(open(f"{D}/processed/{f}"))
mech, risk, ev, val, daily, debt, case = J("mechanics_summary.json"), J("risk_summary.json"), J("event_rseth.json"), J("validation.json"), J("daily_summary.json"), J("debt_composition.json"), J("case_launch_day_summary.json")
A = pd.read_parquet(f"{D}/processed/positions_agg.parquet"); P = pd.read_parquet(f"{D}/processed/positions.parquet")
C = pd.read_csv(f"{D}/processed/collateral_composition_monthly.csv", parse_dates=["date"]).set_index("date")
cust = pd.read_parquet(f"{D}/processed/custody_daily.parquet"); cust["date"] = pd.to_datetime(cust.date); cust = cust.set_index("date")
T = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["source"])
m = {}
pct = lambda x, d=1: f"{100*x:.{d}f}\\%"
num = lambda x: f"{x:,.0f}".replace(",", "{,}")
k = lambda x: f"{x/1e3:,.0f}k".replace(",", "{,}")
# data
m["NTransfers"] = num(len(T)); m["NTransfersRPC"] = num((T.source == "rpc").sum()); m["NTransfersAFT"] = num((T.source == "aft").sum())
ev_counts = {p: len(pd.read_parquet(f"{D}/processed/events_{p}.parquet")) for p in ["aave_core", "spark", "aave_lido"]}
m["NEvents"] = num(sum(ev_counts.values())); m["NEventsCore"] = num(ev_counts["aave_core"]); m["NEventsSpark"] = num(ev_counts["spark"]); m["NEventsLido"] = num(ev_counts["aave_lido"])
m["NSnapshots"] = str(int(A.shape[0])); m["NPositionRows"] = num(len(P)); m["NAccounts"] = num(P.user.nunique())
m["NLoopersEver"] = num(P[P.cls == "eth_loop"].user.nunique())
m["NDays"] = num(len(pd.read_parquet(f"{D}/processed/daily_metrics.parquet")))
m["NBalanceTransfers"] = num(sum(len(v) for v in json.load(open(f"{D}/raw/atoken_balance_transfers.json")).values()))
m["ValMaxErr"] = f"{100*val['max_abs_rel_err']:.3f}\\%"; m["ValMedErr"] = f"{val['median_abs_rel_err']:.0e}".replace("e-0", "\\times10^{-") + "}"
# custody
last = cust.iloc[-1]; m["SupplyEnd"] = num(last.supply)
m["ShareAaveSparkEnd"] = pct((last["Aave V3 Core"] + last["Spark"] + last["Aave V3 Lido"]) / last.supply)
m["ShareSparkEnd"] = pct(last["Spark"] / last.supply); m["ShareCoreEnd"] = pct(last["Aave V3 Core"] / last.supply)
m["ShareMorphoEnd"] = pct(last["Morpho Blue"] / last.supply)
sky = cust[["Sky WSTETH-A", "Sky WSTETH-B"]].sum(axis=1) / cust.supply
m["SkyPeakShare"] = pct(sky.loc["2022-01-01":].max(), 0); m["SkyPeakDate"] = sky.loc["2022-01-01":].idxmax().strftime("%B %Y")
# composition
pk = C.loop_pct.idxmax(); m["LoopPeakShare"] = pct(C.loop_pct.max()); m["LoopPeakDate"] = pk.strftime("%B %Y")
m["CollPeakShare"] = pct(C.coll_pct.max()); m["CollPeakDate"] = C.coll_pct.idxmax().strftime("%B %Y")
m["LevPeakShare"] = pct(C.lev_pct.max()); m["LevPeakDate"] = C.lev_pct.idxmax().strftime("%B %Y")
lastC = C.iloc[-1]; m["LoopShareEnd"] = pct(lastC.loop_pct); m["CollShareEnd"] = pct(lastC.coll_pct); m["LevShareEnd"] = pct(lastC.lev_pct)
L = A[A.date == "2026-11-26"].set_index("pool")
for p, n in [("aave_core", "Core"), ("spark", "Spark"), ("aave_lido", "Lido")]:
    r = L.loc[p]
    m[f"Lev{n}"] = f"{r.lev_w:.1f}"; m[f"HFlow{n}"] = pct(r.share_hf_lt105, 0); m[f"TopTen{n}"] = pct(r.top10_share, 0)
    m[f"TopOne{n}"] = pct(r.top1_share, 0); m[f"NLoop{n}"] = str(int(r.n_loop)); m[f"WstLoop{n}"] = k(r.wst_loop)
    m[f"Emode{n}"] = pct(r.emode_share_loop, 0)
    d = risk["lev_dist"][p]; m[f"LevMed{n}"] = f"{d['q50_w']:.1f}"; m[f"LevNinety{n}"] = f"{d['q90_w']:.1f}"
    cv = risk["curves"][p]["2026-11-26"]; g = risk["shock_grid"]
    m[f"ShockOne{n}"] = pct(cv[g.index(0.01)], 0); m[f"ShockTwo{n}"] = pct(cv[g.index(0.02)], 0); m[f"ShockFive{n}"] = pct(cv[g.index(0.05)], 0); m[f"ShockThree{n}"] = pct(cv[g.index(0.03)], 0)
    ds = risk["debt_share"][p]; m[f"DebtShareEnd{n}"] = pct(ds["2026-11-26"], 0)
    cs = risk["carry"][p]["scenarios"]; m[f"CarryTwentyNinety{n}"] = pct(cs["20pp"]["share_90d"], 0); m[f"CarryFiftyThirty{n}"] = pct(cs["50pp"]["share_30d"], 0)
    mm = mech[p]
    m[f"Atomic{n}"] = pct(mm["atomic_share_volume"], 0); m[f"AtomicFL{n}"] = pct(mm["atomic_with_aave_flashloan_share"], 0)
    m[f"Iter{n}"] = pct(mm["iterative_share_volume"], 1); m[f"IterSess{n}"] = num(mm["iterative_sessions"]); m[f"IterMax{n}"] = str(mm["iterative_rounds_max"])
    m[f"Unwind{n}"] = pct(mm["atomic_unwind_share_volume"], 0); m[f"Supplied{n}"] = f"{mm['wst_supplied']/1e6:.1f}M"; m[f"Accounts{n}"] = num(mm["accounts"])
    ln = mm["liq_by_debt_class_n"]; lw = mm["liq_by_debt_class_wst"]
    m[f"LiqN{n}"] = num(mm["liq_n"]); m[f"LiqStableN{n}"] = num(ln.get("stablecoin", 0)); m[f"LiqWethN{n}"] = num(ln.get("WETH", 0)); m[f"LiqOtherN{n}"] = num(ln.get("other", 0))
    m[f"LiqWst{n}"] = num(mm["liq_wst_seized"]); m[f"LiqStableWst{n}"] = num(lw.get("stablecoin", 0)); m[f"LiqWethWst{n}"] = num(lw.get("WETH", 0)); m[f"LiqOtherWst{n}"] = num(lw.get("other", 0))
    m[f"LiqStableShare{n}"] = pct(lw.get("stablecoin", 0) / mm["liq_wst_seized"], 0)
    m[f"LiqWethShare{n}"] = pct(lw.get("WETH", 0) / mm["liq_wst_seized"], 1)
    dd = debt.get(f"{p}:2026-11-26", {}); m[f"UsdDebtWst{n}"] = pct(dd.get("wst_by_dominant_debt", {}).get("USD", 0), 0); m[f"EthDebtWst{n}"] = pct(dd.get("wst_by_dominant_debt", {}).get("ETH", 0), 0)
    dsk = sorted(ds); m[f"DebtShareFirst{n}"] = pct(ds[dsk[0]], 0)
m["DebtShareCoreMaxEarly"] = pct(max(v for kk, v in risk["debt_share"]["aave_core"].items() if kk < "2024-01-02"), 0)
m["TransferPoolShareAll"] = pct(mech["transfer_volume_in_pool_txs_total"], 0)
for y in ["2023", "2024", "2025", "2026"]:
    m[f"TransferPoolShare{['','','','','A','B','C','D'][int(y)-2019]}"] = pct(mech["transfer_volume_in_pool_txs"][y]["share_vol"], 0)
m["TransferVolTwentySix"] = f"{mech['transfer_volume_in_pool_txs']['2026']['vol']/1e6:.0f}M"
# carry
m["StakeAPRMean"] = pct(daily["apr_stake_mean_2023_2026"], 1)
for p, n in [("aave_core", "Core"), ("spark", "Spark"), ("aave_lido", "Lido")]:
    m[f"NegCarry{n}"] = pct(daily[p]["neg_carry_share"], 1); m[f"MaxRb{n}"] = pct(daily[p]["max_rb"], 0)
    m[f"MaxRbDate{n}"] = pd.Timestamp(daily[p]["max_rb_date"]).strftime("%-d %B %Y")
m["SkyCrA"] = f"{daily['WSTETH-A']['cr_median']:.1f}"; m["SkyCrB"] = f"{daily['WSTETH-B']['cr_median']:.1f}"
m["SkyCollPeak"] = k(daily["WSTETH-A"]["coll_max"] + daily["WSTETH-B"]["coll_max"])
m["SkyCollEnd"] = k(daily["WSTETH-A"]["coll_last"] + daily["WSTETH-B"]["coll_last"])
# event
e = ev
m["EvCoreAllDrop"] = pct(1 - e["aave_core"]["wst_all_t1"] / e["aave_core"]["wst_all_t0"], 0)
m["EvCoreLoopDrop"] = pct(1 - e["aave_core"]["wst_loop_t1"] / e["aave_core"]["wst_loop_t0"], 0)
m["EvCoreLoopT"] = k(e["aave_core"]["wst_loop_t0"]); m["EvCoreLoopTT"] = k(e["aave_core"]["wst_loop_t1"])
m["EvSparkAllRise"] = pct(e["spark"]["wst_all_t1"] / e["spark"]["wst_all_t0"] - 1, 0)
m["EvSparkLoopRise"] = pct(e["spark"]["wst_loop_t1"] / e["spark"]["wst_loop_t0"] - 1, 0)
m["EvLidoLoopDrop"] = pct(1 - e["aave_lido"]["wst_loop_t1"] / e["aave_lido"]["wst_loop_t0"], 0)
m["EvCoreNegDays"] = str(e["aave_core"]["days_neg_carry_apr18_may18"]); m["EvCoreRbMax"] = pct(e["aave_core"]["rb_max_apr18_may18"], 1)
m["EvMovedN"] = str(e["core_to_spark"]["n_addresses"]); m["EvMovedCore"] = k(e["core_to_spark"]["core_loop_wst_t0"]); m["EvMovedSpark"] = k(e["core_to_spark"]["spark_wst_t1"])
m["EvTopFiveReducers"] = pct(e["core_loop_reduction_by_top5_reducers_share"], 0)
m["EvNLoopCoreT"] = str(e["aave_core"]["n_loop_t0"]); m["EvNLoopCoreTT"] = str(e["aave_core"]["n_loop_t1"])
# case study
m["CaseN"] = str(case["n_tx"]); m["CaseSenders"] = str(case["n_senders"]); m["CaseMigr"] = str(case["by_channel"].get("V2->V3 migration helper", 0))
m["CaseDirect"] = str(case["by_channel"].get("Direct Pool call", 0)); m["CaseAuto"] = str(case["by_channel"].get("Automation recipe (smart wallet)", 0))
m["CaseSwap"] = str(case["by_channel"].get("Swap adapter", 0)); m["CaseWallet"] = str(case["by_channel"].get("Smart-wallet module", 0))
m["CaseMedLogs"] = str(int(case["median_logs_per_tx"])); m["CaseMaxLogs"] = str(case["max_logs_per_tx"])
m["CaseWst"] = num(case["wst_supplied_total"]); m["CaseMigrSteth"] = str(case["migrations_from_v2_steth"])
lp = case["iterative_loopers"]
fast = min([l for l in lp if "WETH" in l["borrowed"]], key=lambda l: l["minutes"])
m["CaseFastActions"] = str(len(fast["sequence"])); m["CaseFastMinutes"] = f"{fast['minutes']:.0f}"
longl = max(lp, key=lambda l: l["minutes"]); m["CaseLongHours"] = f"{longl['minutes']/60:.1f}"
m["CaseNLoopers"] = str(len(lp))
rt = J("robustness_turnover.json")
th = rt["threshold_sensitivity"]["2026-11-26"]; m["RobLoopMin"] = pct(min(th.values())); m["RobLoopMax"] = pct(max(th.values()))
thp = rt["threshold_sensitivity"]["2025-05-01"]; m["RobLoopPeakMin"] = pct(min(thp.values())); m["RobLoopPeakMax"] = pct(max(thp.values()))
for y, n in [("2023", "A"), ("2024", "B"), ("2025", "C"), ("2026", "D")]:
    m[f"TurnAll{n}"] = f"{rt['turnover'][y]['turnover_all']:.0f}"; m[f"TurnEx{n}"] = f"{rt['turnover'][y]['turnover_ex_pool']:.0f}"
rd = J("rate_design.json"); oc = J("oracle_counterfactual.json")
for p, n in [("aave_core", "Core"), ("spark", "Spark"), ("aave_lido", "Lido")]:
    rp = rd["rmax_path"][p]
    m[f"RmaxFirst{n}"] = pct(rp["first"], 0); m[f"RmaxLast{n}"] = pct(rp["last"], 0); m[f"RmaxPre{n}"] = pct(rp["pre_shock"], 1)
    m[f"RmaxDuring{n}"] = pct(rp["during"], 0); m[f"RmaxMax{n}"] = pct(rp["max"], 0)
    fz = rd["freeze"][p]; m[f"FreezeDays{n}"] = str(fz["days_u_ge_099"])
    to = rd["tradeoff"][p]; m[f"RunShare{n}"] = pct(to["run_share"], 0); m[f"NeedDebt{n}"] = k(to["dD_needed"]); m[f"NeedLoopShare{n}"] = pct(to["dD_over_loop_debt"], 0)
    gg = {round(r["r_max"], 4): r for r in to["grid"]}
    m[f"HorizonActual{n}"] = f"{gg[0.0835]['horizon_days']:.0f}"; m[f"HorizonFive{n}"] = f"{gg[0.05]['horizon_days']:.0f}"
    m[f"HorizonSteep{n}"] = f"{gg[1.22]['horizon_days']:.0f}"; m[f"LiqSteep{n}"] = pct(gg[1.22]["liq_share_30d"], 0)
    m[f"HorizonFifty{n}"] = f"{gg[0.5]['horizon_days']:.0f}"; m[f"LiqFifty{n}"] = pct(gg[0.5]["liq_share_30d"], 0)
m["OracleWorstDisc"] = pct(oc["worst_discount"], 1); m["OracleWorstDate"] = pd.Timestamp(oc["worst_date"]).strftime("%B %Y")
m["OracleFwdMaxDisc"] = pct(oc["fwd30_max_discount"], 1); m["OracleAprDisc"] = pct(oc["apr2026_max_discount"], 1)
m["OracleFwdMaxLiq"] = k(oc["fwd30_max_wst_liq_all_venues"]); m["OracleJunLast"] = k(oc["jun2022_wst_liq_last"]); m["OracleJunMax"] = k(oc["jun2022_wst_liq_max"])
m["OracleJunMaxDate"] = pd.Timestamp(oc["jun2022_wst_liq_max_date"]).strftime("%B %Y")
for p, n in [("aave_core", "Core"), ("spark", "Spark"), ("aave_lido", "Lido")]:
    m[f"OracleJunLoop{n}"] = pct(oc["jun2022_loop_share_last"][p], 0); m[f"OracleJunLev{n}"] = pct(oc["jun2022_lev_share_last"][p], 0)
# custody universe, market resolution, sample funnel
hu = J("holder_universe.json"); sr = J("sample_robustness.json")
m["NHolders"] = str(hu["n_selected"]); m["NHolderContracts"] = str(hu["n_contracts"]); m["NHolderEOA"] = str(hu["n_eoa"])
m["HolderCovMin"] = pct(hu["coverage_min"], 0); m["HolderCovMed"] = pct(hu["coverage_median"], 0); m["HolderCovEnd"] = pct(hu["coverage_end"], 0)
m["NAddrEver"] = num(hu["n_addresses_ever_positive"]); m["HolderFirstMonth"] = pd.Timestamp(hu["rule"]["first_month"]).strftime("%B %Y")
m["OutsideEnd"] = pct(1 - hu["coverage_end"], 0); m["OtherLendEnd"] = pct(hu["by_category_end"].get("Lending/CDP (other)", 0), 1)
m["EOAEnd"] = pct(hu["by_category_end"].get("EOA (no public tag)", 0) + hu["by_category_end"].get("EOA (tagged)", 0), 1)
for p, n in [("aave_core", "Core"), ("spark", "Spark"), ("aave_lido", "Lido")]:
    fu = sr["funnel"][p]
    m[f"EverSup{n}"] = num(fu["ever_supplied"]); m[f"WithBal{n}"] = num(fu["with_balance_end"]); m[f"Levered{n}"] = num(fu["levered_end"])
    m[f"LoopN{n}"] = num(fu["loop_end"]); m[f"EverAcc{n}"] = num(sr["ever"][p]["accounts"]); m[f"EverLoop{n}"] = num(sr["ever"][p]["loopers"])
m["EverSupAll"] = num(sum(sr["funnel"][p]["ever_supplied"] for p in sr["funnel"]))
te, tp = sr["thresholds"]["end"], sr["thresholds"]["peak"]
m["ThLoopFive"] = pct(te["0.5"]["loop_share_of_collateral"]); m["ThLoopNine"] = pct(te["0.9"]["loop_share_of_collateral"])
m["ThLevFive"] = f"{te['0.5']['lev_w']:.1f}"; m["ThLevNine"] = f"{te['0.9']['lev_w']:.1f}"
m["ThLoopPeakFive"] = pct(tp["0.5"]["loop_share_of_collateral"]); m["ThLoopPeakNine"] = pct(tp["0.9"]["loop_share_of_collateral"])
m["BimodalWst"] = pct(sr["bimodality_end"]["wst_share_ge_0.9_or_le_0.1"], 0); m["BimodalWeth"] = pct(sr["bimodality_end"]["weth_debt_share_ge_0.9_or_le_0.1"], 0)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as f:
    f.write("% Auto-generated by analysis/50_make_numbers.py -- do not edit by hand.\n")
    for kk, v in m.items():
        f.write(f"\\newcommand{{\\n{kk}}}{{{v}\\xspace}}\n")
print(len(m), "macros"); print({kk: m[kk] for kk in list(m)[:200]})
