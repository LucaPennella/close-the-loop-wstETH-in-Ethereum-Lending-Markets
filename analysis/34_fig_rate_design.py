import os, sys, json
import pandas as pd, numpy as np, matplotlib.pyplot as plt, matplotlib.dates as mdates
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import style; style.apply()
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"); F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "paper", "figures")
R = pd.DataFrame([r for r in json.load(open(f"{D}/raw/weth_rate_models.json")) if "error" not in r]); R["date"] = pd.to_datetime(R.date)
RD = json.load(open(f"{D}/processed/rate_design.json"))
NAMES = {"aave_core": "Aave V3 Core", "spark": "Spark", "aave_lido": "Aave V3 Lido"}
COL = {"aave_core": style.SERIES[0], "spark": style.SERIES[1], "aave_lido": style.SERIES[2]}
fig, ax = plt.subplots(1, 2, figsize=(style.W2, 2.25))
dm = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
for p in COL:
    g = R[R.pool == p].sort_values("date")
    ax[0].step(g.date, g.r_max * 100, where="post", color=COL[p], label=NAMES[p])
ax[0].plot(dm.loc["2023-02-01":].index, dm.loc["2023-02-01":, "apr_stake_30d"] * 100, color=style.TEXT, lw=1.2, label="staking yield")
ax[0].set_yscale("log"); ax[0].set_yticks([2, 5, 10, 20, 50, 100]); ax[0].set_yticklabels(["2", "5", "10", "20", "50", "100"])
ax[0].axvspan(pd.Timestamp("2026-04-19"), pd.Timestamp("2026-05-06"), color=style.GRAY, alpha=0.35, lw=0)
ax[0].text(pd.Timestamp("2026-03-20"), 32, "Apr-26\nfreeze", fontsize=6, ha="right", color=style.TEXT2)
ax[0].set_ylabel("rate at 100% utilisation (%)"); ax[0].set_title("(a) Rate cap $r_{\\max}$ of the WETH market")
ax[0].xaxis.set_major_locator(mdates.YearLocator()); ax[0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax[0].legend(fontsize=6, loc="center left", bbox_to_anchor=(0.0, 0.42))
for p in COL:
    g = pd.DataFrame(RD["tradeoff"][p]["grid"]); g = g[np.isfinite(g.horizon_days)]
    ax[1].plot(g.horizon_days, g.liq_share_30d * 100, color=COL[p], marker="o", ms=3, label=NAMES[p])
    for _, r in g.iterrows():
        if p == "aave_core" and r.r_max in (0.05, 0.0835, 0.2, 0.5, 1.22):
            ax[1].annotate(f"{r.r_max*100:.0f}%" if r.r_max >= 0.1 else f"{r.r_max*100:.1f}%", (r.horizon_days, r.liq_share_30d * 100),
                           textcoords="offset points", xytext=(3, 4), fontsize=5.5, color=style.TEXT2)
ax[1].set_xscale("log"); ax[1].set_xlabel("forced-repayment horizon $H$ (days, log)"); ax[1].set_ylabel("loops liquidated in 30 d (%)")
ax[1].set_title("(b) Freeze length vs. liquidations (18 Apr 2026)"); ax[1].legend(fontsize=6, loc="upper right")
fig.tight_layout(); fig.savefig(f"{F}/fig_rate_design.pdf"); fig.savefig(f"{F}/fig_rate_design.png", dpi=160)
