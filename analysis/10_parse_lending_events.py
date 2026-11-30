"""Decode raw lending-pool logs into tidy parquet tables (one per pool)."""
import os, glob, json
import pandas as pd
R = os.path.join(os.path.dirname(__file__), "..", "data")
SIG = {
    "0x2b627736bca15cd5381dcf80b0bf11fd197d01a037c52b927a881a10fb73ba61": "Supply",
    "0x3115d1449a7b732c986cba18244e897a450f61e1bb8d589cd2e69e6c8924f9f7": "Withdraw",
    "0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0": "Borrow",
    "0xa534c8dbe71f871f9f3530e97a74601fea17b426cae02e1c5aee42c96c784051": "Repay",
    "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286": "LiquidationCall",
    "0xd728da875fc88944cbf17638bcbe4af0eedaef63becd1d1c57cc097eb4608d84": "UserEModeSet",
    "0xefefaba5e921573100900a3ad9cf29f222d995fb3b6045797eaea7521bd8d6f0": "FlashLoan",
}
A = lambda t: "0x" + t[-40:]
W = lambda d, i: int(d[2 + 64 * i: 2 + 64 * (i + 1)], 16)

def decode(l):
    t, d = l["topics"], l["data"]; ev = SIG[t[0]]
    r = dict(block=int(l["blockNumber"], 16), tx=l["transactionHash"], li=int(l["logIndex"], 16), event=ev)
    if ev == "Supply":
        r.update(reserve=A(t[1]), onBehalfOf=A(t[2]), user=A(hex(W(d, 0))[2:].zfill(40)), amount=W(d, 1))
    elif ev == "Withdraw":
        r.update(reserve=A(t[1]), onBehalfOf=A(t[2]), user=A(t[2]), to=A(t[3]), amount=W(d, 0))
    elif ev == "Borrow":
        r.update(reserve=A(t[1]), onBehalfOf=A(t[2]), user=A(hex(W(d, 0))[2:].zfill(40)), amount=W(d, 1), mode=W(d, 2), rate=W(d, 3))
    elif ev == "Repay":
        r.update(reserve=A(t[1]), onBehalfOf=A(t[2]), user=A(t[3]), amount=W(d, 0), useATokens=W(d, 1))
    elif ev == "LiquidationCall":
        r.update(reserve=A(t[1]), debtAsset=A(t[2]), onBehalfOf=A(t[3]), debtToCover=W(d, 0), amount=W(d, 1), user=A(hex(W(d, 2))[2:].zfill(40)), receiveAToken=W(d, 3))
    elif ev == "UserEModeSet":
        r.update(onBehalfOf=A(t[1]), category=W(d, 0))
    elif ev == "FlashLoan":
        r.update(target=A(t[1]), reserve=A(t[2]), user=A(hex(W(d, 0))[2:].zfill(40)), amount=W(d, 1), mode=W(d, 2), premium=W(d, 3))
    return r

if __name__ == "__main__":
    for pool in ["aave_core", "spark", "aave_lido"]:
        rows = []
        files = glob.glob(f"{R}/raw/events/{pool}_*/*.json")
        for f in files:
            rows.extend(decode(l) for l in json.load(open(f)))
        if not files and os.path.exists(f"{R}/raw/lending_logs_raw.parquet"):  # archived raw trail
            raw = pd.read_parquet(f"{R}/raw/lending_logs_raw.parquet"); raw = raw[raw.pool == pool]
            for r in raw.itertuples():
                rows.append(decode({"blockNumber": hex(r.block), "transactionHash": r.tx, "logIndex": hex(r.log_index),
                                    "topics": [t for t in (r.topic0, r.topic1, r.topic2, r.topic3) if t], "data": r.data}))
        df = pd.DataFrame(rows).drop_duplicates(["tx", "li"]).sort_values(["block", "li"]).reset_index(drop=True)
        for c in ["amount", "debtToCover", "premium", "rate"]:
            if c in df:
                df[c] = df[c].astype(float) / (1e27 if c == "rate" else 1e18)
        df.to_parquet(f"{R}/processed/events_{pool}.parquet")
        print(pool, len(df), df.event.value_counts().to_dict())
