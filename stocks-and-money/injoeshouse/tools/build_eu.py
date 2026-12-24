"""Turns the EU-wide transparency exercise 2025 of the European Banking Authority into one file.

  python3 tools/build_eu.py <folder with tr_oth.csv, tr_cre.csv, tr_sov.csv, TR_Metadata.xlsx> web/data

Reports of 30 June 2025, amounts in millions of euro. Banks that do not publish a balance sheet there
are left out. Same first 20 columns as the American file; what this source does not say is null.
"""
import collections, csv, re, sys, zipfile
from xml.etree import ElementTree

from build_us import CATS, LATE, dump, shares

PERIOD = "202506"
NACE = {1: "farming, forestry and fishing", 2: "mining", 3: "factories", 4: "electricity and gas",
        5: "water and waste", 6: "builders", 7: "shops and wholesale", 8: "transport and storage",
        9: "hotels and restaurants", 10: "media, software and telephone", 11: "finance",
        12: "property companies", 13: "lawyers, engineers and other experts", 14: "office services",
        15: "public administration", 16: "schools", 17: "hospitals and care", 18: "arts and leisure",
        19: "other services"}


def sheets(path):
    z, n = zipfile.ZipFile(path), "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    texts = ["".join(t.text or "" for t in s.iter(n + "t")) for s in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))]
    names = [s.get("name") for s in ElementTree.fromstring(z.read("xl/workbook.xml")).iter(n + "sheet")]
    for i, name in enumerate(names, 1):
        rows = []
        for r in ElementTree.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")).iter(n + "row"):
            cells = []
            for c in r:
                v = c.find(n + "v")
                v = "" if v is None else v.text
                cells.append(texts[int(v)] if c.get("t") == "s" and v else v)
            rows.append(cells)
        yield name.strip(), rows


def tidy(name):
    keep = {"AG", "SE", "KBC", "BNP", "BPCE", "HSBC", "ING", "ABN", "AMRO", "OTP", "DNB", "SEB", "UBS", "LHV",
            "PKO", "NV", "DZ", "OP", "BAWAG", "BPER", "BPM", "FCA", "S.A.", "S.p.A.", "N.V.", "A/S", "II", "AB"}
    name = re.sub(r"(\(\d\)|(?<=[.])\d)$", "", name).strip()  # footnote marks
    letters = [c for c in name if c.isalpha()]
    loud = sum(c.isupper() for c in letters) > 0.7 * len(letters)
    return " ".join(w if w in keep or not loud else w.capitalize() for w in name.split())


