"""Run the pipeline from the repository root:  python run.py [stage ...]

  data        collect everything again from an Ethereum archive node (slow; set ETH_RPC_URLS)
  build       decode the archived raw logs and transfers into data/processed (offline)
  analysis    tables, summaries, figures and output/numbers.tex (offline)
  validation  transaction-level checks, the remaining figures and output/review_numbers.tex
              (offline: archive reads and receipts are cached in validation/data/*.zip)

Without arguments the script runs analysis and validation; "all" runs build, analysis and validation.
"""
import os, sys, subprocess, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
STEPS = {
    "data": ["02_block_index", "03_load_transfers", "04_collect_wsteth_transfers", "01_collect_lending_events",
             "05_collect_daily_state", "07_collect_atoken_transfers", "09_collect_risk_params", "10_parse_lending_events",
             "08_collect_position_snapshots", "11_build_transfers", "48_collect_steth_feed", "49_collect_rate_models",
             "13_export_raw_trail"],
    "build": ["10_parse_lending_events", "11_build_transfers"],
    "analysis": ["15_resolve_markets", "14_holder_universe", "12_custody", "20_case_study_launch_day", "41_daily_metrics",
                 "40_positions", "42_mechanics", "43_risk", "44_debt_composition", "45_event_rseth", "46_validation",
                 "47_robustness_turnover", "53_sample_robustness", "51_rate_design", "52_oracle_counterfactual",
                 "30_fig_custody", "31_figs_positions", "32_fig_carry_event", "34_fig_rate_design", "54_holder_table",
                 "50_make_numbers"],
    # v11 is a helper imported by v12
    "validation": ["v01_headline_numbers", "v02_collect_flags_and_params", "v03_enabled_collateral", "v04_shock_sensitivity",
                   "v05_wsteth_origins", "v06_probe_addresses", "v07_atomic_evidence", "v08_net_matching", "v09_funding_path",
                   "v10_funding_path_estimates", "v12_account_validation", "v13_fig_mechanics", "v14_figs_risk_april",
                   "v15_numbers"],
}


def unpack_caches():
    d = os.path.join(ROOT, "validation", "data")
    for name in ["reads", "receipts"]:
        if not os.path.isdir(os.path.join(d, name)):
            zipfile.ZipFile(os.path.join(d, f"{name}.zip")).extractall(d)


def run(stage):
    if stage == "validation":
        unpack_caches()
        folder = os.path.join(ROOT, "validation", "scripts")
    else:
        folder = os.path.join(ROOT, "analysis")
    for step in STEPS[stage]:
        print(f"== {stage}: {step}", flush=True)
        subprocess.run([sys.executable, os.path.join(folder, f"{step}.py")], check=True, cwd=ROOT)


if __name__ == "__main__":
    args = sys.argv[1:]
    stages = ["build", "analysis", "validation"] if args == ["all"] else (args or ["analysis", "validation"])
    for st in stages:
        if st not in STEPS:
            sys.exit(f"unknown stage {st!r}; choose from {', '.join(STEPS)} or all")
        run(st)
