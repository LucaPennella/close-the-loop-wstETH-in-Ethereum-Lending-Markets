"""Debt composition (by asset class) of all leveraged wstETH-collateral positions at selected dates."""
import os, sys, json, datetime as dt
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import rpc, multicall as mc, blocks
from eth_abi import decode
D = os.path.join(os.path.dirname(__file__), "..", "data")
POOLS = {"aave_core": ("0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "0x54586be62e3c3580375ae3723c145253060ca0c2"),
         "spark": ("0xC13e21B648A5Ee794902342038FF3aDAB66BE987", "0x8105f69d9c41644c6a0803fda7d03aa70996cfd9"),
         "aave_lido": ("0x4e033931ad43597d96D6bcc25c280717730B58B1", "0xe3c061981870c0c7b1f3c4f4bb36b95f1f260be6")}
USD = {"USDC", "USDT", "DAI", "GHO", "USDS", "sDAI", "PYUSD", "USDe", "sUSDe", "FRAX", "LUSD", "crvUSD", "RLUSD", "USDtb", "eUSDe", "FDUSD", "USD0", "mUSD", "sUSDS", "USDG", "syrupUSDT", "syrupUSDC"}
ETH = {"WETH", "wstETH", "rETH", "cbETH", "weETH", "osETH", "ETHx", "rsETH", "ezETH", "tETH", "ETH"}
def sym(a, b):
    try:
        r = rpc.eth_call(a, "0x95d89b41", b); x = bytes.fromhex(r[2:])
        return decode(["string"], x)[0] if len(x) > 32 else x.rstrip(b"\0").decode(errors="ignore")
    except Exception:
        return a[:8]
CACHE = f"{D}/raw/debt_by_reserve.json"   # raw on-chain reads, so the analysis reruns offline
def fetch(pool, day, users):
    """Per-reserve variable debt of `users` at the first block of `day` (all reserves of the pool)."""
    p, orc = POOLS[pool]; b = blocks.block_of_date(day)
    reserves = decode(["address[]"], bytes.fromhex(rpc.eth_call(p, "0xd1946dbc", b)[2:]))[0]
    calls = [(p, mc.sel("getReserveData(address)") + mc.addr_arg(r)) for r in reserves] + [(orc, mc.sel("getAssetPrice(address)") + mc.addr_arg(r)) for r in reserves] + [(r, mc.sel("decimals()")) for r in reserves]
    res = mc.chunked(calls, b, size=200); n = len(reserves)
    vdebt = ["0x" + res[i][1][10*32+12:11*32].hex() for i in range(n)]
    px = [int.from_bytes(res[n+i][1], "big") / 1e8 for i in range(n)]
    dec = [int.from_bytes(res[2*n+i][1], "big") for i in range(n)]
    syms = [sym(r, b) for r in reserves]
    calls = [(vdebt[i], mc.sel("balanceOf(address)") + mc.addr_arg(u)) for u in users for i in range(n)]
    res = mc.chunked(calls, b, size=400)
    bal = [str(int.from_bytes(r[1], "big")) if r[0] and r[1] else "0" for r in res]
    return {"block": b, "reserves": list(reserves), "symbols": syms, "decimals": dec, "price_usd": px, "variable_debt_tokens": vdebt,
            "users": users, "balances_raw": [bal[k*n:(k+1)*n] for k in range(len(users))]}
def run(pool, day, cache):
    P = pd.read_parquet(f"{D}/processed/positions.parquet")
    g = P[(P.pool == pool) & (P.date == pd.Timestamp(day)) & (P.cls != "unlevered")]
    key = f"{pool}:{day}"
    if key not in cache or set(g.user) - set(cache[key]["users"]):
        cache[key] = fetch(pool, day, list(g.user))
    c = cache[key]; syms, dec, px = c["symbols"], c["decimals"], c["price_usd"]
    cls = ["USD" if s in USD or "USD" in s.upper() else ("ETH" if s in ETH or "ETH" in s.upper() else ("BTC" if "BTC" in s.upper() else "other")) for s in syms]
    M = np.array([[float(int(x)) for x in row] for row in c["balances_raw"]]).reshape(len(c["users"]), len(syms))
    usd = M / (10.0 ** np.array(dec)) * np.array(px)
    out = pd.DataFrame(usd, columns=syms, index=c["users"]).loc[list(g.user)]
    byc = pd.DataFrame({k: out.loc[:, [s for s, q in zip(syms, cls) if q == k]].sum(axis=1) for k in ["ETH", "USD", "BTC", "other"]})
    byc["wstETH_debt"] = out.get("wstETH", 0)
    byc = byc.join(g.set_index("user")[["wst", "cls", "debt_usd"]])
    return byc
if __name__ == "__main__":
    summ = {}
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    for pool in POOLS:
        for day in [dt.date(2025, 6, 1), dt.date(2026, 11, 26)]:
            try:
                byc = run(pool, day, cache)
            except Exception as e:
                print("FAIL", pool, day, e); continue
            tot = byc[["ETH", "USD", "BTC", "other"]].sum(axis=1)
            byc["dom"] = byc[["ETH", "USD", "BTC", "other"]].idxmax(axis=1)
            w = byc.wst
            summ[f"{pool}:{day}"] = {"wst_levered": float(w.sum()), "wst_by_dominant_debt": (byc.groupby("dom").wst.sum() / w.sum()).round(4).to_dict(),
                                     "debt_usd_by_class": (byc[["ETH", "USD", "BTC", "other", "wstETH_debt"]].sum() / tot.sum()).round(4).to_dict(),
                                     "check_debt_ratio": float(tot.sum() / byc.debt_usd.sum())}
            print(pool, day, json.dumps(summ[f"{pool}:{day}"]), flush=True)
    json.dump(cache, open(CACHE, "w"))
    json.dump(summ, open(f"{D}/processed/debt_composition.json", "w"), indent=1)
