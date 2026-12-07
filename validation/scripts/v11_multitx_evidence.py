"""Recursion spread over several transactions (no network; imported by v12).

A WETH borrow outside the net construction groups counts when, within W = 7,200 blocks (about one day), the same
account receives wstETH that was minted or came from an AMM, the Balancer Vault or Uniswap v4, and supplies wstETH to
the same venue, with min(acquired, supplied) worth at least half of the borrow.
"""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
ZERO = "0x" + "0" * 40
SWAPPY = {"0xba12222222228d8ba445958a75a0704d566bf2c8", "0x000000000004444c5dc75cb358380d2e3de08a90"}

def evidence(pairs, W=7200):
    probe = json.load(open(f"{O}/address_probe.json"))
    amm = {a for a, p in probe.items() if p.get("token0") or p.get("coin0")} | SWAPPY
    accts = {u for _, u in pairs}
    t = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["block", "tx", "from", "to", "amount"])
    t = t[t["to"].isin(accts) & (t["from"].isin(amm) | (t["from"] == ZERO))]
    spt = pd.read_parquet(f"{D}/processed/daily_metrics.parquet")[["block", "spt"]].dropna().sort_values("block")
    out = {}
    for pool in ["aave_core", "spark", "aave_lido"]:
        e = pd.read_parquet(f"{D}/processed/events_{pool}.parquet")
        ng = pd.read_parquet(f"{O}/net_groups_{pool}.parquet")
        cons_tx = set(zip(ng[(ng.dC > 0) & (ng.dD > 0)].tx, ng[(ng.dC > 0) & (ng.dD > 0)].onBehalfOf))
        for u in [u for p, u in pairs if p == pool]:
            b = e[(e.onBehalfOf == u) & (e.event == "Borrow") & (e.reserve == WETH)]
            b = b[[(tx, u) not in cons_tx for tx in b.tx]]
            s = e[(e.onBehalfOf == u) & (e.event == "Supply") & (e.reserve == WST)]
            a = t[t["to"] == u]
            cov, ex = 0.0, []
            for r in b.itertuples(index=False):
                sp = spt.spt[spt.block <= r.block].iloc[-1] if (spt.block <= r.block).any() else 1.0
                acq = a[(a.block >= r.block) & (a.block <= r.block + W)].amount.sum() * sp
                sup = s[(s.block >= r.block) & (s.block <= r.block + W)].amount.sum() * sp
                if min(acq, sup) >= 0.5 * r.amount:
                    cov += r.amount; ex.append(r.tx)
            out[(pool, u)] = {"multitx_borrow_covered": float(cov), "borrow_total_nonatomic": float(b.amount.sum()), "examples": ex[:2]}
    return out
