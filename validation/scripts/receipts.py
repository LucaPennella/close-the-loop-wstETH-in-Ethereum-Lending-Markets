"""Cached transaction receipts and a small decoder for the token flows used in v09 and v12.

decode(tx) returns the WETH, stETH and wstETH transfers, WETH wraps and unwraps, Lido submissions and the set of
topic-0 values, in log order. Receipts live in validation/data/receipts/<tx>.json; get() fetches missing ones.
"""
import os, sys, json, concurrent.futures as cf
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "analysis")); import rpc
C = f"{ROOT}/validation/data/receipts"; os.makedirs(C, exist_ok=True)
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"; WST = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
STETH = "0xae7ab96520de3a18e5e111b5eaab095312d7fe84"; ZERO = "0x" + "0" * 40
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
T_DEPOSIT = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"   # WETH Deposit(dst, wad)
T_WITHDRAW = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"  # WETH Withdrawal(src, wad)
T_SUBMITTED = "0x96a25c8ce0baabc1fdefd93e9ed25d8e092a3332f3aa9a41722b5697231d1d1a"  # Lido Submitted(sender, amount, referral)

def get(tx):
    f = f"{C}/{tx}.json"
    if os.path.exists(f):
        return json.load(open(f))
    r = rpc.call("eth_getTransactionReceipt", [tx])
    t = rpc.call("eth_getTransactionByHash", [tx])
    r["_tx"] = {"from": t["from"].lower(), "to": (t.get("to") or "").lower(), "value": int(t["value"], 16) / 1e18, "input4": t["input"][:10]}
    json.dump(r, open(f, "w"))
    return r

def fetch(txs, workers=4):
    todo = [t for t in set(txs) if not os.path.exists(f"{C}/{t}.json")]
    with cf.ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda t: _safe(t), todo))

def _safe(t):
    try:
        get(t)
    except Exception as e:
        print("receipt fail", t, str(e)[:100], flush=True)

def a(topic):
    return "0x" + topic[-40:]

def decode(tx):
    r = get(tx)
    out = {"from": r["_tx"]["from"], "to": r["_tx"]["to"], "value": r["_tx"]["value"], "status": int(r["status"], 16),
           "weth": [], "steth": [], "wst": [], "wrap": [], "unwrap": [], "submitted": [], "topics": set(), "emitters": set()}
    for lg in r["logs"]:
        ad = lg["address"].lower(); tp = lg["topics"]; li = int(lg["logIndex"], 16)
        if not tp:
            continue
        out["topics"].add(tp[0]); out["emitters"].add(ad)
        val = int(lg["data"][2:66], 16) / 1e18 if len(lg["data"]) >= 66 else 0.0
        if tp[0] == T_TRANSFER and len(tp) == 3:
            row = (li, a(tp[1]), a(tp[2]), val)
            if ad == WETH: out["weth"].append(row)
            elif ad == STETH: out["steth"].append(row)
            elif ad == WST: out["wst"].append(row)
        elif ad == WETH and tp[0] == T_DEPOSIT:
            out["wrap"].append((li, a(tp[1]), val))
        elif ad == WETH and tp[0] == T_WITHDRAW:
            out["unwrap"].append((li, a(tp[1]), val))
        elif ad == STETH and tp[0] == T_SUBMITTED:
            out["submitted"].append((li, a(tp[1]), val))
    return out
