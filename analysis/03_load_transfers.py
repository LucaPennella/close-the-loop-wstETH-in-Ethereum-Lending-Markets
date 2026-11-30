"""Consolidate the AFT'25 wstETH Transfer dataset (Kraner et al., 2025) into one parquet."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, glob, os
# AFT'25 public repository: git clone https://github.com/LucaPennella/money-in-motion-lsts ext/money-in-motion-lsts
AFT_REPO = os.getenv("AFT_REPO", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ext", "money-in-motion-lsts"))
OUT0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "processed", "wsteth_transfers_aft.parquet")
if not os.path.isdir(AFT_REPO) and os.path.isdir(OUT0):
    print("AFT'25 repo not cloned: using the shipped data/processed/wsteth_transfers_aft.parquet"); sys.exit(0)
if not os.path.isdir(AFT_REPO):
    sys.exit(f"AFT'25 repo not found at {AFT_REPO}: git clone https://github.com/LucaPennella/money-in-motion-lsts ext/money-in-motion-lsts")
SRC = AFT_REPO + "/input/wstETH_event/*.parquet"
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "processed", "wsteth_transfers_aft.parquet")
dfs = []
for f in sorted(glob.glob(SRC)):
    d = pd.read_parquet(f)
    if len(d):
        dfs.append(d)
d = pd.concat(dfs, ignore_index=True)
d["tx"] = d["transactionHash"].map(lambda b: "0x" + b.hex() if isinstance(b, (bytes, bytearray)) else str(b))
d["from"] = d["from"].str.lower(); d["to"] = d["to"].str.lower()
d["amount"] = d["value"].astype(float) / 1e18
d = d[["blockNumber", "tx", "from", "to", "amount", "value"]].sort_values(["blockNumber", "tx"], kind="stable").reset_index(drop=True)
print("rows", len(d), "exact-dup rows", d.duplicated().sum(), "blocks", d.blockNumber.min(), d.blockNumber.max())
import io_utils; io_utils.write_parts(d, OUT)
