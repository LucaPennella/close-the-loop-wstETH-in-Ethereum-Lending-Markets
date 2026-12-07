"""Resolve and verify the market contracts of the three venues on-chain.

Starting point: the three Pool addresses published in each protocol's official address registry
(Aave address book: Core and Lido instances; Spark docs: SparkLend). From each Pool we read, at END_BLOCK,
getReserveData(wstETH) and getReserveData(WETH) -> aToken, variable-debt token; then we check the reverse
links (aToken.POOL() == Pool, aToken.UNDERLYING_ASSET_ADDRESS() == wstETH) and read the price oracle from the
PoolAddressesProvider. The aTokens are the custody contracts that appear among the top wstETH holders
(e.g. aEthwstETH, spwstETH); the Pools are the contracts that emit Supply/Borrow/Liquidation events and
answer getUserAccountData. Cached in data/raw/market_resolution.json.
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
CACHE = f"{D}/raw/market_resolution.json"
END_BLOCK = 26_499_998
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
POOLS = {"aave_core": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "spark": "0xC13e21B648A5Ee794902342038FF3aDAB66BE987",
         "aave_lido": "0x4e033931ad43597d96D6bcc25c280717730B58B1"}


def resolve():
    import rpc, multicall as mc
    word = lambda b, i: "0x" + b[32 * i + 12: 32 * (i + 1)].hex()
    call = lambda to, sig, arg=b"": rpc.eth_call(to, "0x" + (mc.sel(sig) + arg).hex(), END_BLOCK)
    out = {}
    for name, p in POOLS.items():
        rw = bytes.fromhex(call(p, "getReserveData(address)", mc.addr_arg(WST))[2:])
        re = bytes.fromhex(call(p, "getReserveData(address)", mc.addr_arg(WETH))[2:])
        atok, vdebt = word(rw, 8), word(re, 10)
        prov = "0x" + call(p, "ADDRESSES_PROVIDER()")[-40:]
        orc = "0x" + call(prov, "getPriceOracle()")[-40:]
        back_pool = "0x" + call(atok, "POOL()")[-40:]
        under = "0x" + call(atok, "UNDERLYING_ASSET_ADDRESS()")[-40:]
        prov_pool = "0x" + call(prov, "getPool()")[-40:]
        out[name] = {"pool": p.lower(), "addresses_provider": prov, "provider_getPool": prov_pool, "oracle": orc,
                     "wsteth_atoken": atok, "weth_variable_debt_token": vdebt, "atoken_POOL": back_pool, "atoken_underlying": under,
                     "checks": {"provider_points_to_pool": prov_pool == p.lower(), "atoken_points_to_pool": back_pool == p.lower(),
                                "atoken_underlying_is_wsteth": under == WST}}
    return out


if __name__ == "__main__":
    res = json.load(open(CACHE)) if os.path.exists(CACHE) else resolve()
    json.dump(res, open(CACHE, "w"), indent=1)
    # the addresses used by the collectors must equal the resolved ones
    import importlib.util
    spec = importlib.util.spec_from_file_location("snap", os.path.join(os.path.dirname(os.path.abspath(__file__)), "08_collect_position_snapshots.py"))
    snap = importlib.util.module_from_spec(spec); spec.loader.exec_module(snap)
    for k, (p, atok, dweth, orc) in snap.POOLS.items():
        r = res[k]
        assert p.lower() == r["pool"] and atok == r["wsteth_atoken"] and dweth == r["weth_variable_debt_token"] and orc == r["oracle"], k
        assert all(r["checks"].values()), (k, r["checks"])
    print(json.dumps({k: {"pool": v["pool"], "aToken": v["wsteth_atoken"], "checks": v["checks"]} for k, v in res.items()}, indent=1))
