# Closing the Loop: Measuring Leveraged Liquid Staking on Ethereum

Code and data for the paper. We measure recursive leverage ("looping") of Lido wstETH against WETH on three
Aave V3 deployments: Aave V3 Core, Aave V3 Lido and Spark (SparkLend). Positions are rebuilt from archive-node state,
Pool events and transaction receipts between December 2020 and 26 November 2026.

Everything after data collection runs offline from the files in this repository. Collecting the data again needs an
Ethereum archive node.

## Layout

```
analysis/     main pipeline (collection, decoding, positions, custody, risk, figures, numbers)
validation/   transaction-level checks of the loop classification, plus the remaining figures
  scripts/    v01 ... v15
  data/       their inputs and outputs; reads.zip and receipts.zip hold the cached archive reads
data/
  raw/        what came from the chain: logs, snapshots, daily state, oracle feed, rate models, cached reads
  processed/  decoded tables and every summary the paper draws on
output/       generated LaTeX macros (numbers.tex, review_numbers.tex), holders_table.tex and figures/
docs/         technical_appendix.md: contract addresses, event filters, on-chain queries, checks, derivations
run.py        runs the stages below in order
```

Script names start with a number that gives their place in the pipeline: `0x` collect from the chain, `1x` decode
and build tables, `2x` launch-day case study, `3x` figures, `4x`-`5x` analyses and the macro file.

## Setup

Python 3.10 or later (tested with 3.13).

```bash
pip install -r requirements.txt
```

`latexmk` is not needed; the outputs are LaTeX snippets and PDF figures.

## Reproducing the results

```bash
python run.py                # analysis + validation, offline
python run.py all            # also rebuilds data/processed from the raw archive first
```

The stages can also be run one at a time:

| Stage | What it does | Network |
|---|---|---|
| `python run.py data` | collects everything from an archive node; resumable and skips what is on disk | archive node |
| `python run.py build` | decodes `data/raw` into `data/processed` (events, merged transfer history) | none |
| `python run.py analysis` | positions, custody, risk and rate analyses; figures; `output/numbers.tex`, `output/holders_table.tex` | none |
| `python run.py validation` | enabled collateral, shock sensitivity, net matching, receipts, account checks; three figures; `output/review_numbers.tex` | none (uses the caches) |

For the `data` stage, set `ETH_RPC_URLS` to one or more comma-separated archive endpoints. Without it the client in
`analysis/rpc.py` rotates over free public endpoints, which works but is slow. Rebuilding the 2020-2024 part of the
transfer history from scratch also uses the public dataset released with Kraner et al., *Money in Motion* (AFT 2025):
clone it into `ext/money-in-motion-lsts` or set `AFT_REPO`. A consolidated copy is already in
`data/processed/wsteth_transfers_aft.parquet`, so this is only needed to redo that step.

Steps that read on-chain state keep their results in a cache (`data/raw/holder_probe.json`,
`data/raw/market_resolution.json`, `data/raw/launch_day_raw.json`, `data/raw/debt_by_reserve.json`,
`validation/data/reads.zip`, `validation/data/receipts.zip`, `validation/data/address_probe.json`), so the offline run
never calls the network. Delete a cache to query the chain again.

## Where each result comes from

Numbering follows the ICBC submission. Details that the paper leaves out for space (contract addresses, event filters,
on-chain queries, accounting checks, attribution rules, derivations and extra stress scenarios) are in
[`docs/technical_appendix.md`](docs/technical_appendix.md).

