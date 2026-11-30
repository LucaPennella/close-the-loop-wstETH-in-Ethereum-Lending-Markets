"""(Re)collect the full wstETH Transfer history from an archive RPC, with logIndex.

Fills the shards missing from the public AFT'25 repository and extends the series
beyond 2024-11-08 up to END_BLOCK. Output: data/raw/wsteth_transfer/<from>_<to>.json
"""
import os, sys, json, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc
WST = "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ROOT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "wsteth_transfer")
START, END, CHUNK = 11_850_000, int(os.getenv("END_BLOCK", 26_500_000)), 50_000
GAPS = [12000000, 12150000, 12200000, 12250000, 12300000, 12350000, 12400000, 12450000, 12500000, 12550000,
        12600000, 12650000, 12700000, 12750000, 12800000, 12850000, 12900000, 12950000, 15900000, 15950000, 20000000]

def job(a):
    b = min(a + CHUNK - 1, END)
    f = os.path.join(ROOT, f"{a}_{b}.json")
    if os.path.exists(f):
        return 0
    logs = rpc.get_logs(WST, [[TRANSFER]], a, b, step=10_000)
    slim = [[int(l["blockNumber"], 16), l["transactionHash"], int(l["logIndex"], 16),
             "0x" + l["topics"][1][-40:], "0x" + l["topics"][2][-40:], str(int(l["data"], 16))] for l in logs]
    json.dump(slim, open(f + ".tmp", "w")); os.replace(f + ".tmp", f)
    return len(slim)

if __name__ == "__main__":
    os.makedirs(ROOT, exist_ok=True)
    allc = list(range(START, END + 1, CHUNK))
    ext = [a for a in allc if a >= 21_100_000]
    # The AFT'25 shards were verified to match the RPC exactly on overlapping ranges
    # (incl. legitimate repeated transfers within a tx), so only gaps + extension are fetched.
    order = GAPS + ext
    if os.getenv("FULL"):
        order += [a for a in allc if a not in GAPS and a not in ext]
    print(len(order), "chunks", flush=True)
    done = tot = 0
    with cf.ThreadPoolExecutor(int(os.getenv("WORKERS", 4))) as ex:
        futs = {ex.submit(job, a): a for a in order}
        for fu in cf.as_completed(futs):
            done += 1
            try: tot += fu.result()
            except Exception as e: print("FAIL", futs[fu], str(e)[:120], flush=True)
            if done % 20 == 0: print(f"{done}/{len(order)} logs={tot}", flush=True)
    print("done", tot)
