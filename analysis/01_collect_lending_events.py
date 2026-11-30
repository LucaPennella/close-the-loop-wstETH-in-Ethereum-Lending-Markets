"""Collect Aave V3 (Core, Lido/Prime) and Spark events relevant to wstETH looping.

Queries (per pool):
  SW   : Supply, Withdraw            with reserve = wstETH
  BR   : Borrow, Repay               with reserve = WETH   (debt side of ETH loops)
  LIQ  : LiquidationCall             with collateralAsset = wstETH
  EMODE: UserEModeSet                (all users)
  FL   : FlashLoan                   with asset in {wstETH, WETH}
Output: data/raw/events/<pool>_<query>/<from>_<to>.json  (resumable)
"""
import os, sys, json, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc

ROOT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "events")
END = int(os.getenv("END_BLOCK", 26_500_000))
CHUNK = 50_000
pad = lambda a: "0x" + "0" * 24 + a.lower()[2:]
WST, WETH = "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0", "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
T = dict(
    Supply="0x2b627736bca15cd5381dcf80b0bf11fd197d01a037c52b927a881a10fb73ba61",
    Withdraw="0x3115d1449a7b732c986cba18244e897a450f61e1bb8d589cd2e69e6c8924f9f7",
    Borrow="0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0",
    Repay="0xa534c8dbe71f871f9f3530e97a74601fea17b426cae02e1c5aee42c96c784051",
    LiquidationCall="0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286",
    UserEModeSet="0xd728da875fc88944cbf17638bcbe4af0eedaef63becd1d1c57cc097eb4608d84",
    FlashLoan="0xefefaba5e921573100900a3ad9cf29f222d995fb3b6045797eaea7521bd8d6f0",
)
POOLS = {
    "aave_core": ("0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", 16_490_000),
    "spark":     ("0xC13e21B648A5Ee794902342038FF3aDAB66BE987", 17_200_000),
    "aave_lido": ("0x4e033931ad43597d96D6bcc25c280717730B58B1", 20_250_000),
}
QUERIES = {
    "SW":    [[T["Supply"], T["Withdraw"]], [pad(WST)]],
    "BR":    [[T["Borrow"], T["Repay"]], [pad(WETH)]],
    "LIQ":   [[T["LiquidationCall"]], [pad(WST)]],
    "EMODE": [[T["UserEModeSet"]]],
    "FL":    [[T["FlashLoan"]], None, [pad(WST), pad(WETH)]],
}

def job(pool, q, a, b):
    d = os.path.join(ROOT, f"{pool}_{q}"); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, f"{a}_{b}.json")
    if os.path.exists(f):
        return 0
    logs = rpc.get_logs(POOLS[pool][0], QUERIES[q], a, b, step=10_000)
    slim = [{k: l[k] for k in ("blockNumber", "transactionHash", "logIndex", "topics", "data")} for l in logs]
    json.dump(slim, open(f + ".tmp", "w")); os.replace(f + ".tmp", f)
    return len(slim)

if __name__ == "__main__":
    jobs = []
    for pool, (_, start) in POOLS.items():
        for q in QUERIES:
            for a in range(start, END + 1, CHUNK):
                jobs.append((pool, q, a, min(a + CHUNK - 1, END)))
    print(len(jobs), "jobs", flush=True)
    done = tot = 0
    with cf.ThreadPoolExecutor(int(os.getenv("WORKERS", 8))) as ex:
        futs = {ex.submit(job, *j): j for j in jobs}
        for fu in cf.as_completed(futs):
            done += 1
            try:
                tot += fu.result()
            except Exception as e:
                print("FAIL", futs[fu], str(e)[:120], flush=True)
            if done % 50 == 0:
                print(f"{done}/{len(jobs)} logs={tot}", flush=True)
    print("done", tot)
