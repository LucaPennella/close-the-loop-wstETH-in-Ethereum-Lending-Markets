"""Merge AFT'25 wstETH transfers (blocks < 21.1M, verified identical to RPC) with our
recollected shards (repository gaps + extension to END_BLOCK)."""
import os, glob, json
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, numpy as np
D = os.path.join(os.path.dirname(__file__), "..", "data")
a = pd.read_parquet(f"{D}/processed/wsteth_transfers_aft.parquet")
a = a[a.blockNumber < 21_100_000].rename(columns={"blockNumber": "block"})
a["li"] = -1
a = a[["block", "tx", "li", "from", "to", "amount"]]
rows = []
for f in sorted(glob.glob(f"{D}/raw/wsteth_transfer/*.json")):
    rows.extend(json.load(open(f)))
n = pd.DataFrame(rows, columns=["block", "tx", "li", "from", "to", "value"])
if n.empty and os.path.exists(f"{D}/raw/wsteth_transfer_rpc_raw.parquet"):  # archived raw trail
    n = pd.read_parquet(f"{D}/raw/wsteth_transfer_rpc_raw.parquet").rename(columns={"log_index": "li", "value_wei": "value"})
n["amount"] = n["value"].astype(float) / 1e18
n = n.drop(columns="value")
# avoid double counting: the recollected gap shards replace nothing in AFT (AFT has no rows there)
gap_ranges = n[n.block < 21_100_000].block
assert not a.block.isin(gap_ranges).any()
t = pd.concat([a, n], ignore_index=True).sort_values(["block", "li"], kind="stable").reset_index(drop=True)
t["source"] = np.where(t.li >= 0, "rpc", "aft")
import io_utils; io_utils.write_parts(t, f"{D}/processed/wsteth_transfers.parquet")
Z = "0x0000000000000000000000000000000000000000"
sup = t.loc[t["from"] == Z, "amount"].sum() - t.loc[t["to"] == Z, "amount"].sum()
print(len(t), "rows;", (t.source == "rpc").sum(), "from RPC; blocks", t.block.min(), t.block.max(), "; implied supply", round(sup, 2))
