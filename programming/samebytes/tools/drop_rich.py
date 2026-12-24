"""Leaves out of the list what holds more than a little ether, so that nobody is led to a full safe.

drop_rich.py list.txt NODE > new-list.txt     asks a node, a thousand addresses at a time
"""

import json
import sys
import time
import urllib.request

LOOK = "0xcA11bde05977b3631167028862bE2a173976CA11"    # Multicall3, a public reading aid on the chain
MOST = 10 ** 17                                         # 0.1 ether


def word(n):
    return f"{n:064x}"


def balances(node, addresses):
    """Calls aggregate3((target, may fail, getEthBalance(address))[]) without sending anything."""
    n = len(addresses)
    calls = [word(int(LOOK, 16)) + word(1) + word(96) + word(36) + "4d2301cc" + word(int(a, 16)) + "0" * 56
             for a in addresses]
    size = len(calls[0]) // 2
    data = "0x82ad56cb" + word(32) + word(n) + "".join(word(32 * n + i * size) for i in range(n)) + "".join(calls)
    body = {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": LOOK, "data": data}, "latest"]}
    r = urllib.request.Request(node, json.dumps(body).encode(),
                               {"Content-Type": "application/json", "User-Agent": "samebytes"})
    answer = json.load(urllib.request.urlopen(r, timeout=60))
    if "result" not in answer:
        raise SystemExit(f"the node says: {answer}")
    raw = bytes.fromhex(answer["result"][2:])[64:]
    out = []
    for i in range(n):
        at = int.from_bytes(raw[32 * i:32 * i + 32], "big")
        out.append(int.from_bytes(raw[at + 96:at + 128], "big"))
    return out


def main(path, node):
    lines, dropped = open(path).read().splitlines(), 0
    for i in range(0, len(lines), 1000):
        part = lines[i:i + 1000]
        for line, has in zip(part, balances(node, [x[:42] for x in part])):
            if has > MOST:
                dropped += 1
            else:
                print(line)
        time.sleep(0.4)
    print(f"{dropped} left out", file=sys.stderr)


main(*sys.argv[1:])
