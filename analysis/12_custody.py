"""Custody structure of the wstETH supply over time (daily, from the full transfer history).

The holders tracked are the rule-based custody universe of 14_holder_universe.py (every address with >= 1% of
circulating supply at any month end since Dec. 2021), not a hand-picked list. One column per address, one column
per category ("cat:<category>"), plus short names for the venues the paper refers to."""
import os, sys
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import blocks
from labels import LABELS, CATS
SHORT = {"0x0b925ed163218f6662a35e0f0371ac234f9e9371": "Aave V3 Core", "0x12b54025c112aa61face2cdb7118740875a566e9": "Spark",
         "0xc035a7cf15375ce2706766804551791ad035e0c2": "Aave V3 Lido", "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb": "Morpho Blue",
         "0x10cd5fbe1b404b7e19ef964b63939907bdaf42e2": "Sky WSTETH-A", "0x248ccbf4864221fc0e840f29bb042ad5bfc89b5c": "Sky WSTETH-B",
         "0xba12222222228d8ba445958a75a0704d566bf2c8": "Balancer V2 Vault", "0x52aa899454998be5b000ad077a46bbe360f4e497": "Fluid Liquidity"}
D = os.path.join(os.path.dirname(__file__), "..", "data")
Z = "0x0000000000000000000000000000000000000000"
t = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["block", "from", "to", "amount"])
bmin, bmax = t.block.min(), t.block.max()
# daily grid at 00:00 UTC
days = pd.date_range(pd.Timestamp(blocks.date_of(bmin).date()) + pd.Timedelta(days=1), pd.Timestamp(blocks.date_of(bmax).date()), freq="D", tz="UTC")
edges = np.array([blocks.block_of(d.timestamp()) for d in days])
t["day"] = np.searchsorted(edges, t.block.values, side="right")  # index of first day-edge strictly after block
def series(mask_in, mask_out):
    inflow = t[mask_in].groupby("day").amount.sum(); outflow = t[mask_out].groupby("day").amount.sum()
    s = inflow.sub(outflow, fill_value=0).reindex(range(len(days) + 1), fill_value=0).cumsum()
    return s.iloc[:len(days)].values  # balance at each day edge (transfers with day index <= i counted before edge i)
supply = series(t["from"] == Z, t["to"] == Z)
out = pd.DataFrame({"date": days.date, "supply": supply})
U = pd.read_csv(f"{D}/processed/holder_universe.csv")
cols = {a: series(t["to"] == a, t["from"] == a) for a in U.address}
out = pd.concat([out, pd.DataFrame(cols)], axis=1)
for cat in CATS:
    out[f"cat:{cat}"] = out[[a for a in U[U.category == cat].address]].sum(axis=1) if (U.category == cat).any() else 0.0
out["cat:Outside universe"] = out.supply - out[[f"cat:{c}" for c in CATS]].sum(axis=1)
for a, n in SHORT.items():
    out[n] = out[a]
out.to_parquet(f"{D}/processed/custody_daily.parquet")
last = out.iloc[-1]
print(out.date.iloc[0], out.date.iloc[-1], "supply", round(last.supply))
for c in [f"cat:{c}" for c in CATS] + ["cat:Outside universe"]: print(f"{c:36s} {100*last[c]/last.supply:6.2f}%")