| In the paper | Produced by | Output |
|---|---|---|
| Fig. 3, stock of wstETH and leverage | `analysis/31_figs_positions.py` | `output/figures/fig_composition_leverage.pdf` |
| Fig. 4, shock sensitivity and leverage, 26 Nov 2026 | `validation/scripts/v14_figs_risk_april.py` | `output/figures/fig_icbc_final_risk.pdf` |
| Fig. 5, April 2026 funding and positions | `validation/scripts/v14_figs_risk_april.py` | `output/figures/fig_icbc_april.pdf` |
| Fig. 6, construction and transfer activity | `validation/scripts/v13_fig_mechanics.py` | `output/figures/fig_mechanics.pdf` |
| Table I, e-mode parameters and opening leverage | `analysis/09_collect_risk_params.py` | `data/raw/emode_params.json` |
| Table II, coverage by market | `v01_headline_numbers.py`, `v03_enabled_collateral.py` | `validation/data/headline_numbers.json` (`table1`), `enabled_collateral.json` |
| Table III, accounting and collateral-flag checks | `v03_enabled_collateral.py`, `v04_shock_sensitivity.py`, `v15_numbers.py` | `enabled_collateral.json`, macros in `output/review_numbers.tex` |
| Table IV, loop-compatible accounts | `v03_enabled_collateral.py`, `v01_headline_numbers.py` | `enabled_collateral.json` (`final_2026-11-26`), `headline_numbers.json` (`table2`) |
| Table V, classified wstETH by transaction evidence | `v12_account_validation.py` | `validation/data/account_validation.csv`, `.json` |
| Table VI, transaction evidence by account-market pair | `v12_account_validation.py` | `validation/data/account_validation.csv`, `.json` |
| Table VII, matched flows and funding paths | `v01_headline_numbers.py`, `v08_net_matching.py`, `v10_funding_path_estimates.py` | `headline_numbers.json` (`table3_match`), `net_matching.json`, `funding_path_estimates.json` |
| Table VIII, additional matched-flow measures | `v08_net_matching.py` | `net_matching.json`, macros in `output/review_numbers.tex` |
| Table IX, oracle-price shock sensitivity | `v04_shock_sensitivity.py` | `validation/data/exact_shock.json` |
| Table X, April 2026 balance decomposition | `v03_enabled_collateral.py`, `v01_headline_numbers.py` | `validation/data/reclassified_accounts.csv` |
| Contract addresses and event filters | `analysis/15_resolve_markets.py`, `01_collect_lending_events.py`, `07_collect_atoken_transfers.py` | `data/raw/market_resolution.json`, `data/raw/lending_logs_raw.parquet` |
| Validation numbers in the text (macros `\r...`) | `validation/scripts/v15_numbers.py` | `output/review_numbers.tex` |
| Other numbers in the text | `analysis/50_make_numbers.py`, `v01_headline_numbers.py` | `output/numbers.tex` (macros `\n...`), `headline_numbers.json` |
| Custody universe | `analysis/14_holder_universe.py`, `labels.py`, `54_holder_table.py` | `data/processed/holder_universe.csv`, `output/holders_table.tex` |
| Historical market discounts (Section V-C; `docs/`, section 13) | `analysis/52_oracle_counterfactual.py` | `data/processed/oracle_counterfactual.json` |
| Launch-day case (Section V-B; `docs/`, section 14) | `analysis/20_case_study_launch_day.py` | `data/processed/case_launch_day_*.csv`, `.json` |

Figures 1 and 2 are diagrams drawn in TikZ. The analysis stage also writes figures that are not in this version of the
paper (`fig_custody`, `fig_carry_event`, `fig_rate_design`, `fig_risk`).

## How the addresses are chosen

Three nested sets, each defined by a rule; no address is picked by hand.

1. **Market contracts** (`analysis/15_resolve_markets.py`). We start from the three Pool addresses in the official
   registries (Aave address book for Core and Lido, Spark documentation for SparkLend). Each Pool gives, through
   `getReserveData`, the wstETH aToken (aEthwstETH, spwstETH, aEthLidowstETH) and the WETH variable-debt token; the
   addresses provider gives the oracle. The reverse links are checked on-chain (`provider.getPool()`, `aToken.POOL()`,
   `aToken.UNDERLYING_ASSET_ADDRESS()`). The aTokens hold the wstETH and are what holder rankings show; the Pools emit
   the events and answer `getUserAccountData`. Result: `data/raw/market_resolution.json`.
