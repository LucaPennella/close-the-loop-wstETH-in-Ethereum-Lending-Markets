import os, sys, json
import pandas as pd, numpy as np, matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(__file__))
import style; style.apply()
D = os.path.join(os.path.dirname(__file__), "..", "data"); F = os.path.join(os.path.dirname(__file__), "..", "paper", "figures")
q = pd.read_csv(f"{D}/processed/loop_construction_quarterly.csv")
M = json.load(open(f"{D}/processed/mechanics_summary.json"))
NAMES = {"aave_core": "Aave V3 Core", "spark": "Spark", "aave_lido": "Aave V3 Lido"}
COL = {"aave_core": style.SERIES[0], "spark": style.SERIES[1], "aave_lido": style.SERIES[2]}
fig, ax = plt.subplots(1, 2, figsize=(style.W2, 2.0), gridspec_kw={"width_ratios": [1.6, 1]})
qs = sorted(q.q.unique()); xi = {k: i for i, k in enumerate(qs)}
for p in COL:
    a = q[(q.pool == p) & (q.vol > 1000)]
    ax[0].plot([xi[k] for k in a.q], a.atomic / a.vol * 100, color=COL[p], marker="o", ms=2.5, label=NAMES[p])
ax[0].set_xticks(range(0, len(qs), 2)); ax[0].set_xticklabels([qs[i] for i in range(0, len(qs), 2)], rotation=45, ha="right", fontsize=6)
ax[0].set_ylabel("share of supplied wstETH (%)"); ax[0].set_ylim(0, 100)
ax[0].set_title("(a) wstETH supplied in atomic supply+borrow txs"); ax[0].legend(fontsize=6, loc="lower left")
y = M["transfer_volume_in_pool_txs"]; yrs = sorted(y)
ax[1].set_axisbelow(True); ax[1].bar(range(len(yrs)), [y[k]["share_vol"] * 100 for k in yrs], color=style.SERIES[0], width=0.6)
for i, k in enumerate(yrs):
    ax[1].text(i, y[k]["share_vol"] * 100 + 2, f"{y[k]['share_vol']*100:.0f}%", ha="center", fontsize=6.5, color=style.TEXT)
ax[1].set_xticks(range(len(yrs))); ax[1].set_xticklabels(yrs); ax[1].set_ylim(0, 100)
ax[1].set_ylabel("share of wstETH transfer volume (%)"); ax[1].set_title("(b) Transfer volume in lending-pool txs")
fig.tight_layout(); fig.savefig(f"{F}/fig_mechanics.pdf"); fig.savefig(f"{F}/fig_mechanics.png", dpi=160)
