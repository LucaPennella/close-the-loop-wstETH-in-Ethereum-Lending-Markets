"""Where the wstETH in same-transaction deposit-borrow groups comes from (no network).

A group is one venue, transaction and beneficiary (onBehalfOf) with a wstETH Supply and a WETH Borrow. Using all
wstETH Transfer logs of the transaction, each origin (see v05) is netted against wstETH sent back to it later in the
same transaction, which removes flash loans and round trips. Origins are then typed: mint (wrap or stake), AMM (pool
getters, or an unreturned outflow from the Balancer Vault or the Uniswap v4 PoolManager), Morpho Blue withdrawal,
Fluid (a swap or a vault, ambiguous), another lending venue, own funds (beneficiary, caller, EOAs and small account
contracts), other, or unprobed. The supplied wstETH counts as acquired in the transaction (E2) when minted plus AMM
wstETH, in ETH, covers at least half of the WETH borrowed.
Outputs: atomic_evidence_<pool>.parquet, atomic_evidence.json.
"""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
O = f"{ROOT}/validation/data"
ZERO = "0x" + "0" * 40
ATOK = {"aave_core": "0x0b925ed163218f6662a35e0f0371ac234f9e9371", "spark": "0x12b54025c112aa61face2cdb7118740875a566e9",
        "aave_lido": "0xc035a7cf15375ce2706766804551791ad035e0c2"}
FLASH = {"0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb": "Morpho Blue", "0xba12222222228d8ba445958a75a0704d566bf2c8": "Balancer Vault",
         "0x52aa899454998be5b000ad077a46bbe360f4e497": "Fluid Liquidity", "0x000000000004444c5dc75cb358380d2e3de08a90": "Uniswap v4"}
probe = json.load(open(f"{O}/address_probe.json"))

def otype(a, ben, caller):
    if a == ZERO:
        return "mint"
    if a in (ben, caller):
        return "own"
    if a in ATOK.values():
        return "lending"
    if a in FLASH:
        return "flash_venue"
    p = probe.get(a)
    if p is None:
        return "unprobed"
    if p["token0"] or p["coin0"]:
        return "amm"
    nm = (p["name"] or "").lower()
    if any(k in nm for k in ["compound", "aave", "spark", "evk vault", "euler", "morpho"]):
        return "lending"
    if p["code_len"] in (0, 23) or (p["code_len"] < 2000 and not p["name"]):
        return "own"
    return "other"

t = pd.read_parquet(f"{O}/wst_transfers_in_supply_txs.parquet").sort_values(["tx", "li"])
by_tx = {tx: g[["li", "from", "to", "amount"]].values for tx, g in t.groupby("tx", sort=False)}
summary = {}
for pool in ATOK:
    G = pd.read_parquet(f"{O}/supply_groups_{pool}.parquet")
    ev = pd.read_parquet(f"{ROOT}/data/processed/events_{pool}.parquet", columns=["tx", "event", "reserve", "onBehalfOf", "user", "li"])
    callers = ev[(ev.event == "Supply")].groupby(["tx", "onBehalfOf"]).user.first()
    A = G[G.weth > 0].copy()
    A["caller"] = [callers.get((tx, o), None) for tx, o in zip(A.tx, A.onBehalfOf)]
    recs = []
    for r in A.itertuples(index=False):
        rows = by_tx.get(r.tx)
        net = {}
        if rows is not None:
            seen, first_from = set(), {}
            for li, f, to, amt in rows:
                if f not in seen and f != ATOK[pool]:
                    net[f] = net.get(f, 0.0) + amt; first_from[f] = True
                elif to in first_from:  # wstETH returned to an origin: net it out
                    net[to] = net.get(to, 0.0) - amt
                seen.add(to)
        cat = {}
        for a, v in net.items():
            if v > 0:
                k = otype(a, r.onBehalfOf, r.caller)
                if k == "flash_venue":   # not returned within the transaction
                    k = {"Balancer Vault": "amm", "Uniswap v4": "amm", "Morpho Blue": "venue_withdrawal"}.get(FLASH[a], "fluid_ambiguous")
                cat[k] = cat.get(k, 0.0) + v
        tot = sum(cat.values())
        scale = min(1.0, r.wst / tot) if tot > 0 else 0.0  # attribute at most the supplied amount
        cat = {k: v * scale for k, v in cat.items()}
        acquired = cat.get("mint", 0) + cat.get("amm", 0)
        recs.append({**{f"src_{k}": cat.get(k, 0.0) for k in ["mint", "amm", "own", "lending", "venue_withdrawal", "fluid_ambiguous", "other", "unprobed"]},
                     "acquired_wst": acquired})
    E = pd.concat([A.reset_index(drop=True), pd.DataFrame(recs)], axis=1)
    E["acq_cover"] = E.acquired_wst * E.spt / E.weth          # acquired wstETH (ETH value) / WETH borrowed
    E["E2"] = E.acq_cover >= 0.5
    mig = E.src_lending + E.src_venue_withdrawal
    E["label"] = np.select([E.E2, mig >= 0.5 * E.wst, (E.src_own >= 0.5 * E.wst)], ["acquired_in_tx", "migration_refi", "own_funds"], "unresolved")
    E.to_parquet(f"{O}/atomic_evidence_{pool}.parquet")
    tot_vol = G.wst.sum()
    s = {"gross_supply_wst": float(tot_vol), "atomic_groups": int(len(E)), "atomic_share": float(E.wst.sum() / tot_vol)}
    for thr in [0.0, 0.5, 0.9]:
        x = E[E.ratio >= thr] if thr > 0 else E
        key = "any" if thr == 0 else f"rho_ge_{thr}"
        s[key] = {"share_of_gross": float(x.wst.sum() / tot_vol), "n": int(len(x)),
                  "E2_share_of_gross": float(x.wst[x.E2].sum() / tot_vol),
                  "E2_share_within": float(x.wst[x.E2].sum() / x.wst.sum()) if len(x) else None,
                  "label_mix_within": (x.groupby("label").wst.sum() / x.wst.sum()).round(4).to_dict() if len(x) else {},
                  "source_mix_within": {k[4:]: float(x[k].sum() / x.wst.sum()) for k in x.columns if k.startswith("src_")} if len(x) else {}}
    # concentration of atomic volume
    c = E.groupby("onBehalfOf").wst.sum().sort_values(ascending=False)
    s["top1_beneficiary_share_of_atomic"] = float(c.iloc[0] / c.sum()); s["top10_beneficiary_share_of_atomic"] = float(c.iloc[:10].sum() / c.sum())
    s["top10_beneficiaries"] = c.index[:10].tolist()
    s["atomic_excl_top10_share_of_gross_excl_top10"] = float(E.wst[~E.onBehalfOf.isin(c.index[:10])].sum() / G.wst[~G.onBehalfOf.isin(c.index[:10])].sum())
    s["atomic_tx_share_events"] = float(len(E) / len(G))
    summary[pool] = s
json.dump(summary, open(f"{O}/atomic_evidence.json", "w"), indent=1)
print(json.dumps(summary, indent=1))
