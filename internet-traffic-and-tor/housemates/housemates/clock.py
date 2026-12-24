"""Time. A real home has the time of its computer; the practice flat has its own, which can be moved on."""

import threading
import time


class HomeClock:
    @staticmethod
    def now():
        return time.time()

    @staticmethod
    def parts(moment):
        return time.localtime(moment)


class PracticeClock:
    """Starts where it is told, stands still until it is started, and jumps when it is set."""

    def __init__(self, moment):
        self._lock, self._base, self._since = threading.Lock(), moment, None

    def now(self):
        with self._lock:
            return self._base + (time.monotonic() - self._since if self._since is not None else 0)

    def set(self, moment):
        with self._lock:
            self._base = moment
            self._since = None if self._since is None else time.monotonic()

    def run(self):
        with self._lock:
            if self._since is None:
                self._since = time.monotonic()

    def hold(self):
        moment = self.now()
        with self._lock:
            self._base, self._since = moment, None

    @staticmethod
    def parts(moment):
        return time.gmtime(moment)


def day(clock, moment):
    return time.strftime("%Y-%m-%d", clock.parts(moment))


def hour(clock, moment):
    return clock.parts(moment).tm_hour


def oclock(clock, moment):
    return time.strftime("%H:%M", clock.parts(moment))


def weekday(clock, moment):
    return time.strftime("%A", clock.parts(moment))
