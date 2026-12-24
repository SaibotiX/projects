"""Turns a packet capture or a log into stratum sessions with the time the host gave each message."""

import re
import struct
from datetime import datetime, timezone

from .stratum import Job, Session, messages

LINE_LIMIT = 1 << 16
LINK_HEADERS = {0: 4, 1: 14, 12: 0, 14: 0, 101: 0, 108: 4, 113: 16, 228: 0, 229: 0, 276: 20}


class CaptureError(Exception):
    pass


def packets(f):
    """(time, link type, bytes) of each packet in a pcap or pcapng file."""
    magic = f.read(4)
    if magic == b"\x0a\x0d\x0d\x0a":
        yield from packets_ng(f)
        return
    order, unit = PCAP[magic]
    head = f.read(20)
    link = struct.unpack(order + "I", head[16:20])[0] & 0xFFFF
    while len(head := f.read(16)) == 16:
        seconds, fraction, size, _ = struct.unpack(order + "IIII", head)
        if size > 1 << 24:
            raise CaptureError("damaged packet header")
        yield seconds + fraction / unit, link, f.read(size)


PCAP = {
    b"\xd4\xc3\xb2\xa1": ("<", 1e6),
    b"\xa1\xb2\xc3\xd4": (">", 1e6),
    b"\x4d\x3c\xb2\xa1": ("<", 1e9),
    b"\xa1\xb2\x3c\x4d": (">", 1e9),
}


def packets_ng(f):
    f.seek(0)
    order, links = "<", []
    while len(head := f.read(8)) == 8:
        if head[:4] == b"\x0a\x0d\x0d\x0a":
            mark = f.read(4)
            order, links = ("<" if mark == b"\x4d\x3c\x2b\x1a" else ">"), []
            f.read(struct.unpack(order + "I", head[4:])[0] - 12)
            continue
        kind, size = struct.unpack(order + "II", head)
        if size < 12 or size > 1 << 25:
            raise CaptureError("damaged pcapng block")
        body = f.read(size - 8)[:-4]
        if kind == 1:
            unit, at = 1e6, 8
            while at + 4 <= len(body):
                code, length = struct.unpack(order + "HH", body[at : at + 4])
                if code == 9 and length == 1:
                    v = body[at + 4]
                    unit = float(2 ** (v & 127) if v & 128 else 10**v)
                at += 4 + (length + 3) // 4 * 4
            links.append((struct.unpack(order + "H", body[:2])[0], unit))
        elif kind == 6 and len(body) >= 20:
            face, high, low, kept, _ = struct.unpack(order + "IIIII", body[:20])
            if face < len(links):
                link, unit = links[face]
                yield (high << 32 | low) / unit, link, body[20 : 20 + kept]


def tcp_segment(link, data):
    """(flow, sequence number, starts, payload) of a TCP packet, or None."""
    skip = LINK_HEADERS.get(link)
    if skip is None:
        raise CaptureError(f"link type {link} is not supported")
    if link == 1:
        while data[skip - 2 : skip] in (b"\x81\x00", b"\x88\xa8"):
            skip += 4
    ip = data[skip:]
    if len(ip) < 40:
        return None
    if ip[0] >> 4 == 4 and ip[9] == 6:
        head, total = (ip[0] & 15) * 4, struct.unpack(">H", ip[2:4])[0]
        source, target = ip[12:16], ip[16:20]
        if struct.unpack(">H", ip[6:8])[0] & 0x1FFF:
            return None
    elif ip[0] >> 4 == 6 and ip[6] == 6:
        head, total = 40, 40 + struct.unpack(">H", ip[4:6])[0]
        source, target = ip[8:24], ip[24:40]
    else:
        return None
    tcp = ip[head : total or None]
    if len(tcp) < 20:
        return None
    ports = struct.unpack(">HH", tcp[:4])
    flow = ((source, ports[0]), (target, ports[1]))
    return flow, struct.unpack(">I", tcp[4:8])[0], tcp[13] & 2, tcp[(tcp[12] >> 4) * 4 :]