def main(source, target):
    meta = dict(sheets(source + "/TR_Metadata.xlsx"))
    banks = {}
    for r in meta["List of Institutions"][2:]:
        if len(r) > 5 and r[2] and r[4].startswith("Yes"):
            banks[r[2]] = {"name": tidy(r[3].strip()), "country": r[1], "yearend": r[5]}
    country = {}
    for name, rows in meta.items():
        if name.lower().startswith("country"):
            for r in rows[1:]:
                if len(r) > 1 and r[0].isdigit():
                    country[int(r[0])] = r[1].strip()
    oth, cre = collections.defaultdict(float), {}
    for r in csv.DictReader(open(source + "/tr_oth.csv", encoding="utf-8-sig")):
        if r["Period"] == PERIOD and r["LEI_Code"] in banks and r["ASSETS_FV"] == r["ASSETS_Stages"] == "0":
            if r["Sheet"].strip() in ("Assets", "Liabilities", "P&L"):
                oth[r["LEI_Code"], r["Item"][3:], int(r["Exposure"]), int(r["Financial_instruments"])] = float(r["Amount"] or 0)
    for r in csv.DictReader(open(source + "/tr_cre.csv", encoding="utf-8-sig")):
        if r["Period"] == PERIOD and r["LEI_Code"] in banks and r["Sheet"].strip() in ("NPE", "NACE") and r["Perf_Status"] in "02" and r["Status"] == "0":
            cre[r["LEI_Code"], r["Item"][3:], int(r["Exposure"]), r["Perf_Status"], int(r["NACE_codes"])] = float(r["Amount"] or 0)
    states = collections.defaultdict(list)
    for r in csv.DictReader(open(source + "/tr_sov.csv", encoding="utf-8-sig")):
        if r["Period"] == PERIOD and r["Item"] == "2520811" and r["Maturity"] == "8" and r["Accounting_portfolio"] == "0" and r["LEI_Code"] in banks:
            c, amount = int(r["Country"]), float(r["Amount"] or 0)
            if c and amount > 0:
                states[r["LEI_Code"]].append([country.get(c, f"country {c}"), round(amount)])
    out = []
    for lei, bank in banks.items():
        a = lambda item, exp=0, fi=0: oth.get((lei, item, exp, fi), 0.0)
        g = lambda item, exp, st="0", nace=0: cre.get((lei, item, exp, st, nace), 0.0)
        asset = a("1010")
        if asset <= 0:
            continue
        # NPE items: 0604 debt securities and 0605 loans, by whom they were lent to.
        loan = {"house": g("0605", 431), "people": g("0605", 432), "shops": g("0605", 312)}
        other_people = max(0, g("0605", 401) - loan["house"] - loan["people"])
        business = max(0, g("0605", 301) - loan["shops"])
        p = dict.fromkeys(CATS, 0.0)
        p.update(cash=a("1001"), trading=a("1002"), house=loan["house"], people=loan["people"] + other_people,
                 shops=loan["shops"], business=business, treasury=g("0604", 102), towns=g("0605", 102),
                 overnight=g("0605", 201) + g("0605", 101), otherloans=g("0605", 202),
                 bonds=sum(g("0604", e) for e in (101, 201, 202, 301)))
        p["rest"] = max(0, asset - sum(p.values()))
        amounts = [max(0, p[c]) for c in CATS]
        bad = {"house": g("0605", 431, "2"), "shops": g("0605", 312, "2"),
               "business": max(0, g("0605", 301, "2") - g("0605", 312, "2")),
               "people": max(0, g("0605", 401, "2") - g("0605", 431, "2"))}
        deposits = {e: a("1215", e, 30) for e in (102, 201, 202, 301, 401)}
        trades = sorted(([NACE[n], round(g("1301", 0, "0", n))] for n in NACE), key=lambda t: -t[1])
        total = sum(amounts)
        out.append({**bank, "id": lei, "row": [20250630] + shares(amounts, total)
                    + [round(bad.get(c, 0) / asset * 10000) for c in LATE],
                    "asset": round(asset), "equity": round(a("1216")), "household": round(deposits[401]),
                    "firms": round(deposits[301]), "deposits": round(sum(deposits.values())), "cash": round(a("1001")),
                    "overnight": round(p["overnight"]), "securities": round(p["treasury"] + p["bonds"]),
                    "earned": round(a("0301")), "paid": round(a("0304")), "paidDeposits": round(a("0305")),
                    "net": round(a("0316")),
                    "staff": round(a("0317") + a("0318")), "badloans": round(a("0324")), "profit": round(a("0335")),
                    "states": sorted(states[lei], key=lambda s: -s[1])[:12],
                    "statesAll": sum(s[1] for s in states[lei]), "trades": [t for t in trades if t[1] > 0][:12],
                    "cover": round(total / asset, 3)})
    out.sort(key=lambda b: (b["country"], b["name"]))
    dump(target + "/eu.json.gz", {"cats": CATS, "late": LATE, "banks": out})
    print(len(out), "European banks;", len(country), "country names")
    return out


if __name__ == "__main__":
    for b in main(*sys.argv[1:3]):
        if b["name"][:5] in ("Comme", "Haspa", "HASPA", "Deuts", "BNP P", "ING G", "OP Os") or abs(b["cover"] - 1) > 0.03:
            print(b["name"], b["asset"], dict(zip(CATS, b["row"][1:21])), b["household"], b["deposits"], b["states"][:3], b["trades"][:2], b["cover"])
