"""Figures fig_icbc_final_risk and fig_icbc_april, drawn from the enabled-collateral panel of v03.

fig_icbc_final_risk, 26 November 2026: (a) share of classified wstETH in accounts at or below HF = 1 after a relative
oracle-price drop, with the threshold-weighted share omega of v04 (dashed: Core without its largest account);
(b) cumulative wstETH by position leverage.
fig_icbc_april, 18 April to 20 May 2026: (a) WETH variable borrow rate and (b) variable WETH debt over aWETH supply,
both daily at 00:00 UTC from data/raw/daily_state.jsonl; (c) classified wstETH at the position snapshots.
"""
import os, sys, json, glob
import numpy as np, pandas as pd, matplotlib.pyplot as plt, matplotlib.dates as mdates
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, f"{ROOT}/analysis"); import style; style.apply()
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
POOLS = ["aave_core", "spark", "aave_lido"]
NAMES = {"aave_core": "Aave V3 Core", "spark": "Spark", "aave_lido": "Aave V3 Lido"}
COL = {p: style.SERIES[i] for i, p in enumerate(POOLS)}
MARK = {"aave_core": "o", "spark": "s", "aave_lido": "^"}
X = pd.read_parquet(f"{O}/positions_enabled.parquet")
C = X[X.cls_enabled & (X.wst_enabled > 0)].copy()

# omega as in v04: share of the weighted collateral that is wstETH, at the wstETH threshold
reads = {(r["pool"], r["date"]): r for r in (json.load(open(f)) for f in glob.glob(f"{O}/reads/*.json"))}
def lt_w(pool, date, emode):
    r = reads[(pool, str(date.date()))]
    e = r["emode"].get(str(int(emode))) if emode else None
    if not e:
        return r["wst_reserve_lt"]
    if e["v"] == "3.2":
        return e["lt"] if (e.get("collateral_bitmap") or 0) >> r["id_wst"] & 1 else r["wst_reserve_lt"]
    return e["lt"] if r["wst_reserve_emode_v30"] == int(emode) else r["wst_reserve_lt"]

fin = pd.Timestamp("2026-11-26")
F = C[C.date == fin].copy()
F["lt_w"] = [lt_w(p, d, e) for p, d, e in zip(F.pool, F.date, F.emode)]
F["omega"] = F.wst_enabled * F.px_wst * F.lt_w / (F.coll_usd * F["lt"])
grid = np.array([0, 0.0025, 0.005, 0.01, 0.02, 0.03, 0.05, 0.065, 0.10, 0.15, 0.20])

def boundary_share(g):
    return [100 * g.wst_enabled[g.hf * (1 - g.omega * s) <= 1].sum() / g.wst_enabled.sum() for s in grid]

fig, ax = plt.subplots(1, 2, figsize=(7.1, 2.07))
for p in POOLS:
    ax[0].plot(grid * 100, boundary_share(F[F.pool == p]), color=COL[p], label=NAMES[p])
core = F[F.pool == "aave_core"].sort_values("wst_enabled", ascending=False)
ax[0].plot(grid * 100, boundary_share(core.iloc[1:]), color=COL["aave_core"], ls="--", label="Core excluding largest")
ax[0].set_xlim(0, 20); ax[0].set_ylim(0, 103)
ax[0].set_xlabel("Relative oracle-price decline (%)"); ax[0].set_ylabel(r"wstETH with HF $\leq 1$ (%)")
ax[0].set_title("(a) Oracle-price shocks"); ax[0].legend(loc="lower right", fontsize=6.5)
for p in POOLS:
    g = F[(F.pool == p) & np.isfinite(F.lev)].sort_values("lev")
    ax[1].step(g.lev, 100 * g.wst_enabled.cumsum() / g.wst_enabled.sum(), where="post", color=COL[p], label=NAMES[p])
ax[1].set_xlim(1, 30); ax[1].set_ylim(0, 103)
ax[1].set_xlabel("Position leverage (collateral / equity)"); ax[1].set_ylabel("Cumulative wstETH (%)")
ax[1].set_title("(b) Leverage by venue")
fig.tight_layout(); fig.savefig(f"{style.FIG}/fig_icbc_final_risk.pdf"); fig.savefig(f"{style.FIG}/fig_icbc_final_risk.png", dpi=160)

# April 2026
t0, t1 = pd.Timestamp("2026-04-18"), pd.Timestamp("2026-05-20")
ds = pd.DataFrame([json.loads(l) for l in open(f"{D}/raw/daily_state.jsonl")])
ds["date"] = pd.to_datetime(ds.date); ds = ds.set_index("date").sort_index().loc[t0:t1]
snap = C[(C.date >= t0) & (C.date <= t1)].groupby(["date", "pool"]).wst_enabled.sum().unstack()
fig, ax = plt.subplots(1, 3, figsize=(7.1, 2.02))
for p in POOLS:
    ax[0].plot(ds.index, 100 * ds[f"{p}:rd_weth"].map(lambda r: r["varRate"]), color=COL[p])
    ax[1].plot(ds.index, 100 * ds[f"{p}:weth_debt"] / ds[f"{p}:a_weth_supply"], color=COL[p])
    ax[2].plot(snap.index, snap[p] / 1e3, color=COL[p], marker=MARK[p], ms=3.5, label=NAMES[p])
ax[1].axhline(99, color=style.TEXT, ls=":", lw=0.8)
ax[0].set_ylabel("WETH borrow APR (%)"); ax[0].set_title("(a) Borrowing cost")
ax[1].set_ylabel("Variable debt / aWETH (%)"); ax[1].set_title("(b) Utilisation proxy")
ax[2].set_ylabel(r"Classified wstETH ($\times10^3$)"); ax[2].set_title("(c) Position snapshots"); ax[2].set_ylim(bottom=0)
for a in ax:
    a.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[2, 16, 18])); a.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    a.set_xticks([pd.Timestamp("2026-04-18"), pd.Timestamp("2026-05-02"), pd.Timestamp("2026-05-16")])
h, l = ax[2].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, fontsize=7, bbox_to_anchor=(0.5, -0.02))
fig.tight_layout(rect=(0, 0.1, 1, 1)); fig.savefig(f"{style.FIG}/fig_icbc_april.pdf"); fig.savefig(f"{style.FIG}/fig_icbc_april.png", dpi=160)
print({p: [round(v, 1) for v in boundary_share(F[F.pool == p])] for p in POOLS})
print((snap.round(0)).to_string())
