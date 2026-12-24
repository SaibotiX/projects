"""The maps on disk, and what is made from them for the wall of maps and for the e-reader."""

import io
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ADDON = HERE / "addon" / "firmground.koplugin"
GROUND = {"marsh": "Marsh", "thicket": "Thicket", "fog": "Fog", "valley": "Side valley", "heath": "Heath",
          "mud": "Mud", "scree": "Scree"}


class Atlas:
    def __init__(self):
        self.maps = {path.stem: json.loads(path.read_text()) for path in sorted((HERE / "library/maps").glob("*.json"))}
        order = [book["slug"] for book in json.loads((HERE / "library/books.json").read_text())]
        self.order = [slug for slug in order if slug in self.maps]
        self.wall = json.dumps([self._small(self.maps[slug]) for slug in self.order]).encode()

    @staticmethod
    def _small(book: dict) -> dict:
        kept = {key: book.get(key) for key in ("slug", "title", "author", "year", "total", "welcome", "whole")}
        return {**kept, "height": book["height"][::2],
                "stretches": [{key: s[key] for key in ("id", "ground", "name", "advice", "from", "to")} for s in book["stretches"]],
                "hills": [{key: h[key] for key in ("name", "at", "text")} for h in book["hills"]]}

    def thousandths(self, slug: str) -> list[dict]:
        """The stretches of a book on the scale of readers' steps, 0 to 1000."""
        book = self.maps[slug]
        scale = 1000 / book["total"]
        return [{"id": s["id"], "from": round(s["from"] * scale), "to": max(round(s["from"] * scale), round(s["to"] * scale) - 1)}
                for s in book["stretches"]]

    def signs(self, slug: str, readers: dict) -> dict:
        """One book for the e-reader: only what a signpost needs."""
        book = self.maps[slug]
        said = {}
        for key, state in readers["stretches"].items():
            if readers["stage"] == "readers" and state["came"] >= 20:
                said[key] = f"From readers: {state['turned']} of {state['came']} who came this far turned back here."
        return {
            "slug": slug, "title": book["title"], "also": book.get("also"), "author": book["author"], "total": book["total"],
            "stretches": [{"id": s["id"], "kind": GROUND[s["ground"]], "name": s["name"], "advice": s["advice"],
                           "from": s["from"], "to": s["to"], "find": s["find"], "back": s["findBack"], "text": s["text"],
                           "miss": s["miss"], "detour": s["detour"],
                           "rests": said.get(s["id"], "Drawn by hand from the text.")} for s in book["stretches"]],
            "hills": [{"name": h["name"], "at": h["at"], "text": h["text"]} for h in book["hills"]],
        }

    def addon(self, signs: list[dict], address: str) -> bytes:
        """The add-on as a zip that is unpacked into KOReader's plugins folder."""
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as box:
            for path in sorted(ADDON.glob("*.lua")):
                box.writestr(f"firmground.koplugin/{path.name}", path.read_text())
            box.writestr("firmground.koplugin/maps.json", json.dumps({"books": signs}))
            box.writestr("firmground.koplugin/address.txt", address + "\n")
        return out.getvalue()
