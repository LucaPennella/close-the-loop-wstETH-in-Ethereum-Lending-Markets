"""Follow the borrowed WETH through the receipts of a sample of net construction groups.

Sample per venue: the 30 largest groups by dC, plus 30 random groups (seed 7) from each rho bucket [0, 0.5),
[0.5, 0.9) and [0.9, inf). In each receipt we measure
  conversion   WETH, or ETH unwrapped from it, turned into wstETH or stETH at a liquidity source in the transaction;
  repay_other  WETH repaid to another lending venue that releases wstETH, or to the same venue while wstETH leaves it;
  to_eoa       WETH whose net holder at the end of the transaction is an externally owned account.
The first of these that covers at least half of dD gives the label (E3_recursion, loop_migration, then
fluid_swap_or_migration for Fluid flows, then alternative_use); otherwise the group is inconclusive.
Receipts are read from validation/data/receipts/ and fetched only if missing.
Outputs: funding_path_sample.csv, funding_path.json.
"""
import os, sys, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, f"{ROOT}/analysis")
import receipts as R
O = f"{ROOT}/validation/data"
AWETH = {"aave_core": "0x4d5f47fa6a74757f35c14fd3a6ef8e3c9bc514e8", "spark": "0x59cd1c87501baa753d0b5b5ab5d8416a45cd71db",
         "aave_lido": "0xfa1fdbbd71b0aa16162d76914d69cd8cb3ef92da"}
ATOK = {"aave_core": "0x0b925ed163218f6662a35e0f0371ac234f9e9371", "spark": "0x12b54025c112aa61face2cdb7118740875a566e9",
        "aave_lido": "0xc035a7cf15375ce2706766804551791ad035e0c2"}
LENDING_HINT = set(ATOK.values()) | set(AWETH.values()) | {"0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "0x52aa899454998be5b000ad077a46bbe360f4e497",
                                                          "0xa17581a9e3356d9a858b789d68b4d866e593ae94"}
probe_cache = f"{O}/address_probe.json"
# lending venues: WETH sinks (repayments) and wstETH sources (collateral withdrawals); Aave V2 aWETH, Compound III WETH,
# Morpho Blue, Fluid Liquidity, Euler wstETH vault as probed
WETH_SINKS = set(AWETH.values()) | {"0x030ba81f1c18d280636f32af80b9aad02cf0854e", "0xa17581a9e3356d9a858b789d68b4d866e593ae94",
                                    "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "0x52aa899454998be5b000ad077a46bbe360f4e497",
                                    "0xd8b27cf359b7d15710a5be299af6e7bf904984c2", "0xe2d6a2a16ff6d3bbc4c90736a7e6f7cc3c9b8fa9"}
WST_SOURCES = set(ATOK.values()) | {"0xa17581a9e3356d9a858b789d68b4d866e593ae94", "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb",
                                    "0x52aa899454998be5b000ad077a46bbe360f4e497", "0xf6e2efdf175e7a91c8847dade42f2d39a9ae57d4",
                                    "0x1982b2f5814301d4e9a8b0201555376e62f82428"}  # Euler ewstETH-1, Aave V2 astETH
LENDING_ALL = WETH_SINKS | WST_SOURCES

def is_eoa(a, probe):
    p = probe.get(a)
    return p is not None and p["code_len"] in (0, 23)

