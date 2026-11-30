"""Case study: the first 24 hours of wstETH on Aave V3 Core, rebuilt from on-chain data only
(Pool logs in the window, plus transaction objects and receipts of every wstETH-related transaction)."""
import os, sys, json, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import rpc, blocks
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
POOL = "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2"
V2_POOL = "0x7d2768de32b0b80b7a3454c06bdac94a69ddc7a9"           # Aave V2 LendingPool
WST, STETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "0xae7ab96520de3a18e5e111b5eaab095312d7fe84"
SUPPLY = "0x2b627736bca15cd5381dcf80b0bf11fd197d01a037c52b927a881a10fb73ba61"
BORROW = "0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0"
V2_WITHDRAW = "0x3115d1449a7b732c986cba18244e897a450f61e1bb8d589cd2e69e6c8924f9f7"
ASSET = {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": ("WETH", 18), WST: ("wstETH", 18),
         "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": ("USDC", 6), "0xdac17f958d2ee523a2206206994597c13d831ec7": ("USDT", 6),
         "0x6b175474e89094c44da98b954eedeac495271d0f": ("DAI", 18), "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599": ("WBTC", 8)}
A = lambda t: "0x" + t[-40:]
if __name__ == "__main__":
    ev = pd.read_parquet(f"{D}/processed/events_aave_core.parquet")
    b0 = int(ev[(ev.event == "Supply") & (ev.reserve == WST)].block.min()); b1 = b0 + 7_200   # first wstETH supply + 24 h
    CACHE = f"{D}/raw/launch_day_raw.json"   # raw logs, transactions and receipts, so the case study reruns offline
    raw = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    if raw.get("window") != [b0, b1]:
        raw = {"window": [b0, b1], "logs": [{k: l[k] for k in ("blockNumber", "transactionHash", "logIndex", "topics", "data")}
                                             for l in rpc.get_logs(POOL, [[SUPPLY, BORROW]], b0, b1, step=2_000)], "tx": {}, "receipts": {}}
    logs = raw["logs"]
    rows = []
    for l in logs:
        t = l["topics"]; sym, dec = ASSET.get(A(t[1]), (A(t[1])[:8], 18))
        rows.append(dict(tx=l["transactionHash"], block=int(l["blockNumber"], 16), ev="Supply" if t[0] == SUPPLY else "Borrow",
                         reserve=sym, onBehalfOf=A(t[2]), amount=int(l["data"][66:130], 16) / 10 ** dec))
    pe = pd.DataFrame(rows)
    wst_accounts = set(pe[(pe.ev == "Supply") & (pe.reserve == "wstETH")].onBehalfOf)
    sample = set(pe[pe.reserve == "wstETH"].tx) | set(pe[(pe.ev == "Borrow") & pe.onBehalfOf.isin(wst_accounts)].tx)
    def get(h):
        if h not in raw["tx"]:
            t = rpc.call("eth_getTransactionByHash", [h]); r = rpc.call("eth_getTransactionReceipt", [h])
            raw["tx"][h] = {k: t[k] for k in ("from", "to", "input", "blockNumber")}
            raw["receipts"][h] = {"gasUsed": r["gasUsed"], "logs": [{k: l[k] for k in ("address", "topics", "data")} for l in r["logs"]]}
        return raw["tx"][h], raw["receipts"][h]
    def fetch(h):
        t, r = get(h)
        v2 = [l for l in r["logs"] if l["address"].lower() == V2_POOL and l["topics"][0] == V2_WITHDRAW and A(l["topics"][1]) == STETH]
        return dict(tx=h, sender=t["from"].lower(), to=(t["to"] or "").lower(), selector=t["input"][:10], gas=int(r["gasUsed"], 16),
                    n_logs=len(r["logs"]), v2_steth_withdraw=len(v2) > 0, block=int(t["blockNumber"], 16))
    with cf.ThreadPoolExecutor(6) as ex:
        tx = pd.DataFrame(list(ex.map(fetch, sorted(sample))))
    json.dump(raw, open(CACHE, "w"))
    labels = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch_day_labels.json")))
    def channel(r):
        if r.to == POOL: return "Direct Pool call"
        if r.v2_steth_withdraw or labels.get(r.to) == "migration": return "V2->V3 migration helper"
        if r.selector == "0x1cff79cd" or labels.get(r.to) == "automation": return "Automation recipe (smart wallet)"
        if labels.get(r.to) == "swap": return "Swap adapter"
        if labels.get(r.to) == "wallet": return "Smart-wallet module"
        return "Other contract"
    tx["channel"] = tx.apply(channel, axis=1)
    tx["ts"] = [blocks.date_of(b).isoformat() for b in tx.block]
    tx = tx.sort_values("block"); tx.to_csv(f"{D}/processed/case_launch_day_txs.csv", index=False)
    pe[pe.tx.isin(sample)].to_csv(f"{D}/processed/case_launch_day_pool_events.csv", index=False)
    # iterative loopers: alternating Supply(wstETH) / Borrow(any) by the same account, in separate transactions
    s = pe[pe.tx.isin(sample) & (((pe.ev == "Supply") & (pe.reserve == "wstETH")) | (pe.ev == "Borrow"))].merge(tx[["tx", "ts"]], on="tx")
    loopers = []
    for acc, g in s.sort_values("block").groupby("onBehalfOf"):
        g = g.drop_duplicates(["tx", "ev"])
        seq = "".join("S" if e == "Supply" else "B" for e in g.ev)
        if seq.count("SB") >= 2:
            ts = pd.to_datetime(g.ts)
            loopers.append(dict(account=acc, sequence=seq, rounds=seq.count("SB"), minutes=round((ts.max() - ts.min()).total_seconds() / 60, 1),
                                median_gap_s=float(ts.diff().dt.total_seconds().median()),
                                borrowed={k: round(v, 2) for k, v in g[g.ev == "Borrow"].groupby("reserve").amount.sum().items()},
                                wst_supplied=round(float(g[g.ev == "Supply"].amount.sum()), 2)))
    bor = pe[pe.tx.isin(sample) & (pe.ev == "Borrow")]
    summ = {"window_blocks": [b0, b1], "window_utc": [blocks.date_of(b0).isoformat(), blocks.date_of(b1).isoformat()],
            "n_tx": int(len(tx)), "n_senders": int(tx.sender.nunique()), "by_channel": tx.channel.value_counts().to_dict(),
            "migrations_from_v2_steth": int(tx.v2_steth_withdraw.sum()), "median_logs_per_tx": float(tx.n_logs.median()), "max_logs_per_tx": int(tx.n_logs.max()),
            "wst_supplied_total": float(pe[pe.tx.isin(sample) & (pe.ev == "Supply") & (pe.reserve == "wstETH")].amount.sum()),
            "borrows_by_asset": {k: {"n": int(len(v)), "amount": round(float(v.amount.sum()), 2)} for k, v in bor.groupby("reserve")},
            "iterative_loopers": sorted(loopers, key=lambda x: -x["rounds"])}
    json.dump(summ, open(f"{D}/processed/case_launch_day_summary.json", "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in summ.items() if k != "iterative_loopers"}, indent=1, default=str))
    for l in summ["iterative_loopers"][:6]: print(l)
    print("unlabelled 'to' addresses:", tx[tx.channel == "Other contract"].to.value_counts().to_dict())
