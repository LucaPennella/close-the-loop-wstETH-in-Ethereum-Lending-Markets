"""WETH interest-rate model parameters (optimal U, base, slope1, slope2) per venue, daily around the
April-2026 shock and monthly otherwise; plus daily WETH supply/debt (utilisation) from daily_state."""
import os, sys, json, datetime as dt, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc, multicall as mc, blocks
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
POOLS = {"aave_core": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "spark": "0xC13e21B648A5Ee794902342038FF3aDAB66BE987",
         "aave_lido": "0x4e033931ad43597d96D6bcc25c280717730B58B1"}
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "weth_rate_models.json")
def params(pool, b):
    r = rpc.eth_call(POOLS[pool], "0x" + (mc.sel("getReserveData(address)") + mc.addr_arg(WETH)).hex(), b)
    strat = "0x" + r[2 + 64 * 11 + 24: 2 + 64 * 12]
    try:
        x = rpc.call("eth_call", [{"to": strat, "data": "0x" + (mc.sel("getInterestRateData(address)") + mc.addr_arg(WETH)).hex()}, hex(b)], tries=2)
        w = [int(x[2 + 64 * i: 66 + 64 * i], 16) / 1e27 for i in range(4)]
    except Exception:
        w = [int(rpc.call("eth_call", [{"to": strat, "data": "0x" + mc.sel(s).hex()}, hex(b)], tries=2), 16) / 1e27
             for s in ["OPTIMAL_USAGE_RATIO()", "getBaseVariableBorrowRate()", "getVariableRateSlope1()", "getVariableRateSlope2()"]]
    return {"strategy": strat, "u_opt": w[0], "base": w[1], "slope1": w[2], "slope2": w[3], "r_max": w[1] + w[2] + w[3]}
def job(a):
    pool, d = a
    try:
        return {"pool": pool, "date": d.isoformat(), **params(pool, blocks.block_of_date(d))}
    except Exception as e:
        return {"pool": pool, "date": d.isoformat(), "error": str(e)[:80]}
if __name__ == "__main__":
    days = sorted({dt.date(y, m, 1) for y in range(2023, 2027) for m in range(1, 13)} |
                  {dt.date(2026, 4, 10) + dt.timedelta(i) for i in range(45)} | {dt.date(2026, 11, 26)})
    start = {"aave_core": dt.date(2023, 2, 1), "spark": dt.date(2023, 6, 1), "aave_lido": dt.date(2024, 10, 1)}
    jobs = [(p, d) for p in POOLS for d in days if start[p] <= d <= dt.date(2026, 11, 26)]
    with cf.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(job, jobs))
    json.dump(res, open(OUT, "w"), indent=0); print(len(res), sum("error" in r for r in res))
