#!/usr/bin/env python3
"""One made-up thing of the practice flat: a real small program with its own address. It asks the door for the way to a name,
goes there and leaves a letter of random bytes. It knows nothing of house rules; it only finds that no way leads there.

    python3 practice/thing.py <own address> <door> <question port> <letter port> <port outside>

It is told on its input what to do, a line of JSON each time, and says on its output how that went."""

import json
import os
import secrets
import socket
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from housemates import names  # noqa: E402

own, door, question_port, letter_port, outside = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:6])
NOISE = os.urandom(1 << 20)  # what is in a sealed letter looks like noise


def way(name):
    question = names.ask(name, secrets.randbelow(65536))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
        line.bind((own, 0))
        line.settimeout(5)
        line.sendto(question, (door, question_port))
        while True:
            data = line.recv(4096)
            if data[:2] == question[:2]:
                found = names.read(data)[2]
                return found[0] if found and found[0] != "0.0.0.0" else None


def letter(address, up, down, through_door):
    target = (door, letter_port) if through_door else (address, outside)
    with socket.create_connection(target, timeout=20, source_address=(own, 0)) as line:
        line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # else every small letter waits 40 ms
        if through_door:
            line.sendall(b"\5\1\0" + b"\5\1\0\1" + socket.inet_aton(address) + struct.pack("!H", outside))
            answer = b""
            while len(answer) < 12:
                piece = line.recv(12 - len(answer))
                if not piece:
                    return False
                answer += piece
            if answer[3]:
                return False
        line.sendall(struct.pack("!II", up, down))
        for start in range(0, up, len(NOISE)):
            line.sendall(NOISE[:min(len(NOISE), up - start)])
        got = 0
        while got <= down:
            piece = line.recv(1 << 18)
            if not piece:
                return False
            got += len(piece)
        return True


for wish in sys.stdin:
    wish = json.loads(wish)
    try:
        address = way(wish["to"]) or wish.get("by_heart")
        arrived = bool(address) and letter(address, wish["up"], wish["down"], wish["through_door"])
    except (OSError, names.Garbled):
        arrived = False
    print(json.dumps({"arrived": arrived}), flush=True)
