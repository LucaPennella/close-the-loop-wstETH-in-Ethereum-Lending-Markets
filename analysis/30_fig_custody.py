import os, sys
import pandas as pd, numpy as np, matplotlib.pyplot as plt, matplotlib.dates as mdates
sys.path.insert(0, os.path.dirname(__file__))
import style; style.apply()
from labels import LABELS, CATS
D = os.path.join(os.path.dirname(__file__), "..", "data"); F = style.FIG
c = pd.read_parquet(f"{D}/processed/custody_daily.parquet"); c["date"] = pd.to_datetime(c.date)
c = c[c.date >= "2021-06-01"]
# custody universe = rule-based set of 79 addresses (14_holder_universe.py); categories from labels.py
groups = {"Aave/Spark (studied)": ["Lending (Aave/Spark)"], "Other lending/CDP": ["Lending/CDP (other)"], "DEX liquidity": ["DEX liquidity"],
          "Bridges": ["Bridges"], "Restaking & vaults": ["Restaking & yield vaults"], "Multisigs & EOAs": ["Multisig & custody wallets", "EOA (tagged)", "EOA (no public tag)"]}
sh = pd.DataFrame({k: sum(c[f"cat:{x}"] for x in v) / c.supply for k, v in groups.items()}); sh["Outside universe"] = 1 - sh.sum(axis=1)
fig, ax = plt.subplots(1, 2, figsize=(style.W2, 2.1), gridspec_kw={"width_ratios": [1.5, 1]})
cols = style.SERIES[:6] + ["#e0e0e0"]
ax[0].stackplot(c.date, (sh.values * 100).T, colors=cols, labels=sh.columns, lw=0.4, edgecolor="white")
ax[0].set_ylim(0, 100); ax[0].set_ylabel("share of wstETH supply (%)"); ax[0].set_title("(a) Custody of wstETH by holder type")
ax[0].xaxis.set_major_locator(mdates.YearLocator()); ax[0].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax[0].legend(loc="upper left", fontsize=6, ncol=2, bbox_to_anchor=(0, -0.13))
for n, col in [("Aave V3 Core", style.SERIES[0]), ("Spark", style.SERIES[1]), ("Aave V3 Lido", style.SERIES[2])]:
    ax[1].plot(c.date, c[n] / 1e3, color=col, label=n)
ax[1].plot(c.date, c.supply / 1e3, color=style.TEXT2, lw=1.0, ls="--", label="total supply")
ax[1].set_ylabel("wstETH (thousands)"); ax[1].set_title("(b) wstETH held by Aave/Spark pools")
c2 = c[c.date >= "2023-01-01"]
ax[1].set_xlim(c2.date.min(), c2.date.max()); ax[1].xaxis.set_major_locator(mdates.YearLocator()); ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax[1].legend(loc="upper left", fontsize=6, bbox_to_anchor=(0, -0.13), ncol=2)
fig.tight_layout(); fig.savefig(f"{F}/fig_custody.pdf"); fig.savefig(f"{F}/fig_custody.png", dpi=160)
pd.DataFrame(sh.assign(date=c.date.values)).to_csv(f"{D}/processed/custody_shares.csv", index=False)
for d in ["2022-06-15", "2023-01-01", "2024-01-01", "2024-11-08", "2025-06-01", "2026-11-26"]:
    r = sh[c.date.dt.strftime("%Y-%m-%d") == d]
    if len(r): print(d, (r.iloc[0] * 100).round(1).to_dict())
