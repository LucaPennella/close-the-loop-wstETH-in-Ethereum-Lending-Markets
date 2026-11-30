# data/

Complete data trail of the paper. Large tables are directories of zstd parquet parts (≤20 MB each);
`pandas.read_parquet("<dir>")` reads them as one table. See the table in the top-level README.

* `raw/` — what came from the chain (archived RPC logs, snapshots, daily state, oracle feed, rate models, collection logs)
* `processed/` — decoded and merged tables plus every JSON/CSV summary used by the paper

`analysis/40_positions.py` reads the snapshots directly from `raw/snapshots.zip`; no unpacking needed.

`SHA256SUMS` holds the checksum of every file here; check with `shasum -a 256 -c data/SHA256SUMS` from the project root.
