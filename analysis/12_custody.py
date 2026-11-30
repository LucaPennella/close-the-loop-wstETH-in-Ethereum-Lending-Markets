"""Custody structure of the wstETH supply over time (daily, from the full transfer history)."""
import os, sys
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import blocks
from labels import LABELS, CATS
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
for a, (name, cat) in LABELS.items():
    out[name] = series(t["to"] == a, t["from"] == a)
out.to_parquet(f"{D}/processed/custody_daily.parquet")
last = out.iloc[-1]
print(out.date.iloc[0], out.date.iloc[-1], "supply", round(last.supply))
shares = {n: last[n] / last.supply for n, _ in LABELS.values()}
for k, v in sorted(shares.items(), key=lambda x: -x[1]): print(f"{k:28s} {100*v:6.2f}%")
