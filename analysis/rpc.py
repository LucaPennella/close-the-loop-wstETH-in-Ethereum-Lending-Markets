"""Minimal resilient Ethereum JSON-RPC client (public endpoints, archive getLogs/eth_call).

Endpoints are tried in rotation; ranges are split adaptively on errors/timeouts.
Set ETH_RPC_URLS (comma-separated) to use your own archive node instead.
"""
import os, time, json, random, threading
import requests

DEFAULT_URLS = [
    "https://rpc.mevblocker.io",
    "https://gateway.tenderly.co/public/mainnet",
    "https://mainnet.gateway.tenderly.co",
]
URLS = [u for u in os.getenv("ETH_RPC_URLS", ",".join(DEFAULT_URLS)).split(",") if u]
_session = threading.local()


def _sess():
    if not hasattr(_session, "s"):
        _session.s = requests.Session()
    return _session.s


class RPCError(Exception):
    pass


def call(method, params, timeout=60, tries=8, urls=None):
    urls = urls or URLS
    last = None
    for k in range(tries):
        # prefer the first endpoint; fall back to the others on retries
        u = urls[0] if k < 2 else urls[(k - 1) % len(urls)]
        try:
            r = _sess().post(u, json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1}, timeout=timeout)
            if r.status_code == 429:
                time.sleep(1.5 * (k + 1)); last = "429"; continue
            j = r.json()
            if "result" in j:
                return j["result"]
            last = j.get("error")
            msg = json.dumps(last).lower()
            if any(s in msg for s in ["range", "too many", "limit", "exceed", "10000", "timeout", "size"]):
                raise RPCError(msg)
        except RPCError:
            raise
        except Exception as e:  # network / decode
            last = repr(e)
        time.sleep(0.5 * (k + 1))
    raise RPCError(f"{method} failed: {last}")


def get_logs(address, topics, frm, to, step=10000, min_step=1, verbose=False):
    """Fetch logs in [frm, to] with adaptive range splitting."""
    out, cur, s = [], frm, step
    while cur <= to:
        end = min(cur + s - 1, to)
        try:
            res = call("eth_getLogs", [{"address": address, "fromBlock": hex(cur), "toBlock": hex(end), "topics": topics}], timeout=90, tries=4)
            out.extend(res)
            if verbose:
                print(f"  {cur}-{end}: {len(res)} (step {s})", flush=True)
            cur = end + 1
            if len(res) < 2000 and s < step:
                s = min(step, s * 2)
        except RPCError as e:
            if s <= min_step:
                raise
            s = max(min_step, s // 4)
    return out


def eth_call(to, data, block="latest", gas=None):
    tx = {"to": to, "data": data}
    if gas:
        tx["gas"] = hex(gas)
    return call("eth_call", [tx, hex(block) if isinstance(block, int) else block])


def block_ts(b):
    r = call("eth_getBlockByNumber", [hex(b), False])
    return int(r["timestamp"], 16)
