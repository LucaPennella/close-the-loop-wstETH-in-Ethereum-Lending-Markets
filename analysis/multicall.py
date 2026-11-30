"""Multicall3 helper for archive state snapshots."""
from eth_abi import encode, decode
import rpc
MC3 = "0xcA11bde05977b3631167028862bE2a173976CA11"  # deployed at block 14,353,601
SEL_AGG3 = bytes.fromhex("82ad56cb")

def aggregate(calls, block, gas=None):
    """calls: list of (target, calldata_bytes). Returns list of (ok, bytes)."""
    data = SEL_AGG3 + encode(["(address,bool,bytes)[]"], [[(t, True, c) for t, c in calls]])
    r = rpc.eth_call(MC3, "0x" + data.hex(), block, gas=gas)
    return decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]

def chunked(calls, block, size=150):
    out = []
    for i in range(0, len(calls), size):
        out.extend(aggregate(calls[i:i + size], block))
    return out

def sel(sig):
    from eth_utils import keccak
    return keccak(text=sig)[:4]

def addr_arg(a):
    return encode(["address"], [a])
