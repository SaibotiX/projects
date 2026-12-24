"""Turns the downloaded reports of the FDIC into the data files of the web pages.

  python3 tools/build_us.py <folder with the downloads of tools/fetch.py> web/data

One row per bank and report. The first 20 numbers say where the bank's money was, in hundredths of a
percent of all it had; they always add up to 10,000. Amounts are in thousands of dollars.
"""
import collections, csv, datetime, glob, gzip, json, os, sys

CATS = ["cash", "overnight", "treasury", "bundles", "towns", "bonds", "trading", "house", "flats",
        "shops", "sites", "farm", "business", "cards", "cars", "people", "otherloans",
        "repossessed", "own", "rest"]
LATE = ["house", "sites", "flats", "shops", "farm", "business", "cards", "cars", "people"]
MONEY = ["ASSET", "DEP", "DEPDOM", "DEPINS", "DEPUNINS", "EQTOT", "SC", "SCHA", "SCHF", "INTINC",
         "EINTEXP", "EDEPDOM", "ESAL", "NONIX", "NONII", "NETINC", "ELNATR", "NUMEMP", "OFFDOM",
         "CHBAL", "CHFRB", "FREPO"]
COLUMNS = ["date"] + CATS + ["late_" + c for c in LATE] + MONEY
CHUNKS = 128


def number(row, key):
    value = row.get(key)
    return float(value) if value not in (None, "") else 0.0


def shares(amounts, total):
    """Hundredths of a percent; the largest remainders are rounded up so that the sum is exact."""
    exact = [a / total * 10000 for a in amounts]
    out = [int(e) for e in exact]
    for i in sorted(range(len(exact)), key=lambda i: out[i] - exact[i])[:10000 - sum(out)]:
        out[i] += 1
    return out


def parts(row):
    n = lambda k: number(row, k)
    asset = n("ASSET")
    consumer = max(0, n("LNCON") - n("LNCRCD") - n("LNAUTO"))
    loans = {"house": n("LNRERES"), "flats": n("LNREMULT"), "shops": n("LNRENRES"),
             "sites": n("LNRECONS"), "farm": n("LNREAG") + n("LNAG"), "business": n("LNCI"),
             "cards": n("LNCRCD"), "cars": n("LNAUTO"), "people": consumer}
    loans["otherloans"] = max(0, n("LNLSGR") - sum(loans.values()) - n("LNMUNI"))
    towns_lent = n("LNMUNI")
    # What the bank has already written off in advance is taken from all loans alike.
    gross = sum(loans.values()) + towns_lent
    keep = min(1, n("LNLSNET") / gross) if gross else 0
    p = {k: v * keep for k, v in loans.items()}
    p["cash"], p["overnight"] = n("CHBAL"), n("FREPO")
    p["treasury"], p["bundles"] = n("SCUST"), n("SCMTGBK")
    p["towns"] = n("SCMUNI") + towns_lent * keep
    p["bonds"] = max(0, n("SC") - n("SCUST") - n("SCMTGBK") - n("SCMUNI"))
    p["trading"], p["repossessed"], p["own"] = n("TRADE"), n("ORE"), n("BKPREM")
    known = sum(max(0, p[c]) for c in CATS[:-1])
    p["rest"] = max(0, asset - known)
    return [max(0, p[c]) for c in CATS]


def late(row):
    n = lambda k: number(row, "P9" + k) + number(row, "NA" + k)
    consumer = max(0, n("CON") - n("CRCD") - n("AUTO"))
    return [n("RERES"), n("RECONS"), n("REMULT"), n("RENRES"), n("REAG") + n("AG"), n("CI"),
            n("CRCD"), n("AUTO"), consumer]


def line(row):
    amounts, asset = parts(row), number(row, "ASSET")
    total = sum(amounts)
    return ([int(row["REPDTE"])] + shares(amounts, total)
            + [round(a / asset * 10000) for a in late(row)] + [round(number(row, m)) for m in MONEY])


def spans(row):
    """How long house loans and bonds stay as they are: six spans each, from the bank's report."""
    ends = ["3LES", "3T12", "1T3", "3T5", "5T15", "OV15"]
    n = lambda k: round(number(row, k))
    house = [n("LNRS" + e) for e in ends]
    bonds = [n("SCNM" + e) + n("SCPT" + e) for e in ends]
    return [house, bonds]


def iso(us_date):
    if not us_date or us_date.endswith("9999"):
        return ""
    m, d, y = us_date.split("/")
    return f"{y}-{int(m):02d}-{int(d):02d}"


