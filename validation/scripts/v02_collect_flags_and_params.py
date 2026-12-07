"""Archive reads at every snapshot block. Needs an archive node unless validation/data/reads/ is complete.

For each of the 144 venue-date snapshots in data/raw/snapshots.zip we read getUserConfiguration for every account
(collateral and borrowing bitmap), the reserve ids of wstETH and WETH (their bit positions in that bitmap), the wstETH
reserve configuration (liquidation threshold and, before v3.2, its e-mode category), LTV and LT of every e-mode
category in use (plus its collateral bitmap on v3.2+) and the block timestamp. One JSON file per snapshot is written
to validation/data/reads/ and existing files are skipped. Set ETH_RPC_URLS to use your own node (see analysis/rpc.py).
"""
import os, sys, json, zipfile, time, concurrent.futures as cf
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import rpc, multicall as mc
from eth_abi import decode
WST, WETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
POOL = {"aave_core": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", "spark": "0xC13e21B648A5Ee794902342038FF3aDAB66BE987",
        "aave_lido": "0x4e033931ad43597d96D6bcc25c280717730B58B1"}
OUT = f"{ROOT}/validation/data/reads"; os.makedirs(OUT, exist_ok=True)
S_CFG, S_RD, S_RCFG = mc.sel("getUserConfiguration(address)"), mc.sel("getReserveData(address)"), mc.sel("getConfiguration(address)")
S_EC32, S_EB32, S_ED31 = mc.sel("getEModeCategoryCollateralConfig(uint8)"), mc.sel("getEModeCategoryCollateralBitmap(uint8)"), mc.sel("getEModeCategoryData(uint8)")

def word(b, i):
    return int.from_bytes(b[32 * i: 32 * i + 32], "big")

def emode_params(pool, cat, block):
    if not cat:
        return None
    arg = cat.to_bytes(32, "big")
    res = mc.aggregate([(pool, S_EC32 + arg), (pool, S_EB32 + arg), (pool, S_ED31 + arg)], block)
    if res[0][0] and len(res[0][1]) >= 96 and word(res[0][1], 1) > 0:
        return {"v": "3.2", "ltv": word(res[0][1], 0) / 1e4, "lt": word(res[0][1], 1) / 1e4,
                "collateral_bitmap": word(res[1][1], 0) if res[1][0] else None}
    if res[2][0] and len(res[2][1]) >= 128:
        b = res[2][1][32:]  # dynamic struct: skip offset word
        return {"v": "3.0", "ltv": word(b, 0) / 1e4, "lt": word(b, 1) / 1e4, "price_source": "0x" + b[32 * 3 + 12: 32 * 4].hex()}
    return None

def one(name, snap):
    f = f"{OUT}/{name}.json"
    if os.path.exists(f):
        return name, "cached"
    pool, b = POOL[snap["pool"]], snap["block"]
    users = [r[0] for r in snap["rows"]]
    head = mc.aggregate([(pool, S_RD + mc.addr_arg(WST)), (pool, S_RD + mc.addr_arg(WETH)), (pool, S_RCFG + mc.addr_arg(WST))], b)
    id_wst, id_weth = word(head[0][1], 7), word(head[1][1], 7)
    rcfg = word(head[2][1], 0)
    res = mc.chunked([(pool, S_CFG + mc.addr_arg(u)) for u in users], b, size=400)
    cfg = {u: (word(r[1], 0) if r[0] else None) for u, r in zip(users, res)}
    cats = sorted({int(r[8]) for r in snap["rows"] if r[8]})
    em = {str(c): emode_params(pool, c, b) for c in cats}
    ts = int(rpc.call("eth_getBlockByNumber", [hex(b), False])["timestamp"], 16)
    out = {"pool": snap["pool"], "date": snap["date"], "block": b, "block_ts": ts, "id_wst": id_wst, "id_weth": id_weth,
           "wst_reserve_lt": ((rcfg >> 16) & 0xFFFF) / 1e4, "wst_reserve_ltv": (rcfg & 0xFFFF) / 1e4,
           "wst_reserve_emode_v30": (rcfg >> 168) & 0xFF, "emode": em,
           "user_config": {u: (hex(v) if v is not None else None) for u, v in cfg.items()}}
    json.dump(out, open(f, "w"))
    return name, len(users)

if __name__ == "__main__":
    z = zipfile.ZipFile(f"{ROOT}/data/raw/snapshots.zip")
    names = sorted(n for n in z.namelist() if n.endswith(".json"))
    only = sys.argv[1:]  # optional filter, e.g. aave_core_2026-11-26
    jobs = []
    for n in names:
        s = json.loads(z.read(n)); key = f"{s['pool']}_{s['date']}"
        if only and key not in only:
            continue
        jobs.append((key, s))
    t0 = time.time()
    with cf.ThreadPoolExecutor(int(os.getenv("WORKERS", 3))) as ex:
        for fu in cf.as_completed([ex.submit(one, *j) for j in jobs]):
            try:
                print(*fu.result(), f"{time.time() - t0:.0f}s", flush=True)
            except Exception as e:
                print("FAIL", str(e)[:200], flush=True)
