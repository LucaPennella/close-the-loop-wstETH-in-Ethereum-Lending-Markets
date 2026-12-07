"""Sample funnel (from all wstETH suppliers to loops) and sensitivity of the loop classification.

Funnel per venue: accounts that ever supplied wstETH (event logs) -> accounts with positive net supply at the
final snapshot (candidates) -> accounts with a non-zero aToken balance -> levered accounts -> ETH-carry loops.
Sensitivity: share of collateralised wstETH classified as a loop, and its leverage, when the two majority
thresholds (wstETH share of collateral, WETH share of debt) move from 0.5 to 0.67, 0.8 and 0.9.
"""
import os, json
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
WST = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
END = pd.Timestamp("2026-11-26")
P = pd.read_parquet(f"{D}/processed/positions.parquet")
out = {"funnel": {}, "thresholds": {}, "ever": {}}
for pool in ["aave_core", "spark", "aave_lido"]:
    ev = pd.read_parquet(f"{D}/processed/events_{pool}.parquet", columns=["event", "reserve", "onBehalfOf"])
    ever = ev[(ev.event == "Supply") & (ev.reserve == WST)].onBehalfOf.nunique()
    g = P[(P.pool == pool) & (P.date == END)]
    lev = g[g.has_debt]
    out["funnel"][pool] = {"ever_supplied": int(ever), "with_balance_end": int(len(g)), "levered_end": int(len(lev)),
                           "loop_end": int((g.cls == "eth_loop").sum()), "mixed_end": int((g.cls == "mixed_eth").sum()),
                           "other_debt_end": int((g.cls == "other_debt").sum()),
                           "wst_end": float(g.wst.sum()), "wst_loop_end": float(g.loc[g.cls == "eth_loop", "wst"].sum())}
    pp = P[P.pool == pool]
    out["ever"][pool] = {"accounts": int(pp.user.nunique()), "loopers": int(pp[pp.cls == "eth_loop"].user.nunique())}
# threshold sensitivity on all three venues pooled, at the final date and at the peak loop month
for label, day in [("end", END), ("peak", pd.Timestamp("2025-05-01"))]:
    g = P[(P.date == day) & P.has_debt]
    tot = P[P.date == day].wst.sum()
    res = {}
    for th in [0.5, 0.67, 0.8, 0.9]:
        m = (g.s_wst >= th) & (g.s_weth_debt >= th)
        w = g.loc[m, "wst"]
        lev = g.loc[m, "lev"].clip(upper=50)
        res[str(th)] = {"loop_share_of_collateral": float(w.sum() / tot), "loop_wst": float(w.sum()),
                        "lev_w": float(np.average(lev[np.isfinite(lev)], weights=w[np.isfinite(lev)])) if m.any() else None,
                        "n": int(m.sum())}
    out["thresholds"][label] = {"date": str(day.date()), **res}
# how bimodal are the two shares among levered positions (why the threshold matters little)
g = P[(P.date == END) & P.has_debt]
w = g.wst
out["bimodality_end"] = {"wst_share_ge_0.9_or_le_0.1": float(w[(g.s_wst >= 0.9) | (g.s_wst <= 0.1)].sum() / w.sum()),
                         "weth_debt_share_ge_0.9_or_le_0.1": float(w[(g.s_weth_debt >= 0.9) | (g.s_weth_debt <= 0.1)].sum() / w.sum())}
json.dump(out, open(f"{D}/processed/sample_robustness.json", "w"), indent=1)
print(json.dumps(out, indent=1))
