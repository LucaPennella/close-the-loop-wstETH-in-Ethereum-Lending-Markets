"""Archive the raw RPC responses (lending-pool logs and wstETH Transfer shards) as partitioned
zstd parquet, losslessly (topics/data hex strings, uint256 values as decimal strings)."""
import os, sys, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, io_utils
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "raw")
rows = []
for d in sorted(glob.glob(f"{R}/events/*")):
    pool, q = os.path.basename(d).rsplit("_", 1)
    for f in glob.glob(f"{d}/*.json"):
        for l in json.load(open(f)):
            t = l["topics"] + [None] * (4 - len(l["topics"]))
            rows.append((pool, q, int(l["blockNumber"], 16), l["transactionHash"], int(l["logIndex"], 16), t[0], t[1], t[2], t[3], l["data"]))
if not rows:
    print("no raw lending chunks found: keeping the archived lending_logs_raw.parquet")
ev = pd.DataFrame(rows, columns=["pool", "query", "block", "tx", "log_index", "topic0", "topic1", "topic2", "topic3", "data"]).sort_values(["pool", "block", "log_index"])
if len(ev):
    print("lending logs", len(ev), io_utils.write_parts(ev, f"{R}/lending_logs_raw.parquet"))
rows = []
for f in sorted(glob.glob(f"{R}/wsteth_transfer/*.json")):
    rows.extend(json.load(open(f)))
tr = pd.DataFrame(rows, columns=["block", "tx", "log_index", "from", "to", "value_wei"]).sort_values(["block", "log_index"])
if len(tr):
    print("rpc transfers", len(tr), io_utils.write_parts(tr, f"{R}/wsteth_transfer_rpc_raw.parquet"))
else:
    print("no raw transfer shards found: keeping the archived wsteth_transfer_rpc_raw.parquet")
