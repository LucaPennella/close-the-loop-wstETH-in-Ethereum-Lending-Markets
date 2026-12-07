"""Volume-weighted funding-path shares of all net construction, estimated from the v09 sample.

The top-30 stratum enters as is; each random stratum is scaled to the volume of its rho bucket. The 95% intervals
come from 2,000 bootstrap resamples within strata (seed 3).
"""
import os, json, numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
O = f"{ROOT}/validation/data"
S = pd.read_csv(f"{O}/funding_path_sample.csv")
LAB = ["E3_recursion", "loop_migration", "alternative_use", "inconclusive"]
rng = np.random.default_rng(3)
out = {}
for pool in ["aave_core", "spark", "aave_lido"]:
    c = pd.read_parquet(f"{O}/net_construction_{pool}.parquet")
    top = c.nlargest(30, "dC"); rest = c.drop(top.index)
    rest = rest.assign(bucket=pd.cut(rest.rho, [-np.inf, 0.5, 0.9, np.inf], right=False, labels=["rho<0.5", "0.5-0.9", ">=0.9"]).astype(str))
    V = c.dC.sum(); Vb = rest.groupby("bucket").dC.sum()
    s = S[S.pool == pool]
    t = s[s.stratum == "top30"]
    def est(samples):
        num = {l: t.dC[t.label == l].sum() for l in LAB}
        for b, g in samples.items():
            if g.dC.sum() <= 0:
                continue
            for l in LAB:
                num[l] += Vb.get(b, 0) * g.dC[g.label == l].sum() / g.dC.sum()
        return {l: num[l] / V for l in LAB}
    smp = {b: s[s.stratum == f"random_{b}"] for b in Vb.index}
    point = est(smp)
    boots = []
    for _ in range(2000):
        boots.append(est({b: g.sample(len(g), replace=True, random_state=int(rng.integers(1e9))) for b, g in smp.items()}))
    B = pd.DataFrame(boots)
    out[pool] = {"net_construction_volume": float(V), "top30_share_of_volume": float(top.dC.sum() / V),
                 "sampled_groups": int(len(s)), "sampled_volume_share": float(s.dC.sum() / V),
                 "estimate": point, "ci95": {l: [float(B[l].quantile(0.025)), float(B[l].quantile(0.975))] for l in LAB}}
json.dump(out, open(f"{O}/funding_path_estimates.json", "w"), indent=1)
for p, r in out.items():
    print(p, round(r["top30_share_of_volume"], 3), round(r["sampled_volume_share"], 3), {k: (round(v, 3), [round(x, 3) for x in r["ci95"][k]]) for k, v in r["estimate"].items()})
