"""Position-level snapshots of every wstETH supplier on Aave V3 Core, Aave V3 Lido and Spark.

For each snapshot block and each candidate user (net wstETH supplied > 0 from events, or
aToken received by transfer): getUserAccountData, wstETH aToken balance, WETH variable debt,
user e-mode category; plus oracle prices of wstETH and WETH. Output: data/raw/snapshots/<pool>_<date>.json
"""
import os, sys, json, datetime as dt, concurrent.futures as cf
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import rpc, multicall as mc, blocks
from eth_abi import decode

D = os.path.join(os.path.dirname(__file__), "..", "data")
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
POOLS = {"aave_core": ("0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "0x0b925ed163218f6662a35e0f0371ac234f9e9371", "0xea51d7853eefb32b6ee06b1c12e6dcca88be0ffe", "0x54586be62e3c3580375ae3723c145253060ca0c2"),
         "spark":     ("0xC13e21B648A5Ee794902342038FF3aDAB66BE987", "0x12b54025c112aa61face2cdb7118740875a566e9", "0x2e7576042566f8d6990e07a1b61ad1efd86ae70d", "0x8105f69d9c41644c6a0803fda7d03aa70996cfd9"),
         "aave_lido": ("0x4e033931ad43597d96D6bcc25c280717730B58B1", "0xc035a7cf15375ce2706766804551791ad035e0c2", "0x91b7d78bf92db564221f6b5aee744d1727d1dd1e", "0xe3c061981870c0c7b1f3c4f4bb36b95f1f260be6")}
S_GUA, S_BAL, S_EM, S_PX = mc.sel("getUserAccountData(address)"), mc.sel("balanceOf(address)"), mc.sel("getUserEMode(address)"), mc.sel("getAssetPrice(address)")

def candidates(pool, ev, bt, block):
    e = ev[(ev.block <= block) & (ev.reserve == WST)]
    net = e[e.event == "Supply"].groupby("onBehalfOf").amount.sum().sub(
          e[e.event == "Withdraw"].groupby("onBehalfOf").amount.sum(), fill_value=0).sub(
          e[e.event == "LiquidationCall"].groupby("onBehalfOf").amount.sum(), fill_value=0)
    if bt is not None and len(bt):
        b = bt[bt.block <= block]
        b = b.assign(u=b.amount * b["index"])  # BalanceTransfer carries the scaled amount
        net = net.add(b.groupby("to").u.sum(), fill_value=0).sub(b.groupby("frm").u.sum(), fill_value=0)
    return sorted(net[net > 1e-4].index)

def snap(pool, day, ev, bt):
    f = f"{D}/raw/snapshots/{pool}_{day.isoformat()}.json"
    if os.path.exists(f):
        return 0
    p, atok, dweth, orc = POOLS[pool]
    b = blocks.block_of_date(day)
    users = candidates(pool, ev, bt, b)
    calls = [(orc, S_PX + mc.addr_arg(WST)), (orc, S_PX + mc.addr_arg(WETH))]
    for u in users:
        calls += [(p, S_GUA + mc.addr_arg(u)), (atok, S_BAL + mc.addr_arg(u)), (dweth, S_BAL + mc.addr_arg(u)), (p, S_EM + mc.addr_arg(u))]
    res = mc.chunked(calls, b, size=240)
    px = [int.from_bytes(res[i][1], "big") / 1e8 if res[i][0] else None for i in (0, 1)]
    rows = []
    for k, u in enumerate(users):
        r = res[2 + 4 * k: 6 + 4 * k]
        if not r[0][0]:
            continue
        g = decode(["uint256"] * 6, r[0][1])
        wst = int.from_bytes(r[1][1], "big") / 1e18 if r[1][0] else None
        if not wst:
            continue
        rows.append([u, g[0] / 1e8, g[1] / 1e8, g[3] / 1e4, g[4] / 1e4, min(g[5] / 1e18, 1e6), wst,
                     int.from_bytes(r[2][1], "big") / 1e18 if r[2][0] else None, int.from_bytes(r[3][1], "big") if r[3][0] else None])
    json.dump({"pool": pool, "date": day.isoformat(), "block": b, "px_wst": px[0], "px_weth": px[1],
               "cols": ["user", "coll_usd", "debt_usd", "lt", "ltv", "hf", "wst", "weth_debt", "emode"], "rows": rows}, open(f, "w"))
    return len(rows)

if __name__ == "__main__":
    os.makedirs(f"{D}/raw/snapshots", exist_ok=True)
    bt_all = json.load(open(f"{D}/raw/atoken_balance_transfers.json")) if os.path.exists(f"{D}/raw/atoken_balance_transfers.json") else {}
    start = {"aave_core": dt.date(2023, 2, 1), "spark": dt.date(2023, 6, 1), "aave_lido": dt.date(2024, 10, 1)}
    extra = [dt.date(2023, 4, 12), dt.date(2024, 8, 5), dt.date(2025, 4, 7),  # Shapella; Aug-2024 crash; Apr-2025 sell-off
             dt.date(2026, 4, 18), dt.date(2026, 4, 19), dt.date(2026, 4, 20), dt.date(2026, 4, 22), dt.date(2026, 4, 25), dt.date(2026, 5, 10), dt.date(2026, 5, 20)]  # rsETH shock
    jobs = []
    for pool in POOLS:
        ev = pd.read_parquet(f"{D}/processed/events_{pool}.parquet")
        bt = pd.DataFrame(bt_all.get(pool, []), columns=["block", "tx", "frm", "to", "amount", "index"]) if bt_all else None
        months = sorted({dt.date(y, m, 1) for y in range(2023, 2027) for m in range(1, 13)} | set(extra))
        days = [d for d in months if start[pool] <= d <= dt.date(2026, 11, 26)] + [dt.date(2026, 11, 26)]
        jobs += [(pool, d, ev, bt) for d in days]
    print(len(jobs), "snapshots", flush=True)
    with cf.ThreadPoolExecutor(int(os.getenv("WORKERS", 4))) as ex:
        futs = {ex.submit(snap, *j): j[:2] for j in jobs}
        for fu in cf.as_completed(futs):
            try:
                print(futs[fu][0], futs[fu][1], fu.result(), flush=True)
            except Exception as e:
                print("FAIL", futs[fu], str(e)[:150], flush=True)
