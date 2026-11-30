"""Daily stETH/ETH market price from the Chainlink feed (00:00 UTC), 2021-01-01 .. 2026-11-26."""
import os, sys, json, datetime as dt, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc, blocks
FEED = "0x86392dC19c0b719886221c78AB11eb8Cf5c52812"   # Chainlink STETH / ETH (18 decimals)
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "steth_eth_feed_daily.json")
def get(d):
    b = blocks.block_of_date(d)
    try:
        return d.isoformat(), b, int(rpc.eth_call(FEED, "0x50d25bcd", b), 16) / 1e18
    except Exception:
        return d.isoformat(), b, None
if __name__ == "__main__":
    days = [dt.date(2021, 3, 1) + dt.timedelta(i) for i in range((dt.date(2026, 11, 26) - dt.date(2021, 3, 1)).days + 1)]
    with cf.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(get, days))
    json.dump(res, open(OUT, "w")); print(len(res), sum(r[2] is None for r in res), min(r[2] for r in res if r[2]))
