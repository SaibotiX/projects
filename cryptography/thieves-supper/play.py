"""Starts Thieves' Supper with a private chain and worthless coins. Stop it with Ctrl-C."""

import os
import signal
import sys
from pathlib import Path

from supper.house import House, HouseError
from supper.web import PORT, serve

HERE = Path(__file__).resolve().parent


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    house = House(Path(os.environ.get("MONERO_DIR") or HERE.parent.parent / ".tools" / "monero"), HERE / "data")
    try:
        print("Setting the table: starting a private chain with worthless coins ...", flush=True)
        server = serve(house)
        house.open()
        print(f"Supper is served: http://127.0.0.1:{PORT}   (Ctrl-C to stop)", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nClearing the table ...")
    except (HouseError, OSError) as error:
        sys.exit(f"Could not start: {error}")
    finally:
        house.close()


main()
