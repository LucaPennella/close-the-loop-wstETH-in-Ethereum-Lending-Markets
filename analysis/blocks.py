import os, json, bisect, datetime as dt
_P = os.path.join(os.path.dirname(__file__), "..", "data", "processed", "block_index.json")
_I = json.load(open(_P))
B, TS = _I["block"], _I["ts"]
def ts_of(block):
    i = min(max(bisect.bisect_right(B, block) - 1, 0), len(B) - 2)
    return TS[i] + (TS[i+1] - TS[i]) * (block - B[i]) / (B[i+1] - B[i])
def block_of(ts):
    i = min(max(bisect.bisect_right(TS, ts) - 1, 0), len(TS) - 2)
    return int(B[i] + (B[i+1] - B[i]) * (ts - TS[i]) / (TS[i+1] - TS[i]))
def block_of_date(d):
    return block_of(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
def date_of(block):
    return dt.datetime.fromtimestamp(ts_of(block), dt.timezone.utc)
