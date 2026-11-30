"""BalanceTransfer events of the wstETH aTokens (positions moved without Supply)."""
import os, sys, json, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
import rpc
BT = "0x4beccb90f994c31aced7a23b5611020728a23d8ec5cddd1a3e9d97b96fda8666"
ATOK = {"aave_core": ("0x0b925ed163218f6662a35e0f0371ac234f9e9371", 16_490_000),
        "spark": ("0x12b54025c112aa61face2cdb7118740875a566e9", 17_200_000),
        "aave_lido": ("0xc035a7cf15375ce2706766804551791ad035e0c2", 20_250_000)}
END = int(os.getenv("END_BLOCK", 26_500_000))
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "atoken_balance_transfers.json")
def job(p, a, s, e):
    logs = rpc.get_logs(a, [[BT]], s, e, step=10_000)
    return p, [[int(l["blockNumber"], 16), l["transactionHash"], "0x" + l["topics"][1][-40:], "0x" + l["topics"][2][-40:],
                int(l["data"][2:66], 16) / 1e18, int(l["data"][66:130], 16) / 1e27] for l in logs]
if __name__ == "__main__":
    res = {p: [] for p in ATOK}
    jobs = [(p, a, s0, min(s0 + 199_999, END)) for p, (a, s) in ATOK.items() for s0 in range(s, END + 1, 200_000)]
    with cf.ThreadPoolExecutor(8) as ex:
        for p, rows in ex.map(lambda j: job(*j), jobs):
            res[p].extend(rows)
    for p in res:
        res[p].sort(); print(p, len(res[p]))
    json.dump(res, open(OUT, "w"))
