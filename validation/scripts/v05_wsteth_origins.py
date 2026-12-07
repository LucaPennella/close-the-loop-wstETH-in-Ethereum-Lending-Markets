"""wstETH transfers inside supply transactions, and the point where the supplied wstETH enters each one.

An origin is a transfer whose sender had not received wstETH earlier in the same transaction (the venues' aTokens
are skipped). Outputs: wst_transfers_in_supply_txs.parquet and wst_origins.parquet, read by v06 and v07.
"""
import os, json, numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D, O = f"{ROOT}/data", f"{ROOT}/validation/data"
WST = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"; ZERO = "0x" + "0" * 40
ATOK = {"aave_core": "0x0b925ed163218f6662a35e0f0371ac234f9e9371", "spark": "0x12b54025c112aa61face2cdb7118740875a566e9", "aave_lido": "0xc035a7cf15375ce2706766804551791ad035e0c2"}
txs = set()
G = {p: pd.read_parquet(f"{O}/supply_groups_{p}.parquet") for p in ATOK}
for p, g in G.items(): txs |= set(g.tx)
t = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["block", "tx", "li", "from", "to", "amount"])
t = t[t.tx.isin(txs)]
t.to_parquet(f"{O}/wst_transfers_in_supply_txs.parquet")
print(len(t), t.tx.nunique())
# origins: transfers whose sender did not receive wstETH earlier in the same tx
t = t.sort_values(["tx", "li"])
rows = []
for tx, g in t.groupby("tx", sort=False):
    seen = set()
    for r in g.itertuples(index=False):
        if r[3] not in seen and r[3] not in ATOK.values():
            rows.append((tx, r[2], r[3], r[4], r[5]))
        seen.add(r[4])
o = pd.DataFrame(rows, columns=["tx", "li", "origin", "to", "amount"])
o.to_parquet(f"{O}/wst_origins.parquet")
top = o.groupby("origin").amount.agg(["sum", "count"]).sort_values("sum", ascending=False)
print(top.head(40))
