# data/

`raw/` holds what came from the chain (archived RPC logs, position snapshots, daily state, oracle feed, rate models
and the cached on-chain reads). `processed/` holds the decoded and merged tables and the summaries the paper uses.

Large tables are directories of zstd parquet parts of at most 20 MB; `pandas.read_parquet("<dir>")` reads a directory
as one table. `analysis/40_positions.py` reads the snapshots straight from `raw/snapshots.zip`.

The table of files is in the top-level README, and `../SHA256SUMS` lists their checksums.
