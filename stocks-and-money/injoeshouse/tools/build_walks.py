"""Chooses the towns worth a walk out of the finished data files.

  python3 tools/build_walks.py web/data

Living banks are chosen only for what they do; bad news leads to closed banks only.
"""
import gzip, json, sys

from build_us import CATS, CHUNKS, LATE, dump


def read(path):
    with gzip.open(path) as f:
        return json.load(f)


def main(data):
    index = {b[0]: b for b in read(data + "/index.json.gz")}
    columns = read(data + "/all.json.gz")["columns"]
    newest, ends = [], []
    latest = max(b[6] for b in index.values())
    for i in range(CHUNKS):
        for cert, bank in read(f"{data}/us/{i}.json.gz").items():
            entry = index[int(cert)]
            row = dict(zip(columns, bank["rows"][-1]), cert=int(cert), born=bank["born"], end=bank["end"], cost=bank["cost"])
            row["dark"] = sum(row["late_" + c] for c in LATE)
            row["loans"] = sum(row[c] for c in CATS[7:17])
            if entry[4] == 0 and row["date"] == latest:
                newest.append(row)
            elif entry[4] == 1 and row["ASSET"] >= 100000:
                ends.append(row)
    grown = [r for r in newest if r["ASSET"] >= 100000]
    top = lambda key, rows=grown: max(rows, key=lambda r: r[key])
    living = [
        ("The biggest", "More money than any other bank in the country, and a trading floor.", top("ASSET")),
        ("The smallest", "The least money of any bank with a report, and all of it still in.", min(newest, key=lambda r: r["ASSET"])),
        ("The oldest", "By the official list, open since {born}.", min((r for r in newest if r["born"]), key=lambda r: r["born"])),
        ("All on farms", "No bank of some size has more of its money on farms.", top("farm")),
        ("Whole streets of houses", "Nearly nothing but Joe.", top("house")),
        ("Everybody swipes", "The town of the credit card.", top("cards")),
        ("A car park", "No bank of some size has more in cars.", top("cars")),
        ("Other people's roofs", "Blocks of flats as far as you see.", top("flats")),
        ("Lent to the government", "Most of the hundred are in Washington.", top("treasury")),
        ("The town hall", "Towns, schools and states have more here than anywhere.", top("towns")),
        ("Nobody borrows here", "A bank of more than a billion with the fewest loans.", min((r for r in newest if r["ASSET"] >= 1000000), key=lambda r: r["loans"])),
        ("Everything stayed in", "The most in the till, at the central bank and at other banks.", top("cash")),
    ]
    by = {r["cert"]: r for r in ends}
    closed = [
        ("Gone in two days", "Silicon Valley Bank, ten weeks before its last day. Hardly a dark window; look at the queue.", by[24735]),
        ("Joe could not pay", "Washington Mutual, three months before the largest closing in the country's history.", by[32633]),
        ("Eleven days later", "IndyMac's report of 30 June 2008. It was closed on 11 July.", by[29730]),
        ("The third of that spring", "First Republic after the run, held up by borrowed money.", by[59017]),
        ("The newest closing", "Closed on {end}.", max(ends, key=lambda r: r["end"])),
        ("The darkest town", "No closed bank of some size had more dark windows on its last report.", top("dark", ends)),
        ("Houses nobody wanted back", "The most property taken over from borrowers.", top("repossessed", ends)),
    ]
    assert index[24735][1].startswith("SILICON") and index[32633][1].startswith("WASHINGTON MUTUAL")
    shut = []
    for i in range(CHUNKS):
        for cert, bank in read(f"{data}/us/{i}.json.gz").items():
            if index[int(cert)][4] == 1:
                row = dict(zip(columns, bank["rows"][-1]))
                shut.append({"cert": int(cert), "end": bank["end"], "asset": row["ASSET"], "dark": sum(row["late_" + c] for c in LATE)})
    dump(data + "/closings.json.gz", sorted(shut, key=lambda c: c["end"]))
    pack = lambda walks: [{"title": t, "text": s, "cert": r["cert"], "date": r["date"], "born": r["born"], "end": r["end"]} for t, s, r in walks]
    dump(data + "/walks.json.gz", {"living": pack(living), "closed": pack(closed)})
    for t, _, r in living + closed:
        print(f"{t}: {index[r['cert']][1]} {r['date']} assets {r['ASSET']} end {r['end']} dark {r['dark']}", {c: r[c] for c in CATS if r[c] > 1500})


if __name__ == "__main__":
    main(sys.argv[1])
