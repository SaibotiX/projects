"""What the exchange remembers of its regulars from one evening to the next. Computers are not entered."""

import json
import threading
from pathlib import Path


class Book:
    def __init__(self, path: Path):
        self._path, self._lock = path, threading.Lock()
        self._people = json.loads(path.read_text()) if path.exists() else {}

    def of(self, spend: str) -> dict | None:
        return self._people.get(spend)

    def enter(self, table) -> None:
        with self._lock:
            for i, seat in enumerate(table.seats):
                if seat.computer:
                    continue
                own = [p for p in table.papers.values() if p["payer"] == i]
                page = self._people.setdefault(seat.spend, dict.fromkeys(("tables", "written", "bounced", "caught", "net"), 0))
                page["tables"] += 1
                page["written"] += len(own)
                page["bounced"] += sum(p["state"] == "bounced" for p in own)
                page["caught"] += seat.exposed
                page["net"] += seat.result["total"] - 8
            part = self._path.with_suffix(".part")
            part.write_text(json.dumps(self._people))
            part.replace(self._path)
