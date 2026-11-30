import os, sys, json
import pandas as pd, numpy as np, matplotlib.pyplot as plt, matplotlib.dates as mdates
sys.path.insert(0, os.path.dirname(__file__))
import style; style.apply()
D = os.path.join(os.path.dirname(__file__), "..", "data"); F = os.path.join(os.path.dirname(__file__), "..", "paper", "figures")
A = pd.read_parquet(f"{D}/processed/positions_agg.parquet"); A["date"] = pd.to_datetime(A.date)
cust = pd.read_parquet(f"{D}/processed/custody_daily.parquet"); cust["date"] = pd.to_datetime(cust.date); cust = cust.set_index("date")
NAMES = {"aave_core": "Aave V3 Core", "spark": "Spark", "aave_lido": "Aave V3 Lido"}
COL = {"aave_core": style.SERIES[0], "spark": style.SERIES[1], "aave_lido": style.SERIES[2]}
# monthly grid only (exclude event snapshots) for time series
M = A[(A.date.dt.day == 1) | (A.date == "2026-11-26")].copy()
tot = M.groupby("date")[["wst_loop", "wst_mixed", "wst_other", "wst_unlev", "wst_total"]].sum()
tot["supply"] = cust.supply.reindex(tot.index).values
fig, ax = plt.subplots(1, 2, figsize=(style.W2, 2.15))
lab = {"wst_loop": "ETH-carry loops", "wst_mixed": "minor collateral in other ETH loops", "wst_other": "non-ETH debt (mostly stablecoins)", "wst_unlev": "unlevered"}
cols = [style.SERIES[0], style.SERIES[4], style.SERIES[1], "#d9d9d9"]
ax[0].stackplot(tot.index, *(tot[k] / tot.supply * 100 for k in lab), labels=lab.values(), colors=cols, lw=0.4, edgecolor="white")
ax[0].set_ylabel("share of wstETH supply (%)"); ax[0].set_title("(a) wstETH collateral in Aave V3 Core, Lido and Spark")
ax[0].xaxis.set_major_locator(mdates.YearLocator()); ax[0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax[0].legend(loc="upper left", fontsize=6, frameon=False)
ax[0].set_ylim(0, 70)
# weighted leverage of ETH-carry loops vs. maximal leverage implied by e-mode LTV
em = pd.DataFrame(json.load(open(f"{D}/raw/emode_params.json"))); em["date"] = pd.to_datetime(em.date)
em["maxlev"] = [1 / (1 - c["ltv"]) if c else np.nan for c in em.cat1]
for p in ["aave_core", "spark", "aave_lido"]:
    a = M[M.pool == p]; e = em[em.pool == p].sort_values("date")
    ax[1].plot(a.date, a.lev_w, color=COL[p], label=f"{NAMES[p]} (observed)")
    ax[1].step(e.date, e.maxlev, where="post", color=COL[p], ls=":", lw=1.0)
ax[1].plot([], [], color=style.TEXT2, ls=":", lw=1.0, label="max. at e-mode LTV")
ax[1].set_ylabel("leverage (collateral / equity)"); ax[1].set_title("(b) Collateral-weighted leverage of ETH-carry loops")
ax[1].xaxis.set_major_locator(mdates.YearLocator()); ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax[1].legend(loc="upper left", fontsize=6, frameon=False); ax[1].set_ylim(0, 22)
fig.tight_layout(); fig.savefig(f"{F}/fig_composition_leverage.pdf"); fig.savefig(f"{F}/fig_composition_leverage.png", dpi=160)
tot.assign(loop_pct=tot.wst_loop / tot.supply, lev_pct=(tot.wst_loop + tot.wst_mixed + tot.wst_other) / tot.supply,
           coll_pct=tot.wst_total / tot.supply).to_csv(f"{D}/processed/collateral_composition_monthly.csv")
# ---- risk figure: shock curves + leverage CDF
R = json.load(open(f"{D}/processed/risk_summary.json"))
fig, ax = plt.subplots(1, 2, figsize=(style.W2, 2.1))
g = np.array(R["shock_grid"]) * 100
for p in ["aave_core", "spark", "aave_lido"]:
    c = R["curves"][p]; last = sorted(c)[-1]
    ax[0].plot(g, np.array(c[last]) * 100, color=COL[p], marker="o", ms=3, label=f"{NAMES[p]}")
    mid = "2025-06-01" if "2025-06-01" in c else None
    if mid:
        ax[0].plot(g, np.array(c[mid]) * 100, color=COL[p], ls="--", lw=0.9)
ax[0].plot([], [], color=style.TEXT2, ls="--", lw=0.9, label="same, 1 Jun 2025")
ax[0].set_xscale("log"); ax[0].set_xticks([0.25, 0.5, 1, 2, 5, 10, 20]); ax[0].set_xticklabels(["0.25", "0.5", "1", "2", "5", "10", "20"])
ax[0].set_xlabel("drop of wstETH oracle price vs. debt (%)"); ax[0].set_ylabel("looped wstETH liquidatable (%)")
ax[0].set_title("(a) Liquidation sensitivity, 26 Nov 2026"); ax[0].legend(fontsize=6, loc="upper left")
for p in ["aave_core", "spark", "aave_lido"]:
    d = R["lev_dist"][p]
    ax[1].step(d["lev_sorted"], np.array(d["cum_w"]) * 100, where="post", color=COL[p], label=NAMES[p])
ax[1].set_xlabel("position leverage (collateral / equity)"); ax[1].set_ylabel("cumulative share of looped wstETH (%)")
ax[1].set_title("(b) Leverage distribution, 26 Nov 2026"); ax[1].set_xlim(1, 30); ax[1].legend(fontsize=6, loc="upper left")
fig.tight_layout(); fig.savefig(f"{F}/fig_risk.pdf"); fig.savefig(f"{F}/fig_risk.png", dpi=160)
print(tot.assign(loop_pct=tot.wst_loop / tot.supply * 100, lev_pct=(tot.wst_loop + tot.wst_mixed + tot.wst_other) / tot.supply * 100, coll=tot.wst_total / tot.supply * 100)[["loop_pct", "lev_pct", "coll"]].round(1).iloc[::3].to_string())
