"""The door: where questions for the way (DNS) arrive and, for things that send their letters through it, the letters too.
It asks the house whether somebody is allowed, refuses or passes on, and never looks inside a letter."""

import asyncio
import ipaddress
import struct

from . import names


def at_home(address):
    """Only those inside the home are served; a door open to the world would be abused."""
    ip = ipaddress.ip_address(address)
    return ip.is_private or ip.is_loopback or ip.is_link_local


class _Reply(asyncio.DatagramProtocol):
    def __init__(self, question):
        self.question, self.done = question, asyncio.get_running_loop().create_future()

    def datagram_received(self, data, sender):
        if self.question.fits(data) and not self.done.done():
            self.done.set_result(data)

    def error_received(self, error):
        if not self.done.done():
            self.done.set_exception(error)


class _Questions(asyncio.DatagramProtocol):
    def __init__(self, door):
        self.door = door

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, sender):
        self.door.keep(self._answer(data, sender))

    async def _answer(self, data, sender):
        answer = await self.door.answer(data, sender[0])
        if answer:
            self.transport.sendto(answer, sender)


class Door:
    def __init__(self, house, upstream, name_of=lambda address: address, reach=lambda address: True):
        """'upstream' is (address, port) of whoever knows the way; 'name_of' turns an address in the home into the identity of
        a thing; 'reach' says to which addresses letters may be passed on."""
        self.house, self.upstream, self.name_of, self.reach = house, upstream, name_of, reach
        self._tasks, self._open, self._loop = set(), {}, None
        self._busy = asyncio.Semaphore(200)
        house.cut = self._cut

    async def open(self, address, port, gate_port=None):
        self._loop = asyncio.get_running_loop()
        await self._loop.create_datagram_endpoint(lambda: _Questions(self), (address, port))
        await asyncio.start_server(self._question_by_line, address, port)
        if gate_port:
            await asyncio.start_server(self._letter, address, gate_port)

    def keep(self, work):
        task = self._loop.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # Questions for the way

    async def answer(self, data, sender):
        try:
            question = names.Question(data)
        except names.Garbled:
            return None
        if not at_home(sender):
            return None
        who = self.name_of(sender)
        if not self.house.asks(who, question.name):
            return question.refused()
        async with self._busy:
            answer = await self._ask_upstream(question)
        if answer is None:
            return question.answer(code=2)
        try:
            fresh, through, addresses = names.read(answer)
        except names.Garbled:
            return question.answer(code=2)
        return fresh if self.house.leads(who, question.name, through, addresses) else question.refused()

    async def _ask_upstream(self, question):
        for _ in range(2):
            transport = None
            try:
                transport, reply = await self._loop.create_datagram_endpoint(lambda: _Reply(question), remote_addr=self.upstream)
                transport.sendto(question.data)
                return await asyncio.wait_for(reply.done, 3)
            except (OSError, asyncio.TimeoutError):
                continue
            finally:
                if transport:
                    transport.close()
        return None

    async def _question_by_line(self, reader, writer):
        """The same over TCP, for answers that are too long for one datagram."""
        try:
            while True:
                size = struct.unpack("!H", await asyncio.wait_for(reader.readexactly(2), 10))[0]
                data = await asyncio.wait_for(reader.readexactly(size), 10)
                answer = await self._long_answer(data, writer.get_extra_info("peername")[0])
                if not answer:
                    break
                writer.write(struct.pack("!H", len(answer)) + answer)
                await writer.drain()
        except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass  # the thing hung up
        finally:
            writer.close()

    async def _long_answer(self, data, sender):
        short = await self.answer(data, sender)
        if not short or not short[2] & 2:  # not cut off
            return short
        reader, writer = await asyncio.wait_for(asyncio.open_connection(*self.upstream), 5)
        try:
            writer.write(struct.pack("!H", len(data)) + data)
            size = struct.unpack("!H", await asyncio.wait_for(reader.readexactly(2), 5))[0]
            fresh, through, addresses = names.read(await asyncio.wait_for(reader.readexactly(size), 5))
        except names.Garbled:
            return None
        finally:
            writer.close()
        question = names.Question(data)
        return fresh if self.house.leads(self.name_of(sender), question.name, through, addresses) else question.refused()

    # Letters. Things hand them over in the language of SOCKS5 (RFC 1928): "please take this to that address".

    async def _letter(self, reader, writer):
        sender, onward, mark = writer.get_extra_info("peername")[0], None, object()
        try:
            if not at_home(sender):
                return
            version, methods = await asyncio.wait_for(reader.readexactly(2), 10)
            await reader.readexactly(methods)
            if version != 5:
                return
            writer.write(b"\5\0")
            _, command, _, kind = await asyncio.wait_for(reader.readexactly(4), 10)
            name = None
            if kind == 3:
                name = (await reader.readexactly((await reader.readexactly(1))[0])).decode("latin-1").lower().rstrip(".")
            elif kind in (1, 4):
                address = str(ipaddress.ip_address(await reader.readexactly(4 if kind == 1 else 16)))
            port = struct.unpack("!H", await reader.readexactly(2))[0]
            if command != 1 or kind not in (1, 3, 4):
                return self._say(writer, 7)
            if name:
                address = await self._way(name, sender)
                if not address:
                    return self._say(writer, 4)
            if not self.reach(address):
                return self._say(writer, 2)
            token = self.house.connects(self.name_of(sender), address, name)
            if token is False:
                return self._say(writer, 2)
            try:
                back, onward = await asyncio.wait_for(asyncio.open_connection(address, port), 10)
            except (OSError, asyncio.TimeoutError):
                return self._say(writer, 5)
            self._say(writer, 0)
            if token:
                self._open[mark] = (self.name_of(sender), token[1], (writer, onward))
            await asyncio.gather(self._carry(reader, onward, token, True), self._carry(back, writer, token, False))
        except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass  # one side hung up, or the door cut the line
        finally:
            self._open.pop(mark, None)
            for end in (writer, onward):
                if end:
                    end.close()

    @staticmethod
    def _say(writer, code):
        writer.write(bytes([5, code, 0, 1]) + bytes(6))

    async def _way(self, name, sender):
        data = await self.answer(names.ask(name, 1), sender)
        found = names.read(data)[2] if data else []
        return next((a for a in found if a not in ("0.0.0.0", "::")), None)

    async def _carry(self, source, target, token, up):
        while data := await source.read(65536):
            if token:
                self.house.moved(token, len(data) if up else 0, 0 if up else len(data))
            target.write(data)
            await target.drain()
        if target.can_write_eof():
            target.write_eof()

    def _cut(self, matches):
        def now():
            for who, name, ends in list(self._open.values()):
                if matches(who, name):
                    for end in ends:
                        end.transport.abort()
        if self._loop:
            self._loop.call_soon_threadsafe(now)


def neighbours():
    """The hardware numbers this computer already knows of those who wrote to it. It asks nobody; it reads its own notes, so
    that a thing stays the same thing when the router gives it another address."""
    found = {}
    try:
        with open("/proc/net/arp", encoding="ascii") as table:
            for row in table.readlines()[1:]:
                parts = row.split()
                if len(parts) > 3 and parts[3] != "00:00:00:00:00:00":
                    found[parts[0]] = parts[3]
    except OSError:
        pass  # not Linux: things are told apart by address
    return found
