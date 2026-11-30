import os, sys, json
import pandas as pd, numpy as np, matplotlib.pyplot as plt, matplotlib.dates as mdates
sys.path.insert(0, os.path.dirname(__file__))
import style; style.apply()
D = os.path.join(os.path.dirname(__file__), "..", "data"); F = os.path.join(os.path.dirname(__file__), "..", "paper", "figures")
d = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")
A = pd.read_parquet(f"{D}/processed/positions_agg.parquet"); A["date"] = pd.to_datetime(A.date)
NAMES = {"aave_core": "Aave V3 Core", "spark": "Spark", "aave_lido": "Aave V3 Lido"}
COL = {"aave_core": style.SERIES[0], "spark": style.SERIES[1], "aave_lido": style.SERIES[2]}
fig, ax = plt.subplots(1, 2, figsize=(style.W2, 2.2), gridspec_kw={"width_ratios": [1.45, 1]})
x = d.loc["2023-02-01":]
ax[0].plot(x.index, x.apr_stake_30d * 100, color=style.TEXT, lw=1.6, label="staking yield (wstETH, 30d)")
for p in ["aave_core", "spark", "aave_lido"]:
    rb = x[f"{p}_rb"].where(x[f"{p}_rb"] > 0)
    ax[0].plot(x.index, rb.rolling(7, min_periods=3).median() * 100, color=COL[p], lw=0.9, label=f"WETH borrow, {NAMES[p]} (7d median)")
    neg = rb[rb > x.apr_stake_30d + x[f"{p}_rs_wst"].fillna(0)]
    ax[0].plot(neg.index, np.full(len(neg), 0.35 + 0.3 * ["aave_core", "spark", "aave_lido"].index(p)), "|", color=COL[p], ms=3, mew=0.6)
ax[0].set_ylim(0, 7); ax[0].set_ylabel("annualised rate (%)"); ax[0].set_title("(a) Staking yield vs. WETH borrow rate (7d median)")
for p, dt in [("aave_core", "2024-07-05"), ("aave_lido", "2025-06-23"), ("spark", "2026-04-19")]:
    v = d.loc[dt, f"{p}_rb"] * 100
    ax[0].annotate(f"{v:.0f}%", xy=(pd.Timestamp(dt), 7), xytext=(pd.Timestamp(dt), 6.2), ha="center", fontsize=6, color=style.TEXT2,
                   arrowprops=dict(arrowstyle="-|>", color=COL[p], lw=0.7, mutation_scale=6))
ax[0].axvline(pd.Timestamp("2026-04-18"), color=style.GRAY, lw=0.8, ls="--")
ax[0].text(pd.Timestamp("2026-04-01"), 4.6, "rsETH\nexploit", fontsize=6, ha="right", color=style.TEXT2)
ax[0].xaxis.set_major_locator(mdates.YearLocator()); ax[0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

w = d.loc["2026-04-05":"2026-06-05"]
for p in ["aave_core", "spark", "aave_lido"]:
    base = d.loc["2026-04-18", f"{p}_wst"]
    ax[1].plot(w.index, w[f"{p}_wst"] / base * 100, color=COL[p], lw=1.2, label=f"{NAMES[p]}: all wstETH")
    a = A[(A.pool == p) & (A.date >= "2026-04-05") & (A.date <= "2026-06-05")].sort_values("date")
    b0 = A[(A.pool == p) & (A.date == "2026-04-18")].wst_loop.iloc[0]
    ax[1].plot(a.date, a.wst_loop / b0 * 100, color=COL[p], lw=0, marker="o", ms=3, mfc="white", mew=1.0)
ax[1].plot([], [], lw=0, marker="o", ms=3, mfc="white", mec=style.TEXT2, label="ETH-carry loops only")
ax[1].axvline(pd.Timestamp("2026-04-18"), color=style.GRAY, lw=0.8, ls="--")
ax[1].set_ylabel("index (18 Apr 2026 = 100)"); ax[1].set_title("(b) Collateral around the April 2026 shock")
ax[1].xaxis.set_major_locator(mdates.MonthLocator()); ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%b"))
from matplotlib.lines import Line2D
H = [Line2D([], [], color=style.TEXT, lw=1.6, label="staking yield (30d)")] + [Line2D([], [], color=COL[p], lw=1.2, label=NAMES[p]) for p in COL] + \
    [Line2D([], [], lw=0, marker="o", ms=3, mfc="white", mec=style.TEXT2, label="(b) ETH-carry loops only")]
fig.legend(handles=H, loc="lower center", ncol=5, fontsize=6.5, bbox_to_anchor=(0.5, -0.02))
fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(f"{F}/fig_carry_event.pdf"); fig.savefig(f"{F}/fig_carry_event.png", dpi=160)
