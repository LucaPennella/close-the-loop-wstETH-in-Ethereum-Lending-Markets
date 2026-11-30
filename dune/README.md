# Dune queries

Equivalent SQL for the main collection steps, so co-authors can refresh or extend the data on Dune without running an archive RPC.
The canonical pipeline is the Python one in `../analysis/` (it also produces the position snapshots, which Dune cannot reproduce because they need historical `eth_call`s).

| File | Mirrors |
|---|---|
| `01_wsteth_transfers_incremental.sql` | `analysis/04_collect_wsteth_transfers.py` |
| `02_aave_spark_wsteth_loops_events.sql` | `analysis/01_collect_lending_events.py` (SW + BR queries) |
| `03_atomic_loop_share.sql` | `analysis/42_mechanics.py` (atomic share, Aave V3 Core) |

The Spellbook column names in `03_...` must be checked against the current schema before running.
