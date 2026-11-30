"""Partitioned parquet I/O: large tables are stored as a directory of <=~20 MB zstd parts,
readable with pandas.read_parquet(<dir>) exactly like a single file."""
import os, shutil, math
import pandas as pd

def write_parts(df, path, target_mb=18, sample_rows=200_000):
    tmp = path + ".tmp_parts"
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    # estimate bytes/row from a sample, then choose rows per part
    s = df.iloc[:min(len(df), sample_rows)]
    probe = os.path.join(tmp, "_probe.parquet"); s.to_parquet(probe, compression="zstd", compression_level=15, index=False)
    bpr = os.path.getsize(probe) / max(1, len(s)); os.remove(probe)
    rows = max(10_000, int(target_mb * 1e6 / max(bpr, 1e-9)))
    for i in range(math.ceil(len(df) / rows)):
        df.iloc[i * rows:(i + 1) * rows].to_parquet(os.path.join(tmp, f"part-{i:03d}.parquet"), compression="zstd", compression_level=15, index=False)
    if os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.exists(path):
        os.remove(path)
    os.replace(tmp, path)
    return sorted(os.listdir(path))
