"""The world outside the practice flat: made-up companies on 127.77.0.x, and somebody who knows the way to them."""

import asyncio
import ipaddress
import struct

from housemates import names

PORT, WAY = 29710, ("127.77.0.53", 29711)
PLACES = {
    "vestra.example": "127.77.0.10", "admira.example": "127.77.0.11", "kinolino.example": "127.77.0.12", "sonaro.example": "127.77.0.13",
    "dustin.example": "127.77.0.14", "frostline.example": "127.77.0.15", "peekline.example": "127.77.0.16", "lumo.example": "127.77.0.17",
    "mail.example": "127.77.0.20", "news.example": "127.77.0.21", "weather.example": "127.77.0.22", "friends.example": "127.77.0.23"}


class _Ways(asyncio.DatagramProtocol):
    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, sender):
        try:
            question = names.Question(data)
        except names.Garbled:
            return
        place = PLACES.get(".".join(question.name.split(".")[-2:]))
        known = [ipaddress.ip_address(place).packed] if place and question.kind == names.A else []
        self.transport.sendto(question.answer(known, 0 if place else 3), sender)


class Internet:
    """Counts what really arrives, so the practice flat can say afterwards what the door could not see."""

    def __init__(self):
        self.arrived = dict.fromkeys(PLACES, 0)

    async def open(self):
        await asyncio.get_running_loop().create_datagram_endpoint(_Ways, WAY)
        for name, address in PLACES.items():
            await asyncio.start_server(lambda r, w, name=name: self._letter(name, r, w), address, PORT)

    async def _letter(self, name, reader, writer):
        try:
            up, down = struct.unpack("!II", await reader.readexactly(8))
            while up > 0:
                piece = await reader.read(min(up, 262144))
                if not piece:
                    return
                up -= len(piece)
            self.arrived[name] += 1
            writer.write(b"\1" + bytes(down))
            await writer.drain()
        except (OSError, asyncio.IncompleteReadError):
            pass  # the door cut the line
        finally:
            writer.close()
