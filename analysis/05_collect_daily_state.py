"""Daily protocol-level state (00:00 UTC) via Multicall3 at archive blocks.

Per day: wstETH stEthPerToken & totalSupply; for each lending pool the wstETH aToken
supply, WETH variable debt, WETH borrow/supply rates and wstETH reserve configuration;
Sky WSTETH-A/B ilk state; wstETH balances of key custodians.
"""
import os, sys, json, datetime as dt, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc, multicall as mc, blocks
from eth_abi import encode, decode

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "daily_state.jsonl")
WST = "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0"
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
POOLS = {"aave_core": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2",
         "spark": "0xC13e21B648A5Ee794902342038FF3aDAB66BE987",
         "aave_lido": "0x4e033931ad43597d96D6bcc25c280717730B58B1"}
VAT, SPOT = "0x35D1b3F3D7966A1DFe207aa4514C12a259A0492B", "0x65C79fcB50Ca1594B025960e539eD7A9a6D434A3"
ILKS = {"WSTETH-A": "0x10CD5fbe1b404B7E19Ef964B63939907bdaf42E2", "WSTETH-B": "0x248cCBf4864221fC0E840F29BB042ad5bFC89B5c"}
CUSTODIANS = {  # wstETH holders tracked daily (labels: see labels.py)
    "balancer_vault": "0xBA12222222228d8Ba445958a75a0704d566BF2C8",
    "morpho_blue": "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb",
    "fluid_liquidity": "0x52Aa899454998Be5b000Ad077a46Bbe360F4e497",
    "arbitrum_gateway": "0x0F25c1DC2a9922304f2eac71DCa9B07E310e8E5a",
    "optimism_bridge": "0x76943C0D61395d8F2edF9060e1533529cAe05dE6",
}
SEL = {k: mc.sel(v) for k, v in dict(spt="stEthPerToken()", ts="totalSupply()", bal="balanceOf(address)",
       rd="getReserveData(address)", ilks="ilks(bytes32)").items()}
b32 = lambda s: s.encode().ljust(32, b"\0")

def tokens_of(pool):
    r = rpc.eth_call(pool, "0x" + (SEL["rd"] + mc.addr_arg(WST)).hex())
    w = bytes.fromhex(r[2:]); a_wst = "0x" + w[8*32+12:9*32].hex()
    r = rpc.eth_call(pool, "0x" + (SEL["rd"] + mc.addr_arg(WETH)).hex())
    w = bytes.fromhex(r[2:]); d_weth = "0x" + w[10*32+12:11*32].hex(); a_weth = "0x" + w[8*32+12:9*32].hex()
    return a_wst, a_weth, d_weth

TOK = {p: tokens_of(a) for p, a in POOLS.items()}

def snapshot(day):
    b = blocks.block_of_date(day)
    calls, keys = [], []
    def add(k, t, data): keys.append(k); calls.append((t, data))
    add("spt", WST, SEL["spt"]); add("wst_supply", WST, SEL["ts"])
    for p, pool in POOLS.items():
        a_wst, a_weth, d_weth = TOK[p]
        add(f"{p}:a_wst_supply", a_wst, SEL["ts"]); add(f"{p}:weth_debt", d_weth, SEL["ts"])
        add(f"{p}:a_weth_supply", a_weth, SEL["ts"])
        add(f"{p}:rd_weth", pool, SEL["rd"] + mc.addr_arg(WETH)); add(f"{p}:rd_wst", pool, SEL["rd"] + mc.addr_arg(WST))
    for ilk, join in ILKS.items():
        add(f"{ilk}:vat", VAT, SEL["ilks"] + b32(ilk)); add(f"{ilk}:spot", SPOT, SEL["ilks"] + b32(ilk))
        add(f"{ilk}:join_bal", WST, SEL["bal"] + mc.addr_arg(join))
    for k, a in CUSTODIANS.items():
        add(f"bal:{k}", WST, SEL["bal"] + mc.addr_arg(a))
    res = mc.aggregate(calls, b)
    rec = {"date": day.isoformat(), "block": b}
    for k, (ok, data) in zip(keys, res):
        if not ok or len(data) == 0:
            continue
        w = [int.from_bytes(data[i:i+32], "big") for i in range(0, len(data), 32)]
        if k.endswith(":rd_weth") or k.endswith(":rd_wst"):
            rec[k] = {"config": str(w[0]), "liqIndex": str(w[1]), "liqRate": w[2] / 1e27, "varIndex": str(w[3]), "varRate": w[4] / 1e27}
        elif k.endswith(":vat"):
            rec[k] = {"Art": w[0] / 1e18, "rate": w[1] / 1e27, "spot": w[2] / 1e27, "line": w[3] / 1e45, "dust": w[4] / 1e45}
        elif k.endswith(":spot"):
            rec[k] = {"mat": w[1] / 1e27}
        else:
            rec[k] = w[0] / 1e18
    return rec

if __name__ == "__main__":
    start = dt.date(2022, 3, 20)  # Multicall3 deployment; earlier days handled by 05b (stEthPerToken only)
    end = dt.date(2026, 11, 26)
    have = set()
    if os.path.exists(OUT):
        have = {json.loads(l)["date"] for l in open(OUT)}
    days = [start + dt.timedelta(d) for d in range((end - start).days + 1)]
    days = [d for d in days if d.isoformat() not in have]
    print(len(days), "days to fetch", flush=True)
    with open(OUT, "a") as fo, cf.ThreadPoolExecutor(int(os.getenv("WORKERS", 3))) as ex:
        for i, rec in enumerate(ex.map(lambda d: (lambda: snapshot(d))() , days)):
            fo.write(json.dumps(rec) + "\n")
            if i % 100 == 0:
                print(i, rec["date"], flush=True); fo.flush()