def dump(path, value):
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=9) as f:
        f.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def main(source, target):
    os.makedirs(target + "/us", exist_ok=True)
    institutions = {i["CERT"]: i for i in json.load(open(source + "/insts.json"))}
    failures = {}
    for f in json.load(open(source + "/failures.json"))["data"]:
        f = f["data"]
        # "FAILURE" closes a bank; "ASSISTANCE" kept it open with help and is no end.
        if f["CERT"] and f["RESTYPE"] == "FAILURE":
            failures[int(f["CERT"])] = [iso(f["FAILDATE"]), f["COST"], f["BIDNAME"] or ""]
    rows, names, length, seen = collections.defaultdict(dict), collections.defaultdict(dict), {}, {}
    everyone = collections.defaultdict(lambda: collections.defaultdict(float))

    def take(row, count=True):
        if number(row, "ASSET") <= 0:
            return
        cert, date = int(row["CERT"]), int(row["REPDTE"])
        rows[cert][date] = line(row)
        names[cert][row["NAMEFULL"] or row["NAME"]] = date
        if date >= seen.get(cert, (0,))[0]:
            seen[cert] = (date, row["NAMEFULL"] or row["NAME"], row["CITY"], row["STALP"], round(number(row, "ASSET")))
            length[cert] = spans(row)
        if count:
            total = everyone[date]
            for k, v in row.items():
                if k not in ("CERT", "REPDTE", "ESTYMD", "ID") and v not in (None, ""):
                    try:
                        total[k] += float(v)
                    except ValueError:
                        pass
            total["banks"] += 1

    for path in sorted(glob.glob(source + "/f_*.csv")):
        second = {}
        with open(path.replace("/f_", "/g_"), encoding="utf-8-sig") if os.path.exists(path.replace("/f_", "/g_")) else open(os.devnull) as f:
            for r in csv.DictReader(f):
                second[r["CERT"]] = r
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r["CERT"] not in second:
                    raise SystemExit(f"{path}: {r['CERT']} has no second half")
                take({**second[r["CERT"]], **r})
    last = {}
    for r in json.load(open(source + "/last.json")):
        cert, date = int(r["CERT"]), int(r["REPDTE"])
        end = failures.get(cert)
        if end and date <= int(end[0].replace("-", "")) and date > last.get(cert, {"REPDTE": 0})["REPDTE"]:
            last[cert] = {**r, "REPDTE": date}
    for r in last.values():
        take(r, count=False)

    index, chunks = [], [dict() for _ in range(CHUNKS)]
    for cert in sorted(rows):
        inst, (date, name, city, state, asset) = institutions.get(cert, {}), seen[cert]
        end = iso(inst.get("ENDEFYMD"))
        failed = failures.get(cert)
        if failed and not inst.get("ACTIVE") and int(failed[0].replace("-", "")) >= date:
            status, end = 1, failed[0]
        elif inst.get("ACTIVE"):
            status, end = 0, ""
        else:
            status = 2
        if status == 0:
            name = inst["NAME"]
        trade = [inst.get(f"TE{i:02d}N529") for i in range(1, 7)]
        web = [inst.get("WEBADDR")] + [inst.get(f"TE{i:02d}N528") for i in range(1, 11)]
        clean = lambda xs: list(dict.fromkeys(x.strip() for x in xs if x and x.strip()))
        trade = [t for t in clean(trade) if t.lower() != name.lower()]
        web = clean(w.lower().replace("https://", "").replace("http://", "").removeprefix("www.").rstrip("/") for w in web if w)
        former = [n for n in clean([inst.get(f"PRIORNAME{i}") for i in (1, 2, 3)]) if n.lower() != name.lower()]
        born = iso(inst.get("ESTYMD"))
        index.append([cert, name, city.title(), state, status, asset, date, trade, web if status == 0 else [], former])
        chunks[cert % CHUNKS][cert] = {
            "born": born, "end": end, "into": inst.get("NEWCERT") or 0,
            "cost": failed[1] if status == 1 else None, "buyer": failed[2].title() if status == 1 else "",
            "spans": length[cert], "rows": [rows[cert][d] for d in sorted(rows[cert])]}
    dump(target + "/index.json.gz", index)
    for i, c in enumerate(chunks):
        dump(f"{target}/us/{i}.json.gz", c)
    total = []
    for date in sorted(everyone):
        total.append(line({**{k: v for k, v in everyone[date].items()}, "REPDTE": date}))
    dump(target + "/all.json.gz", {"columns": COLUMNS, "cats": CATS, "late": LATE,
                                   "banks": {d: int(everyone[d]["banks"]) for d in everyone}, "rows": total})
    days = collections.Counter(datetime.date.fromisoformat(f[0]).strftime("%A") for f in failures.values() if f[0] >= "1993")
    print(len(index), "banks", sum(len(r) for r in rows.values()), "reports; closed since 1993 on:", dict(days))


if __name__ == "__main__":
    main(*sys.argv[1:3])
