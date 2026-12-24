"""Try all of Porchlight on this machine: python3 start.py, then open http://127.0.0.1:28751"""

import signal

from porchlight.street import main


def stop(*_):
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)
main()