2. **Custody universe** (`analysis/14_holder_universe.py`, labels in `analysis/labels.py`). Every address that held at
   least 1% of circulating wstETH at any month end from December 2021 (the first month with more than 100k wstETH in
   circulation): 79 of the 80,117 addresses that ever held wstETH, covering 73-85% of supply. Labels come from public
   Etherscan name tags and are checked against on-chain getters (`data/raw/holder_probe.json`).
3. **Accounts** (`analysis/08_collect_position_snapshots.py`). Every `onBehalfOf` of a wstETH `Supply` event on the three
   Pools: 16,554 account-venue pairs. At each snapshot we read the accounts with a positive net balance from events,
   including recipients of aToken transfers. Snapshot sums match the aToken `totalSupply` at every venue and date, so
   the panel is a census of the positions rather than a sample.
   `analysis/53_sample_robustness.py` reports the funnel and the sensitivity to the classification thresholds.

An account-venue pair is classified as an ETH-carry loop when it has debt, at least half of its enabled collateral
(by value) is wstETH and at least half of its debt is WETH (`validation/scripts/v03_enabled_collateral.py`, column
`cls_enabled`).

## Data

Transfers cover blocks 11,888,810 (December 2020) to 26,499,998 (26 November 2026); lending events run from January
2023 to the same block. Position snapshots are taken at the first block of each month and on event dates (Shapella,
August 2024, April 2025, and eight dates between 18 April and 20 May 2026), 144 venue-dates in all.

Large tables are stored as directories of zstd parquet parts of at most 20 MB; `pandas.read_parquet("<dir>")` reads
each directory as one table.

| Path | Content |
|---|---|
| `data/raw/wsteth_transfer_rpc_raw.parquet/` | wstETH Transfer logs we collected, with log index and exact uint256 values |
| `data/raw/lending_logs_raw.parquet/` | raw logs of the three Pools (topics and data as hex), one row per log |
| `data/raw/snapshots.zip` | the 144 position snapshots, one JSON file per venue and date |
| `data/raw/daily_state.jsonl` | daily state at 00:00 UTC: exchange rate, pool totals, rates, Sky vaults, custodian balances |
| `data/raw/steth_eth_feed_daily.json` | daily Chainlink stETH/ETH price |
| `data/raw/weth_rate_models.json` | WETH interest-rate parameters per venue |
| `data/raw/emode_params.json`, `atoken_balance_transfers.json` | e-mode parameters; aToken BalanceTransfer events |
| `data/raw/debt_by_reserve.json` | per-reserve debt of levered accounts on two dates |
| `data/processed/wsteth_transfers.parquet/` | merged transfer history, 4.8M rows |
| `data/processed/events_*.parquet` | decoded Pool events per venue |
| `data/processed/positions.parquet` | account-level panel built from the snapshots |
| `data/processed/*.json`, `*.csv` | summaries used in the text and figures |
| `validation/data/positions_enabled.parquet` | the panel with collateral flags and the final classification |
| `validation/data/reads.zip`, `receipts.zip` | `getUserConfiguration` and e-mode reads at every snapshot block; 639 transaction receipts |

`SHA256SUMS` lists every tracked data file. Check it from the repository root with

```bash
shasum -a 256 -c SHA256SUMS
```

## Checks built into the pipeline

- Balances rebuilt from transfers reproduce wstETH `totalSupply` at the last block, with no negative balance.
- The AFT 2025 transfer data match our own collection record for record where they overlap.
- Summed aToken balances match each aToken's `totalSupply` at every snapshot (largest gap 0.009%).
- Per-reserve debt reconciles with `getUserAccountData` totals.
- Reported health factors satisfy HF x debt = collateral x weighted threshold for every levered observation.
- Collateral flags read at all 144 snapshot blocks: no classified observation relies on wstETH that is not enabled.

## Notes

The offline run takes a few minutes and regenerates the committed outputs: the macro files and the JSON and CSV
summaries come out identical, parquet tables match value for value, and the figures render identically. Randomised steps use fixed seeds (v09, v10,
v12). The archived raw parquet replaces the per-range JSON files written during collection, which are not included;
the decoding scripts fall back to it automatically.
