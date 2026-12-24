"""Writes library/notices.json for the first page from the choices in library/notices.txt.

A choice is kind|company|words that stand in the sentence|note. Each is looked up in the finished
registers, so years and wordings are never typed by hand; a sentence that is not found is an error.
"""

import gzip
import json
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "library"


def look(kind: str, slug: str, piece: str, note: str) -> dict:
    pack = json.loads(gzip.decompress((LIBRARY / "companies" / f"{slug}.json.gz").read_bytes()))
    years = [report["year"] for report in pack["reports"]]
    first = {}
    for at, order in enumerate(pack["order"]):
        for wording in order:
            first.setdefault(wording, at)
    if kind == "could":
        hits = [(life, before, after) for life, before, after in pack["could"] if piece in pack["texts"][after]]
        hits += [(number, life[3][i - 1], wording) for number, life in enumerate(pack["lives"]) for i, wording in enumerate(life[3])
                 if not hits and i and piece in pack["texts"][wording]][:1]
    else:
        hits = [(number, None, None) for number, life in enumerate(pack["lives"]) if any(piece in pack["texts"][w] for w in life[3])]
    if len(hits) != 1:
        raise SystemExit(f"{slug}: {len(hits)} sentences with: {piece}")
    number, before, after = hits[0]
    born, last, _, wordings = pack["lives"][number]
    if kind == "gone" and last == len(years) - 1:
        raise SystemExit(f"{slug}: still said: {piece}")
    out = {"kind": kind, "slug": slug, "life": number, "born": years[born], "last": years[last], "note": note}
    if kind == "could":
        return out | {"before": pack["texts"][before], "after": pack["texts"][after], "changed": years[first[after]]}
    chosen = wordings[-1] if kind == "gone" else next(w for w in wordings if piece in pack["texts"][w])
    if kind == "first":
        out["born"] = years[first[chosen]]      # the year of these words, not of an older wording without them
    return out | {"text": pack["texts"][chosen]}


if __name__ == "__main__":
    chosen = [line.split("|") for line in (LIBRARY / "notices.txt").read_text().splitlines() if line and line[0] != "#"]
    (LIBRARY / "notices.json").write_text(json.dumps([look(*fields) for fields in chosen], ensure_ascii=False, indent=1))
    print(len(chosen), "notices")