def classify(row, probe):
    d = R.decode(row.tx)
    if d["status"] != 1:
        return {"label": "failed_tx"}
    dD_eth = row.dD
    # addresses that release wstETH or stETH in the tx
    wst_out = {}
    for li, f, to, v in d["wst"]:
        wst_out[f] = wst_out.get(f, 0) + v * row.spt
    for li, f, to, v in d["steth"]:
        wst_out[f] = wst_out.get(f, 0) + v
    weth_in = {}
    for li, f, to, v in d["weth"]:
        weth_in[to] = weth_in.get(to, 0) + v
    # conversion: only at genuine liquidity sources (AMM pools by getter, Balancer Vault, Uniswap v4, Curve stETH/ETH,
    # CoW settlement); routers, adapters and account contracts that merely forward both tokens are excluded
    MORPHO, FLUID = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb", "0x52aa899454998be5b000ad077a46bbe360f4e497"
    AMM = {k for k, p in probe.items() if p.get("coin0") or p.get("token0")} | {"0xba12222222228d8ba445958a75a0704d566bf2c8",
           "0x000000000004444c5dc75cb358380d2e3de08a90", "0xdc24316b9ae028f1497c275eb9192a3ea0f67022", "0x9008d19f58aabd9ed0d60971565aa8510560ab41"}
    conv_dex, fluid_amb = 0.0, 0.0
    for addr, v in weth_in.items():
        if addr in AMM and addr in wst_out:
            conv_dex += min(v, wst_out[addr])
        elif addr == FLUID and addr in wst_out:
            fluid_amb += min(v, wst_out[addr])
    # migration: WETH paid to another lending venue that releases wstETH in the same transaction
    w_sink = sum(v for addr, v in weth_in.items() if addr in WETH_SINKS and addr != AWETH[row.pool])
    w_src = sum(v for addr, v in wst_out.items() if addr in WST_SOURCES and addr != ATOK[row.pool])
    repay_other = min(w_sink, w_src)
    # same venue, other account (position transfer) or own refinancing: WETH repaid to this venue and wstETH withdrawn from it
    same = min(weth_in.get(AWETH[row.pool], 0.0), wst_out.get(ATOK[row.pool], 0.0))
    repay_other = max(repay_other, same)
    # Morpho Blue / Fluid: WETH in and wstETH out = migration of a Morpho/Fluid position unless the wstETH is returned (flash)
    unwrapped = sum(v for _, _, v in d["unwrap"])
    staked = sum(v for _, _, v in d["submitted"]) + sum(v for li, f, to, v in d["steth"] if f in AMM and f not in weth_in)
    conv_stake = min(unwrapped + d["value"], staked)
    conv = conv_dex + conv_stake
    # net end-of-tx WETH holders
    net = {}
    for li, f, to, v in d["weth"]:
        net[f] = net.get(f, 0) - v; net[to] = net.get(to, 0) + v
    for li, dst, v in d["wrap"]:
        net[dst] = net.get(dst, 0) + v
    for li, src, v in d["unwrap"]:
        net[src] = net.get(src, 0) - v
    to_eoa = sum(v for k, v in net.items() if v > 0 and is_eoa(k, probe) and k != AWETH[row.pool] and k != row.onBehalfOf)
    e2 = bool(row.E2)
    if conv >= 0.5 * dD_eth:
        lab = "E3_recursion"
    elif repay_other >= 0.5 * dD_eth:
        lab = "loop_migration"
    elif fluid_amb >= 0.5 * dD_eth:
        lab = "fluid_swap_or_migration"
    elif to_eoa >= 0.5 * dD_eth:
        lab = "alternative_use"
    else:
        lab = "inconclusive"
    return {"label": lab, "conv": conv, "conv_dex": conv_dex, "conv_stake": conv_stake, "repay_other": repay_other,
            "to_eoa": to_eoa, "fluid_amb": fluid_amb, "E2": e2, "eth_value": d["value"], "tx_to": d["to"], "n_weth_logs": len(d["weth"]), "n_wst_logs": len(d["wst"])}

def sample():
    S = []
    for pool in AWETH:
        c = pd.read_parquet(f"{O}/net_construction_{pool}.parquet"); c["pool"] = pool
        top = c.nlargest(30, "dC").assign(stratum="top30")
        rest = c.drop(top.index)
        rest["bucket"] = pd.cut(rest.rho, [-np.inf, 0.5, 0.9, np.inf], right=False, labels=["rho<0.5", "0.5-0.9", ">=0.9"])
        parts = [g.sample(min(30, len(g)), random_state=7).assign(stratum="random_" + str(b)) for b, g in rest.groupby("bucket", observed=True)]
        S.append(pd.concat([top] + [x.drop(columns="bucket") for x in parts]))
    return pd.concat(S, ignore_index=True)

if __name__ == "__main__":
    S = sample()
    R.fetch(S.tx.tolist(), workers=int(os.getenv("WORKERS", 4)))
    # probe WETH counterparties for EOA detection
    sys.path.insert(0, os.path.dirname(__file__))
    from v06_probe_addresses import probe as P
    addrs = set()
    for tx in S.tx:
        try:
            d = R.decode(tx)
            addrs |= {x for row in d["weth"] + d["wst"] + d["steth"] for x in row[1:3]}
        except Exception:
            pass
    probe = P(sorted(addrs))
    rows = []
    for r in S.itertuples(index=False):
        try:
            rows.append({**r._asdict(), **classify(r, probe)})
        except Exception as e:
            rows.append({**r._asdict(), "label": "receipt_missing", "err": str(e)[:80]})
    X = pd.DataFrame(rows)
    X.to_csv(f"{O}/funding_path_sample.csv", index=False)
    out = {}
    for pool, g in X.groupby("pool"):
        o = {"n": int(len(g))}
        for st, h in g.groupby("stratum"):
            o[st] = {"n": int(len(h)), "labels_n": h.label.value_counts().to_dict(),
                     "labels_dC_share": (h.groupby("label").dC.sum() / h.dC.sum()).round(4).to_dict()}
        out[pool] = o
    json.dump(out, open(f"{O}/funding_path.json", "w"), indent=1)
    print(json.dumps(out, indent=1))
