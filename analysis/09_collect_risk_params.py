"""Monthly e-mode parameters of the ETH-correlated category (id 1) on each pool.
Tries the v3.2+ getter first, then the v3.0/3.1 getter."""
import os, sys, json, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
import rpc, multicall as mc, blocks
POOLS = {"aave_core": ("0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2", dt.date(2023, 2, 1)),
         "spark": ("0xC13e21B648A5Ee794902342038FF3aDAB66BE987", dt.date(2023, 5, 15)),
         "aave_lido": ("0x4e033931ad43597d96D6bcc25c280717730B58B1", dt.date(2024, 9, 15))}
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "emode_params.json")
def get(pool, cat, b):
    for s in ["getEModeCategoryCollateralConfig(uint8)", "getEModeCategoryData(uint8)"]:
        try:
            r = rpc.call("eth_call", [{"to": pool, "data": "0x" + (mc.sel(s) + cat.to_bytes(32, "big")).hex()}, hex(b)], tries=2)
            w = [int(r[2 + 64*i: 66 + 64*i], 16) for i in range((len(r) - 2) // 64)]
            if s.startswith("getEModeCategoryData"):
                w = w[1:]  # dynamic struct offset
            if len(w) >= 3 and w[0] > 0:
                return {"ltv": w[0] / 1e4, "lt": w[1] / 1e4, "lb": w[2] / 1e4, "getter": s.split("(")[0]}
        except Exception:
            pass
    return None
if __name__ == "__main__":
    out = []
    for p, (a, start) in POOLS.items():
        d = start
        while d <= dt.date(2026, 11, 1):
            b = blocks.block_of_date(d)
            out.append({"pool": p, "date": d.isoformat(), "block": b, **{f"cat{c}": get(a, c, b) for c in (1,)}})
            d = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1) if d.day == 1 else (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        print(p, out[-1], flush=True)
    json.dump(out, open(OUT, "w"), indent=0)
