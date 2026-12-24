"""Downloads what the build_* programs need: about 400 MB, one request after the other with a pause.

  python3 tools/fetch.py <empty folder> [newest quarter, such as 20260930]

Files already there are kept, so an interrupted download goes on where it stopped.
"""
import collections, csv, json, os, subprocess, sys, time, urllib.parse

API = "https://api.fdic.gov/banks/"
EBA = "https://www.eba.europa.eu/assets/TE2025/Full_database/883401/"
PAGE = 10000
FIRST = ("CERT REPDTE NAMEFULL NAME CITY STALP ESTYMD ASSET CHBAL CHFRB FREPO SC SCUST SCMUNI SCMTGBK SCHA SCHF "
         "TRADE LNLSNET LNLSGR LNRERES LNRECONS LNREMULT LNRENRES LNREAG LNAG LNCI LNCRCD LNAUTO LNCON LNMUNI "
         "BKPREM ORE DEP DEPDOM DEPINS DEPUNINS EQTOT NUMEMP OFFDOM INTINC EINTEXP EDEPDOM ESAL NONIX NONII "
         "NETINC ELNATR").split()
SECOND = ["CERT", "REPDTE"] + [p + k for k in "RERES RECONS REMULT RENRES REAG AG CI CRCD AUTO CON".split() for p in ("P9", "NA")] \
    + [k + s for k in ("LNRS", "SCNM", "SCPT") for s in ("3LES", "3T12", "1T3", "3T5", "5T15", "OV15")]
NAMES = "CERT NAME CITY STALP ESTYMD ACTIVE ENDEFYMD NEWCERT WEBADDR PRIORNAME1 PRIORNAME2 PRIORNAME3".split() \
    + [f"TE{i:02d}N528" for i in range(1, 11)] + [f"TE{i:02d}N529" for i in range(1, 7)]


def get(url, path):
    if not os.path.exists(path):
        subprocess.run(["curl", "-sSL", "--fail", "--retry", "4", "--compressed", "-A", "bank-data-client", "-o", path + ".part", url], check=True)
        os.replace(path + ".part", path)
        time.sleep(1)
    return path


def query(kind, fields, where="", offset=0, form="json", sort="CERT"):
    q = {"fields": ",".join(fields), "limit": PAGE, "offset": offset, "sort_by": sort, "format": form, "download": "false"}
    if where:
        q["filters"] = where
    return API + kind + "?" + urllib.parse.urlencode({k: v for k, v in q.items() if v != ""})


def main(folder, newest="20260930"):
    os.makedirs(folder, exist_ok=True)
    at = lambda name: os.path.join(folder, name)
    for day in [f"{y}1231" for y in range(1992, int(newest[:4]))] + [newest]:
        for offset in (0, PAGE):
            for letter, fields in (("f", FIRST), ("g", SECOND)):
                get(query("financials", fields, f"REPDTE:{day}", offset, "csv"), at(f"{letter}_{day}_{offset}.csv"))
            with open(at(f"f_{day}_{offset}.csv"), encoding="utf-8-sig", newline="") as f:
                if sum(1 for _ in csv.reader(f)) <= PAGE:  # one line is the heading
                    break
    failures = json.load(open(get(query("failures", "CERT NAME FAILDATE COST BIDNAME RESTYPE".split(), sort="FAILDATE"), at("failures.json"))))
    by = collections.defaultdict(set)
    for f in failures["data"]:
        f = f["data"]
        if f["CERT"] and int(f["FAILDATE"][-4:]) >= 1993:
            by[int(f["FAILDATE"][-4:])].add(int(f["CERT"]))
    last = []
    for year, certs in sorted(by.items()):
        certs = sorted(certs)
        for i in range(0, len(certs), 50):
            where = f"CERT:({' OR '.join(map(str, certs[i:i + 50]))}) AND REPDTE:[{year - 1}0101 TO {year}1231]"
            last += [x["data"] for x in json.load(open(get(query("financials", FIRST + SECOND[2:], where), at(f"last_{year}_{i}.json"))))["data"]]
    json.dump(last, open(at("last.json"), "w"))
    names = []
    for offset in range(0, 3 * PAGE, PAGE):
        names += [x["data"] for x in json.load(open(get(query("institutions", NAMES, "", offset), at(f"names_{offset}.json"))))["data"]]
    json.dump(names, open(at("insts.json"), "w"))
    for name in ("tr_oth.csv", "tr_cre.csv", "tr_sov.csv", "TR_Metadata.xlsx"):
        get(EBA + name, at(name))


if __name__ == "__main__":
    main(*sys.argv[1:3])
