"""Build a block<->timestamp index (every 25k blocks) and helpers to map dates to blocks."""
import os, sys, json, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "processed", "block_index.json")
if __name__ == "__main__":
    blocks = list(range(11_000_000, 26_500_001, 25_000))
    with cf.ThreadPoolExecutor(4) as ex:
        ts = list(ex.map(rpc.block_ts, blocks))
    json.dump({"block": blocks, "ts": ts}, open(OUT, "w"))
    print(len(blocks), blocks[-1], ts[-1])
