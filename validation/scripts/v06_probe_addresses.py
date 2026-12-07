"""Type addresses with a few getters: bytecode size, name, symbol, token0/token1, coins(0), asset, owner.

Results are cached in validation/data/address_probe.json and only addresses missing from it are queried. As a script
it probes the largest wstETH origins found by v05; v09 and v12 import probe() for the WETH counterparties.
"""
import os, sys, json, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "analysis")); import rpc, multicall as mc
from eth_abi import decode
O = f"{ROOT}/validation/data"
def s(x):
    try:
        return decode(["string"], x)[0]
    except Exception:
        try:
            return x.rstrip(b"\0").decode()
        except Exception:
            return None
def probe(addrs, cache=f"{O}/address_probe.json"):
    have = json.load(open(cache)) if os.path.exists(cache) else {}
    todo = [a for a in addrs if a not in have]
    if not todo:
        return have
    B = int(rpc.call("eth_blockNumber", []), 16) - 5
    for i in range(0, len(todo), 20):
        chunk = todo[i:i + 20]
        calls = []
        for a in chunk:
            calls += [(a, mc.sel("name()")), (a, mc.sel("symbol()")), (a, mc.sel("token0()")), (a, mc.sel("token1()")),
                      (a, mc.sel("coins(uint256)") + (0).to_bytes(32, "big")), (a, mc.sel("asset()")), (a, mc.sel("owner()"))]
        try:
            res = mc.aggregate(calls, B, gas=300_000_000)
        except Exception:
            res = []
            for k in range(len(chunk)):
                try:
                    res += list(mc.aggregate(calls[7 * k: 7 * k + 7], B, gas=50_000_000))
                except Exception:
                    res += [(False, b"")] * 7
        codes = [rpc.call("eth_getCode", [a, hex(B)]) for a in chunk]
        for k, a in enumerate(chunk):
            r = res[7 * k: 7 * k + 7]
            ad = lambda x: ("0x" + x[1][-20:].hex()) if x[0] and len(x[1]) >= 32 else None
            have[a] = {"code_len": (len(codes[k]) - 2) // 2, "name": s(r[0][1]) if r[0][0] else None, "symbol": s(r[1][1]) if r[1][0] else None,
                       "token0": ad(r[2]), "token1": ad(r[3]), "coin0": ad(r[4]), "asset": ad(r[5]), "owner": ad(r[6])}
        json.dump(have, open(cache, "w"), indent=0)
    return have
if __name__ == "__main__":
    o = pd.read_parquet(f"{O}/wst_origins.parquet")
    top = o.groupby("origin").amount.sum().sort_values(ascending=False)
    addrs = list(top.index[:int(os.getenv("NTOP", 200))])
    h = probe(addrs)
    cov = top.iloc[:len(addrs)].sum() / top.sum()
    print(f"coverage of origin volume by the top {len(addrs)}:", round(cov, 4))
    for a in addrs[:60]:
        print(a, round(top[a]), h[a])