class Stream:
    """One direction of a TCP connection, put back in order and cut into lines."""

    def __init__(self, sequence):
        self.next, self.waiting, self.text = sequence, {}, b""

    def add(self, sequence, payload, time):
        self.waiting.setdefault(sequence, (payload, time))
        if len(self.waiting) > 64:  # a packet was never captured: go on behind the gap
            self.next = min(self.waiting, key=lambda s: s - self.next & 0xFFFFFFFF)
            self.text = b""
        moved = True
        while moved:
            moved = False
            for start in list(self.waiting):
                behind = self.next - start & 0xFFFFFFFF
                if behind >= 1 << 31:
                    continue
                payload, when = self.waiting.pop(start)
                if behind < len(payload):
                    self.text += payload[behind:]
                    self.next = start + len(payload) & 0xFFFFFFFF
                    *lines, self.text = self.text.split(b"\n")
                    if len(self.text) > LINE_LIMIT:
                        self.text = b""
                    for line in lines:
                        yield when, line
                moved = True


def name(end):
    address, port = end
    if len(address) == 4:
        return ".".join(map(str, address)) + f":{port}"
    return "[" + ":".join(address[i : i + 2].hex() for i in range(0, 16, 2)) + f"]:{port}"


def read_packets(f):
    streams, sessions = {}, {}
    for time, link, data in packets(f):
        segment = tcp_segment(link, data)
        if not segment:
            continue
        flow, sequence, starts, payload = segment
        if starts:
            streams.pop(flow, None)
            continue
        if not payload:
            continue
        if flow not in streams:
            if not payload.startswith(b"{"):
                continue
            streams[flow] = Stream(sequence)
        for when, line in streams[flow].add(sequence, payload, time):
            ends = frozenset(flow)
            for message in messages(line.decode("utf-8", "replace")):
                session = sessions.setdefault(ends, Session())
                session.feed(message, when)
                if message.get("method") in ("login", "submit"):
                    session.peer = name(flow[1])
                elif message.get("method") == "job":
                    session.peer = name(flow[0])
    return [s for s in sessions.values() if s.jobs or s.shares or s.login]


STAMP = re.compile(
    r"(?P<date>\d{4}-\d\d-\d\d)[T ](?P<clock>\d\d:\d\d:\d\d)(?P<part>[.,]\d+)?"
    r"\s?(?P<zone>Z|[+-]\d\d:?\d\d)?"
)
EPOCH = re.compile(r"^\W*(1[5-9]\d{8}(?:\.\d+)?)\b")
HEIGHT = re.compile(r"new job\b.*?\bheight\W{1,3}(\d{7,9})\b", re.IGNORECASE)
COLOUR = re.compile(r"\x1b\[[0-9;]*m")


def line_time(line):
    """Seconds since 1970 of a line's own timestamp. Without a zone it is read as UTC."""
    if m := STAMP.search(line[:200]):
        zone = (m["zone"] or "+0000").replace("Z", "+0000").replace(":", "")
        try:
            t = datetime.strptime(f"{m['date']} {m['clock']} {zone}", "%Y-%m-%d %H:%M:%S %z")
        except ValueError:
            return None
        return t.astimezone(timezone.utc).timestamp() + float("0." + (m["part"] or ".0")[1:])
    if m := EPOCH.match(line):
        return float(m[1])
    return None


def read_log(f):
    session = Session()
    for raw in f:
        line = COLOUR.sub("", raw[:LINE_LIMIT].decode("utf-8", "replace"))
        time = line_time(line)
        if m := HEIGHT.search(line):
            session.jobs.append(Job(time, None, height=int(m[1])))
        elif "{" in line:
            for message in messages(line):
                session.feed(message, time)
    return [session] if session.jobs or session.shares or session.login else []


def read(path):
    """("capture" or "log", sessions)."""
    with open(path, "rb") as f:
        magic = f.read(4)
        f.seek(0)
        if magic in PCAP or magic == b"\x0a\x0d\x0d\x0a":
            try:
                return "capture", read_packets(f)
            except struct.error as err:
                raise CaptureError("the capture is damaged") from err
        return "log", read_log(f)
