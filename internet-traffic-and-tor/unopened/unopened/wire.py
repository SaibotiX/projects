"""The line between a reader and the library, with an ear on it. It passes bytes on and writes down what stands
on the outside of each sealed record: when, which way, how long. It has no key and never sees what is inside."""

import socket
import threading
import time

DATA, OPENING = 23, 5  # the TLS record type for sealed data; the length of a record's opening


class Line:
    """What was noted about one connection. An exchange is a request and all that came back for it."""

    def __init__(self):
        self.exchanges, self._greeted, self._rest = [], False, {True: b"", False: b""}
        self._lock = threading.Lock()

    def note(self, outgoing, data):
        with self._lock:
            rest = self._rest[outgoing] + data
            while len(rest) >= OPENING and len(rest) >= OPENING + (size := int.from_bytes(rest[3:5])):
                if rest[0] == DATA:
                    self._record(outgoing, size)
                rest = rest[OPENING + size:]
            self._rest[outgoing] = rest

    def _record(self, outgoing, size):
        if not self._greeted:
            self._greeted = outgoing  # the last sealed record of the greeting comes from the reader
        elif outgoing:
            if not self.exchanges or self.exchanges[-1]["down"]:
                self.exchanges = [*self.exchanges[-3:], {"at": time.time(), "up": 0, "down": []}]
            self.exchanges[-1]["up"] += size
        elif self.exchanges:
            self.exchanges[-1]["down"].append(size)


class Wire:
    def __init__(self, port, to):
        self._to, self._lines, self._lock = to, {}, threading.Lock()
        self._door = socket.create_server(("127.0.0.1", port), backlog=64)

    def run(self):
        while True:
            near, address = self._door.accept()
            line = Line()
            with self._lock:
                self._lines[address[1]] = line
            threading.Thread(target=self._join, args=(near, line, address[1]), daemon=True).start()

    def line(self, port):
        with self._lock:
            return self._lines.get(port)

    def _join(self, near, line, port):
        try:
            with near, socket.create_connection(("127.0.0.1", self._to)) as far:
                for end in (near, far):
                    end.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                back = threading.Thread(target=self._pass, args=(far, near, line, False), daemon=True)
                back.start()
                self._pass(near, far, line, True)
                back.join()
        except OSError:
            pass  # one of the two hung up
        finally:
            with self._lock:
                self._lines.pop(port, None)

    @staticmethod
    def _pass(source, target, line, outgoing):
        try:
            while data := source.recv(65536):
                line.note(outgoing, data)
                target.sendall(data)
        except OSError:
            pass
        finally:
            try:
                target.shutdown(socket.SHUT_WR)
            except OSError:
                pass
