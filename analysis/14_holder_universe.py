"""Rule-based selection of the custody universe.

Rule: an address enters the custody universe if, at any month end from the first month in which the
circulating wstETH supply exceeded MIN_SUPPLY, it held at least THRESHOLD of that supply. Balances come from
the full Transfer history (data/processed/wsteth_transfers.parquet), so no address is chosen by hand.
Each selected address is then characterised on-chain at END_BLOCK (bytecode present or not; name/symbol;
Safe owners; AMM/vault getters). The on-chain reads are cached in data/raw/holder_probe.json so the step
reruns offline. Labels and categories are assigned in labels.py (Etherscan public name tags, checked
against these getters); every selected address must have an entry there, otherwise this script stops.
Outputs: data/processed/holder_universe.csv, data/processed/holder_month_shares.parquet.
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, numpy as np
import blocks
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
Z = "0x0000000000000000000000000000000000000000"
MIN_SUPPLY, THRESHOLD, END_BLOCK = 100_000, 0.01, 26_499_998
CACHE = f"{D}/raw/holder_probe.json"


def month_balances():
    t = pd.read_parquet(f"{D}/processed/wsteth_transfers.parquet", columns=["block", "from", "to", "amount"])
    months = list(pd.date_range("2021-03-01", "2026-11-01", freq="MS", tz="UTC")) + [pd.Timestamp("2026-11-26", tz="UTC")]
    edges = np.array([blocks.block_of(d.timestamp()) for d in months])
    f = pd.concat([pd.DataFrame({"a": t["to"].values, "b": t.block.values, "x": t.amount.values}),
                   pd.DataFrame({"a": t["from"].values, "b": t.block.values, "x": -t.amount.values})])
    f = f[f.a != Z]
    f["m"] = np.searchsorted(edges, f.b.values, side="right")          # flows before edge i have m <= i
    g = f.groupby(["a", "m"]).x.sum().unstack(fill_value=0).reindex(columns=range(len(edges) + 1), fill_value=0)
    g = g.cumsum(axis=1).iloc[:, :len(edges)].clip(lower=0)            # rounding noise below zero -> 0
    g.columns = [d.strftime("%Y-%m-%d") for d in months]
    return g


def probe(addrs):
    import rpc, multicall as mc
    from eth_abi import decode
    def dstr(b):
        try:
            return decode(["string"], b)[0] if len(b) > 32 else b.rstrip(b"\0").decode(errors="ignore")
        except Exception:
            return ""
    P = {"name": "name()", "symbol": "symbol()", "getOwners": "getOwners()", "VERSION": "VERSION()", "token0": "token0()",
         "UNDERLYING_ASSET_ADDRESS": "UNDERLYING_ASSET_ADDRESS()", "asset": "asset()", "owner": "owner()"}
    calls = [(a, mc.sel(s)) for a in addrs for s in P.values()]
    res = mc.chunked(calls, END_BLOCK, size=200)
    out, k = {}, 0
    for a in addrs:
        code = rpc.call("eth_getCode", [a, hex(END_BLOCK)])
        r = {"code_bytes": (len(code) - 2) // 2}
        for nm in P:
            ok, data = res[k]; k += 1
            if ok and data:
                r[nm] = dstr(data) if nm in ("name", "symbol", "VERSION") else (
                    f"{max(0, (len(data) - 64) // 32)} owners" if nm == "getOwners" else "0x" + data[12:32].hex())
        out[a] = r
    return out


if __name__ == "__main__":
    from labels import LABELS
    g = month_balances()
    sup = g.sum(axis=0)
    share = g.div(sup, axis=1)
    eligible = [c for c in share.columns if sup[c] >= MIN_SUPPLY]
    peak = share[eligible].max(axis=1)
    sel = peak[peak >= THRESHOLD].sort_values(ascending=False)
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    missing = [a for a in sel.index if a not in cache]
    if missing:
        cache.update(probe(missing))
        json.dump(cache, open(CACHE, "w"), indent=1)
    unl = [a for a in sel.index if a not in LABELS]
    if unl:
        sys.exit(f"{len(unl)} selected addresses have no label in labels.py: {unl}")
    u = pd.DataFrame({"address": sel.index, "peak_share": sel.values,
                      "peak_month": share.loc[sel.index, eligible].idxmax(axis=1).values,
                      "end_share": share.loc[sel.index].iloc[:, -1].values})
    u["kind"] = ["EOA" if cache[a]["code_bytes"] == 0 else ("EIP-7702 account" if cache[a]["code_bytes"] == 23 else "contract") for a in u.address]
    u["label"] = [LABELS[a][0] for a in u.address]
    u["category"] = [LABELS[a][1] for a in u.address]
    u.to_csv(f"{D}/processed/holder_universe.csv", index=False)
    share.loc[sel.index].to_parquet(f"{D}/processed/holder_month_shares.parquet")
    cov = share.loc[sel.index, eligible].sum(axis=0)
    summ = {"rule": {"min_supply": MIN_SUPPLY, "threshold": THRESHOLD, "first_month": eligible[0], "last_month": eligible[-1]},
            "n_selected": int(len(sel)), "n_contracts": int((u.kind != "EOA").sum()), "n_eoa": int((u.kind == "EOA").sum()),
            "coverage_min": float(cov.min()), "coverage_median": float(cov.median()), "coverage_end": float(cov.iloc[-1]),
            "n_addresses_ever_positive": int((g.max(axis=1) > 0).sum()),
            "by_category_end": u.groupby("category").end_share.sum().round(4).to_dict()}
    json.dump(summ, open(f"{D}/processed/holder_universe.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))
