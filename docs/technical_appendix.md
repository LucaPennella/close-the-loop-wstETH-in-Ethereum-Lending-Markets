# Technical appendix

This document collects the technical details that the paper leaves out for space: contract addresses, event filters,
the on-chain queries behind each snapshot, the accounting checks, the attribution and sampling rules, the derivations
of the risk models and the additional stress scenarios. Every number below is produced by the scripts named in each
section and can be regenerated with `python run.py` (see the top-level `README.md`).

Contents

1. [Market contracts](#1-market-contracts)
2. [Event collection and filters](#2-event-collection-and-filters)
3. [Historical state queries and snapshot dates](#3-historical-state-queries-and-snapshot-dates)
4. [Account reconstruction](#4-account-reconstruction)
5. [Accounting and collateral-flag checks](#5-accounting-and-collateral-flag-checks)
6. [Classification thresholds and leverage](#6-classification-thresholds-and-leverage)
7. [Transaction attribution](#7-transaction-attribution)
8. [Funding-path sampling and estimation](#8-funding-path-sampling-and-estimation)
9. [Iterative construction across transactions](#9-iterative-construction-across-transactions)
10. [Balance-sheet validation](#10-balance-sheet-validation)
11. [Risk models](#11-risk-models)
12. [April 2026 balance decomposition](#12-april-2026-balance-decomposition)
13. [Historical market-discount scenarios](#13-historical-market-discount-scenarios)
14. [Aave V3 Core launch day](#14-aave-v3-core-launch-day)

---

## 1. Market contracts

Script: `analysis/15_resolve_markets.py`. Output: `data/raw/market_resolution.json`.

We start from the three Pool addresses in the official registries (Aave address book for Aave V3 Core and Aave V3 Lido,
Spark documentation for SparkLend). Each Pool gives, through `getReserveData`, the wstETH aToken and the WETH
variable-debt token; the Pool addresses provider gives the price oracle. The reverse links are checked on-chain:
`provider.getPool()` returns the Pool, `aToken.POOL()` returns the Pool and `aToken.UNDERLYING_ASSET_ADDRESS()` returns
wstETH. All three checks pass for all three markets.

| Contract | Aave V3 Core | Spark | Aave V3 Lido |
|---|---|---|---|
| Pool | `0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2` | `0xc13e21b648a5ee794902342038ff3adab66be987` | `0x4e033931ad43597d96d6bcc25c280717730b58b1` |
| Pool addresses provider | `0x2f39d218133afab8f2b819b1066c7e434ad94e9e` | `0x02c3ea4e34c0cbd694d2adfa2c690eecbc1793ee` | `0xcfbf336fe147d643b9cb705648500e101504b16d` |
| Price oracle | `0x54586be62e3c3580375ae3723c145253060ca0c2` | `0x8105f69d9c41644c6a0803fda7d03aa70996cfd9` | `0xe3c061981870c0c7b1f3c4f4bb36b95f1f260be6` |
| wstETH aToken | `0x0b925ed163218f6662a35e0f0371ac234f9e9371` | `0x12b54025c112aa61face2cdb7118740875a566e9` | `0xc035a7cf15375ce2706766804551791ad035e0c2` |
| WETH variable-debt token | `0xea51d7853eefb32b6ee06b1c12e6dcca88be0ffe` | `0x2e7576042566f8d6990e07a1b61ad1efd86ae70d` | `0x91b7d78bf92db564221f6b5aee744d1727d1dd1e` |

The underlying asset of the three aTokens is wstETH, `0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0`. The paper keeps
the names Core and Aave Lido for Aave's main and dedicated markets (the latter was renamed Prime in December 2024).

## 2. Event collection and filters

Scripts: `analysis/01_collect_lending_events.py`, `analysis/04_collect_wsteth_transfers.py`,
`analysis/07_collect_atoken_transfers.py` (collection), `analysis/13_export_raw_trail.py` (archived raw tables).
Outputs: `data/raw/lending_logs_raw.parquet/`, `data/raw/wsteth_transfer_rpc_raw.parquet/`,
`data/raw/atoken_balance_transfers.json`.

Logs are collected with `eth_getLogs` from each contract's deployment to the final observation block. Lending events
come from the Pool contracts; receipt-token transfers come from the corresponding wstETH aToken.

| Event and emitter | Topic 0 prefix | Asset filter |
|---|---|---|
| `Transfer` (wstETH) | `0xddf252ad` | all transfers |
| `Supply` (Pool) | `0x2b627736` | wstETH reserve |
| `Withdraw` (Pool) | `0x3115d144` | wstETH reserve |
| `Borrow` (Pool) | `0xb3d08482` | WETH reserve |
| `Repay` (Pool) | `0xa534c8db` | WETH reserve |
| `LiquidationCall` (Pool) | `0xe413a321` | wstETH collateral |
| `FlashLoan` (Pool) | `0xefefaba5` | wstETH or WETH |
| `UserEModeSet` (Pool) | `0xd728da87` | all categories |
| `BalanceTransfer` (aToken) | `0x4beccb90` | all transfers |

Topic prefixes are the first four bytes of the event-signature hash.

The wstETH transfer history extends the public dataset released with Kraner et al., *Money in Motion* (AFT 2025), by
recovering missing data shards and extending coverage through 26 November 2026. It covers blocks 11,888,810 to
26,499,998 and contains 4,818,639 wstETH `Transfer` events, including mints and burns. Where the two sources overlap,
they match record for record. In total the analysis uses 521,897 selected Pool events and 25,414 receipt-token
transfers.

## 3. Historical state queries and snapshot dates

Scripts: `analysis/02_block_index.py`, `analysis/08_collect_position_snapshots.py`, `analysis/09_collect_risk_params.py`,
`validation/scripts/v02_collect_flags_and_params.py`. Outputs: `data/raw/snapshots.zip`, `validation/data/reads.zip`.

Snapshot blocks correspond to 00:00 UTC on each observation date and are found with an interpolated block-timestamp
index. The selected blocks lie within 17 minutes of midnight, with a median offset of 13 seconds before midnight.

Snapshot dates:

- the first block of every month in each market's observation window (Aave V3 Core from February 2023, Spark from
  June 2023, Aave V3 Lido from October 2024);
- 12 April 2023 (Shapella), 5 August 2024 and 7 April 2025;
- 18, 19, 20, 22 and 25 April 2026, and 10 and 20 May 2026 (the April 2026 funding shock);
- 26 November 2026, the final observation date.

This gives 57, 52 and 35 snapshots for Core, Spark and Aave Lido, 144 market-dates and 153,982 account observations.

All historical state is read with `eth_call` on an archive node at the snapshot block. Account queries are batched
with Multicall3, so every quantity in a snapshot refers to the same block. For each candidate account we read:

- enabled collateral value, total debt, weighted liquidation threshold, loan-to-value ratio and health factor through
  `getUserAccountData`;
- the collateral configuration bitmap through `getUserConfiguration`;
- wstETH aToken and WETH variable-debt balances through `balanceOf`;
- the account's e-mode category through `getUserEMode`.

Reserve and e-mode liquidation parameters come from `getReserveData` and the e-mode getters; prices come from
`getAssetPrice` on the oracle.

## 4. Account reconstruction

Scripts: `analysis/11_build_transfers.py`, `analysis/08_collect_position_snapshots.py`, `analysis/40_positions.py`.

Holder balances are rebuilt from the full transfer history, including mints and burns; the aggregate rebuilt balance
reproduces wstETH `totalSupply` at the last block, with no negative balance.

For each market, candidate accounts come from wstETH `Supply` and `Withdraw` events, liquidations with wstETH
collateral, and transfers of the wstETH aToken. Net deposits are adjusted for liquidated amounts and for receipt-token
transfers at their recorded index, which captures accounts that receive deposited wstETH without calling the Pool.
At each snapshot block, candidates are the accounts whose reconstructed net wstETH supply exceeds 1e-4 wstETH; their
aToken balances are then read from historical state and accounts with a positive balance are kept. The event-based
step only proposes candidates; the balances used in the paper are the ones read from state.

## 5. Accounting and collateral-flag checks

Scripts: `validation/scripts/v03_enabled_collateral.py` (collateral flags), `validation/scripts/v04_shock_sensitivity.py`
(health-factor identity), `analysis/44_debt_composition.py` (per-reserve debt); the aToken supply check is one of the
pipeline checks listed in the top-level `README.md`. Outputs: `validation/data/enabled_collateral.json`,
`data/raw/debt_by_reserve.json`.

**Accounting consistency.** Across the 144 market-date snapshots, the sum of account-level wstETH aToken balances
matches the aToken supply to within 0.009%. For every account with positive debt, the protocol-reported quantities
satisfy

```
h_i * D_i = C_i * LTbar_i
```

where `C_i` is the oracle value of enabled collateral, `D_i` total debt and `LTbar_i` the reported weighted
liquidation threshold. The identity holds to within 0.016% across all 123,051 levered observations. Per-reserve debt
values also reconcile with the reported total debt on two observation dates. These checks do not establish exhaustive
coverage of small balances or of positions opened and closed between snapshots.

**Collateral flags.** Supplied assets do not necessarily count towards borrowing capacity, and `C_i` includes only
enabled reserves. Using the full deposited balance `W_i` in the collateral share can therefore give a ratio above one.
Capping the ratio,

```
s~_i = min(1, P_w * W_i / C_i)
```

does not separate supplied from enabled assets and can overstate wstETH's contribution even when the uncapped ratio
is below one. We instead read the wstETH collateral flag `f_i` from bit `2k+1` of the `getUserConfiguration` bitmap,
where `k` is the reserve index returned by `getReserveData`, and use

```
s^c_i = P_w * f_i * W_i / C_i        (for C_i > 0)
```

| Check | Result |
|---|---|
| Market-date snapshots | 144 |
| Maximum aToken supply discrepancy | 0.009% |
| Levered observations checked | 123,051 |
| Maximum health-factor discrepancy | 0.016% |
| Observations checked for the collateral flag | 153,982 |
| wstETH supplied but not enabled | 1,093 |
| Share of deposited wstETH | 0.24% |
| Levered observations with the flag off | 134 |
| wstETH held in those observations | 562 |
| Detected by a deposited ratio above one | 2 |
| Classified observations | 16,067 |
| Classified observations with the flag off | 0 |

Counts refer to account-market-date observations, not distinct addresses.

## 6. Classification thresholds and leverage

Scripts: `analysis/53_sample_robustness.py`, `validation/scripts/v03_enabled_collateral.py`,
`validation/scripts/v04_shock_sensitivity.py` (leverage cap). Output: `validation/data/leverage_cap.json`.

The baseline rule requires wstETH to be at least half of enabled collateral and variable WETH debt at least half of
total debt. Raising both requirements to 90% barely changes the classified share of deposited wstETH:

| Snapshot | q = 0.5 | q = 0.9 |
|---|---|---|
| 1 May 2025 | 39.4% | 38.9% |
| 26 November 2026 | 26.3% | 26.0% |

Shares are relative to total wstETH deposited across the three markets. At the final snapshot, pooled wstETH-weighted
mean leverage is 10.0x under both thresholds.

Account leverage is `L_i = C_i / (C_i - D_i)` for accounts with positive equity and refers to the whole lending
account, not only its wstETH/WETH component. The wstETH-weighted mean caps individual leverage at 50x; at the final
snapshot every classified account has positive equity and the maximum leverage is 27.6x, so the cap does not bind.

Core's largest classified account at the final snapshot is a Mellow strETH sub-vault; Spark's is an Instadapp smart
account. Labels come from public Etherscan name tags checked against on-chain getters
(`analysis/labels.py`, `data/raw/holder_probe.json`).

## 7. Transaction attribution

Scripts: `validation/scripts/receipts.py`, `v06_probe_addresses.py`, `v07_atomic_evidence.py`, `v09_funding_path.py`.
Inputs: `validation/data/receipts.zip` (639 receipts), `validation/data/address_probe.json`.

Lending events are grouped by market, transaction hash and beneficiary (`onBehalfOf`). Within each group, wstETH
supplies and withdrawals, and WETH borrows and repayments, are netted:

```
dC = Supply_wstETH - Withdraw_wstETH
dD = Borrow_WETH   - Repay_WETH
rho = dD / (dC * x_t)
```

where `x_t` is the latest daily staking conversion rate (ETH per wstETH). Groups with `dC > 0` and `dD > 0` are
matched net inflow groups; they are candidate construction or refinancing, not necessarily new recursive exposure.

Within each sampled transaction we follow WETH, stETH and wstETH movements. wstETH transfers from the zero address
identify issuance (wrapping or staking). Temporary wstETH flows from flash loans are netted out when the tokens return
to their origin within the transaction. Interacting addresses are characterised with on-chain getters (`token0`,
`coins`, `name`) and contract code size. Routers and account contracts that only receive and forward several tokens
are not, by themselves, evidence of a conversion. The procedure uses observable events and token movements, not full
internal execution traces, so some funding paths cannot be resolved.

Funding-path categories for the net WETH borrow `dD`:

- **Recursive construction**: WETH, or unwrapped ETH, worth at least half of `dD` is converted into stETH or wstETH
  within the transaction, through Lido staking or AMM pools (Balancer, Uniswap v4, Curve), either directly or through a
  flash loan later repaid with the borrowed WETH.
- **Loop migration**: WETH worth at least half of `dD` repays existing debt on another lending market, or for another
  account on the same market, releasing wstETH collateral for the destination position. Observed routes include moves
  between the three studied markets, migrations from Aave V2 and Morpho, and reallocations between accounts on the
  same market.
- **Alternative use**: the borrowed WETH ends with an externally owned account other than the beneficiary, with no
  evidence of conversion.
- **Inconclusive**: none of the above can be established. Inconclusive groups stay in the analysis and are not
  reassigned.

The thresholds identify qualifying funding paths; they do not establish that the whole borrow finances one activity.

## 8. Funding-path sampling and estimation

Scripts: `validation/scripts/v08_net_matching.py`, `v09_funding_path.py`, `v10_funding_path_estimates.py`.
Output: `validation/data/funding_path_estimates.json`.

For each market the sample contains the 30 largest matched net inflow groups and 30 random groups in each funding-ratio
stratum, `[0, 0.5)`, `[0.5, 0.9)` and `[0.9, inf)`: 354 groups in total. Shares weight the strata by volume and
describe matched net inflow volume, not transaction counts or borrowers. Intervals are 95% bootstrap intervals; the
random steps use fixed seeds.

| | Core | Spark | Aave Lido |
|---|---|---|---|
| Recursive construction | 28% (15-45) | 19% (6-36) | 28% (10-44) |
| Loop migration | 59% (41-73) | 63% (50-79) | 65% (50-84) |
| Inconclusive | 13% | 18% | 7% |
| Alternative use | 0% | 0% | 0% |

No sampled group shows alternative use, but the inconclusive groups prevent concluding that such uses are absent in
the population.

## 9. Iterative construction across transactions

Scripts: `analysis/42_mechanics.py` (300-block sessions), `validation/scripts/v01_headline_numbers.py` (other gaps).
Outputs: `data/processed/mechanics_summary.json`, `validation/data/headline_numbers.json`.

After removing matched net inflow groups, each account's remaining lending actions are ordered by block number and log
index. Adjacent deposit-borrow pairs in distinct transactions within the same session are kept, and only sessions with
at least two such pairs count.

| Maximum gap between actions | Core | Spark | Aave Lido |
|---|---|---|---|
| 300 blocks | 1.1% | 2.6% | 5.5% |
| range over 30, 100, 300 and 1,000 blocks | 0.6-1.2% | 1.5-3.0% | 3.0-6.0% |

Values are shares of gross wstETH deposit volume. The event sequence alone does not establish that each borrow funds
the next deposit.

## 10. Balance-sheet validation

Scripts: `validation/scripts/v11_multitx_evidence.py`, `v12_account_validation.py`. Outputs:
`validation/data/account_validation.csv`, `.json`.

Three samples:

- **Large-position census**: the ten largest classified accounts by wstETH on each market on 1 May 2025 (highest
  monthly reading), 18 April 2026 (start of the funding-stress window) and 26 November 2026 (final date): 67 distinct
  account-market pairs, 60 addresses.
- **Random classified sample**: 20 classified accounts per market outside the census at the final snapshot, 60 pairs.
- **Unclassified controls**: up to 20 unclassified accounts with WETH debt per market, 35 pairs.

For each pair we inspect the receipts of its three largest matched net inflows with the rules of Section 7, and scan
its other WETH borrows for multi-transaction recursion: within 7,200 blocks of a WETH borrow, the account receives
wstETH minted or delivered by an AMM and supplies wstETH to the same market, both amounts worth at least half of the
borrow. Labels follow the strongest evidence, in this order: recursion within one transaction, recursion across
transactions, migrated loop, alternative use, inconclusive.

Results: in the random sample 31 of 60 pairs show recursion or migration (51.7%, Wilson 95% interval 39-64%), 28 are
inconclusive and 1 shows alternative use (Wilson interval 0.3-8.9%). Among the 35 controls, 10 show recursive
borrowing, so the composition rule misses some recursive strategies. Inconclusive cases commonly involve WETH borrowed
into the beneficiary's own account. Core's largest classified account, a Mellow strETH sub-vault, migrated its position
from another Mellow strETH sub-vault on Spark.

Evidence for an account does not establish the recursive origin of its whole balance, and inconclusive evidence is not
a classification error, so the validation does not provide a ground truth for precision, recall or misclassification
bounds.

## 11. Risk models

Scripts: `analysis/43_risk.py`, `validation/scripts/v04_shock_sensitivity.py`. Outputs:
`validation/data/exact_shock.json`, `data/raw/emode_params.json`.

**Opening leverage.** A borrower with equity `E` who borrows a fraction `lambda` of each new deposit and reinvests it,
with constant prices, fixed parameters and no costs, holds after `n` rounds

```
C_n = E * (1 - lambda^(n+1)) / (1 - lambda)
D_n = C_n - E
L_n = C_n / (C_n - D_n) = (1 - lambda^(n+1)) / (1 - lambda)  ->  1 / (1 - lambda)
```

The limit describes the construction of a new pure loop. It is not a bound on outstanding leverage, which can change
with interest accrual, relative price moves or parameter changes. On Aave Lido the 95% opening LTV implies 20x, while
the wstETH-weighted 90th percentile of observed leverage is 27.5x at the final snapshot.

**Oracle-price shocks.** With enabled collateral `C_ij`, effective thresholds `LT_ij` and debt `D_i`,

```
h_i     = sum_j C_ij * LT_ij / D_i
LTbar_i = sum_j C_ij * LT_ij / C_i
```

A relative decline `delta` of the wstETH oracle price, holding balances, debt values, other prices and thresholds fixed,
gives

```
h'_i    = (C_i * LTbar_i - delta * P_w * f_i * W_i * LT_wi) / D_i = h_i * (1 - omega_i * delta)
omega_i = P_w * f_i * W_i * LT_wi / (C_i * LTbar_i)
delta*_i = (1 - 1/h_i) / omega_i
```

`LT_wi` is the e-mode threshold when the account's category includes wstETH as collateral, and the reserve threshold
otherwise. If `delta*_i > 1`, the account never reaches the boundary from a wstETH price decline alone. For a pure loop
opened at the maximum LTV, `omega_i = 1`, `h_0 = LT_w / lambda` and `delta* = 1 - lambda / LT_w`; for example 95% LTV
and a 96.5% threshold give about 1.55%.

Checks: applying the account-specific e-mode or reserve threshold to wstETH reproduces the reported weighted threshold
within one basis point for 98.6% of the 60,360 pure-wstETH observations and within ten basis points for all of them.
Among classified observations, `omega_i` exceeds the unweighted share `s^c_i` by more than one percentage point in 3.2%
of cases and is never below it; across four snapshots and five shock sizes the boundary shares under the two weights
agree within 1e-7.

Boundary shares for a set `L` of classified accounts:

```
Q_W(delta) = sum_{i in L} W_i * 1{h'_i <= 1} / sum_{i in L} W_i
Q_A(delta) = sum_{i in L} 1{h'_i <= 1} / |L|
```

Exclusion scenarios drop the largest accounts and recompute the denominators over the retained ones. Reaching the
boundary (`h'_i <= 1`) is distinguished from liquidation eligibility (`h'_i < 1`). The model measures sensitivity to the
protocol oracle, which can follow the staking conversion rate, not necessarily to the market exchange rate.

**Funding-cost shocks.** For a pure loop with continuous growth rates `y` (collateral yield) and `r_b` (borrowing cost),

```
C_i(t) = C_i(0) * exp(y t),   D_i(t) = D_i(0) * exp(r_b t)
h_i(t) = h_i(0) * exp((y - r_b) t)
T_i    = ln h_i(0) / (r_b - y)              (years, for r_b > y)
```

A position reaches the boundary within `tau` years when `h_i(0) <= exp((r_b - y) tau)`. A sustained 20-point spread over
90 days gives `h_i(0) <= exp(0.20 * 90/365) = 1.05055`; at the final Core snapshot accounts holding about 92% of
classified wstETH satisfy it. The exercise excludes repayments, added collateral, changing rates and parameters, and
liquidation feedback; applied to mixed positions it is a pure-loop approximation.

## 12. April 2026 balance decomposition

Scripts: `validation/scripts/v03_enabled_collateral.py`, `validation/scripts/v01_headline_numbers.py`; the wider
April 2026 event analysis is in `analysis/45_event_rseth.py`. Output: `validation/data/reclassified_accounts.csv`.

Between 18 April and 20 May 2026, accounts classified at either date are split into four groups: `K` classified at both
dates; `R` initially classified, still observed but no longer classified; `A` initially classified and absent at the
closing date; `E` classified only at the closing date. With balances `W_i0` and `W_i1`,

```
dW_cls = sum_K (W_i1 - W_i0) + sum_R (W_i1 - W_i0) - sum_R W_i1 - sum_A W_i0 + sum_E W_i1
```

The components reconcile with the observed change at full precision (the rounded values in the paper differ from the
closing balance by one wstETH). Entering or leaving the class need not mean entering or leaving the market, and absence
at closing does not by itself identify a transaction or withdrawal mechanism. The decomposition is an accounting
exercise, not a causal estimate.

## 13. Historical market-discount scenarios

Script: `analysis/52_oracle_counterfactual.py`. Output: `data/processed/oracle_counterfactual.json`.

Market prices of liquid staking tokens can diverge from their staking conversion value without moving the oracle price,
when the oracle follows the conversion rate.

**Forward 30-day discounts.** With `q_t = P_wt / (P_et * x_t)` (oracle valuation normalised by the conversion rate), we
select levered snapshots with `q_t >= 0.9995`, take the lowest stETH/ETH market quote in the following 30 days, revalue
wstETH collateral at that discount and recompute health factors. The largest discount across these windows is about
0.8%, and at most about 9,000 wstETH in levered accounts satisfies the liquidation condition.

**June 2022 discount.** Applying the stETH discount of about 6.5% observed on 19 June 2022 to the portfolios of
26 November 2026:

| Market | Classified wstETH at the boundary |
|---|---|
| Aave V3 Core | 93% |
| Spark | 77% |
| Aave V3 Lido | 99% |

Across all levered accounts, including unclassified ones, about 463,000 wstETH satisfies the liquidation condition.

Both exercises are counterfactual revaluations of fixed portfolios. They exclude borrower actions, market changes and
liquidation feedback, and they measure collateral held by potentially vulnerable accounts, not realised liquidations,
losses or forecasts.

## 14. Aave V3 Core launch day

Script: `analysis/20_case_study_launch_day.py`. Outputs: `data/processed/case_launch_day_*.csv`, `.json`.

In the first 24 hours of Aave V3 Core, 95 transactions involve wstETH: 66 call the Pool directly, 18 use the
V2-to-V3 migration helper, 8 use automation recipes, 2 use swap adapters and 1 uses a smart-wallet module. All 18
migrations reopen stETH positions as wstETH positions, so activity on a new market partly reflects relocated exposure.
One account alternates wstETH supplies and WETH borrows over 23 minutes, a pattern consistent with iterative
construction across transactions. These are illustrative cases, not a representative sample.
