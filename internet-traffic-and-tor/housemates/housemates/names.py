"""The letters of the name service (DNS, RFC 1035): just enough to read a question, refuse it, and read an answer."""

import ipaddress
import struct

A, CNAME, AAAA = 1, 5, 28
SOON = 60  # seconds; a thing must ask again soon, or a new house rule would come too late


class Garbled(Exception):
    pass


def _name(data, at):
    labels, end, jumps = [], None, 0
    while True:
        if at >= len(data):
            raise Garbled
        size = data[at]
        if size & 0xC0 == 0xC0:
            if at + 1 >= len(data) or jumps > 20:
                raise Garbled
            end, at, jumps = end or at + 2, (size & 0x3F) << 8 | data[at + 1], jumps + 1
        elif size > 63 or at + 1 + size > len(data):
            raise Garbled
        elif size == 0:
            return ".".join(labels).lower(), end or at + 1
        else:
            labels.append(data[at + 1:at + 1 + size].decode("latin-1"))
            at += 1 + size


class Question:
    def __init__(self, data):
        if len(data) < 17 or data[2] & 0xF8 or struct.unpack("!H", data[4:6])[0] != 1:
            raise Garbled
        self.data, self.id = data, data[:2]
        self.name, end = _name(data, 12)
        if end + 4 > len(data):
            raise Garbled
        self.kind = struct.unpack("!H", data[end:end + 2])[0]
        self._asked = data[12:end + 4]

    def answer(self, addresses=(), code=0):
        records = b"".join(b"\xc0\x0c" + struct.pack("!HHIH", self.kind, 1, SOON, len(a)) + a for a in addresses)
        flags = 0x8080 | (self.data[2] & 1) << 8 | code
        return self.id + struct.pack("!HHHHH", flags, 1, len(addresses), 0, 0) + self._asked + records

    def refused(self):
        """"Nowhere" is an answer a thing accepts; a rude "refused" would make it ask somebody else."""
        nowhere = {A: [bytes(4)], AAAA: [bytes(16)]}
        return self.answer(nowhere.get(self.kind, []))

    def fits(self, data):
        try:
            return data[:2] == self.id and data[2] & 0x80 and _name(data, 12)[0] == self.name
        except (Garbled, IndexError):
            return False


def ask(name, number, kind=A):
    labels = b"".join(bytes([len(p)]) + p.encode() for p in name.split("."))
    return struct.pack("!HHHHHH", number, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!HH", kind, 1)


def read(data):
    """An answer: its bytes with short lives, the other names it leads through, and the addresses."""
    try:
        questions, answers = struct.unpack("!HH", data[4:8])
        at, fresh, names, addresses = 12, bytearray(data), [], []
        for _ in range(questions):
            at = _name(data, at)[1] + 4
        for _ in range(answers):
            at = _name(data, at)[1]
            kind, _, life, size = struct.unpack("!HHIH", data[at:at + 10])
            struct.pack_into("!I", fresh, at + 4, min(life, SOON))
            at += 10
            if kind in (A, AAAA):
                addresses.append(str(ipaddress.ip_address(data[at:at + size])))
            elif kind == CNAME:
                names.append(_name(data, at)[0])
            at += size
        return bytes(fresh), names, addresses
    except (struct.error, ValueError) as error:
        raise Garbled from error
