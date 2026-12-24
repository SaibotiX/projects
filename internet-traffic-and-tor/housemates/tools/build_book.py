#!/usr/bin/env python3
"""Builds the address book from free sources. Run it to renew the book:

    python3 tools/build_book.py <folder for the downloads>

Writes seller/book.json.gz (the whole book, which is sold) and book/free.json (what everybody has).
Each source keeps its own shelf, because each has its own licence; they meet only when a name is looked up."""

import csv
import gzip
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from housemates.book import registrable  # noqa: E402

RAW = "https://raw.githubusercontent.com/"
SOURCES = {
    "trackers.json": RAW + "AdguardTeam/companiesdb/main/dist/trackers.json",
    "companies.json": RAW + "AdguardTeam/companiesdb/main/dist/companies.json",
    "smarttv.txt": RAW + "Perflyst/PiHoleBlocklist/master/SmartTV.txt",
    "firetv.txt": RAW + "Perflyst/PiHoleBlocklist/master/AmazonFireTV.txt",
    "iotrim.csv": RAW + "IoTrim/iotrimlist/master/iotrim",
    "other_devices.csv": RAW + "IoTrim/iot_wild/HEAD/detection_level/other_devices.csv",
    "alexa_enabled.csv": RAW + "IoTrim/iot_wild/HEAD/detection_level/alexa_enabled.csv",
    "samsung_IoT.csv": RAW + "IoTrim/iot_wild/HEAD/detection_level/samsung_IoT.csv",
}
# Companies of Wikidata by industry or product: electronics, household appliances, software, internet, telecoms,
# advertising, video, games, home automation and their neighbours.
WIKIDATA = """SELECT ?c ?cLabel ?site ?desc WHERE {
 VALUES ?ind { wd:Q11650 wd:Q581105 wd:Q3966 wd:Q212920 wd:Q880739 wd:Q1364774 wd:Q5358497 wd:Q17517 wd:Q212105
  wd:Q11661 wd:Q418 wd:Q186165 wd:Q2424752 wd:Q1639024 wd:Q251 wd:Q628552 wd:Q10843872 wd:Q880371 wd:Q638608 wd:Q75
  wd:Q193424 wd:Q47506 wd:Q7889 wd:Q37038 wd:Q39809 wd:Q220499 wd:Q1662673 wd:Q3694604 }
 { ?c wdt:P452 ?ind } UNION { ?c wdt:P1056 ?ind }
 ?c wdt:P856 ?site .
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en,de,fr,mul" .
  ?c rdfs:label ?cLabel . ?c schema:description ?desc } }"""

# The same question for the owners of the names that things were seen asking for, and of these makers of things for homes.
OWNERS = """SELECT ?c ?cLabel ?site ?desc WHERE { VALUES ?site { %s } ?c wdt:P856 ?site .
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en,de,fr,mul" .
  ?c rdfs:label ?cLabel . ?c schema:description ?desc } }"""
MAKERS = """roku.com ring.com ecobee.com wyze.com tuya.com irobot.com roborock.com ecovacs.com dyson.com miele.com bosch-home.com
siemens-home.bsh-group.com home-connect.com electrolux.com whirlpool.com tado.com netatmo.com withings.com fitbit.com garmin.com
bose.com denon.com yamaha.com harmankardon.com jbl.com teufelaudio.com sonos.com nanoleaf.me lifx.com signify.com philips-hue.com
osram.com ikea.com aqara.com shelly.com shelly.cloud eufy.com anker.com arlo.com reolink.com hikvision.com dahuasecurity.com
tp-link.com tplinkcloud.com kasasmart.com belkin.com wemo.com dlink.com netgear.com avm.de fritz.com ui.com meross.com govee.com
switch-bot.com august.com nuki.io yalehome.com honeywellhome.com resideo.com somfy.com velux.com gardena.com husqvarna.com worx.com
brother.com hp.com epson.com canon.com sony.com panasonic.com lg.com hisense.com tcl.com vizio.com toshiba.com sharp.com
nintendo.com playstation.com xbox.com valvesoftware.com nvidia.com amazon.com google.com apple.com samsung.com xiaomi.com
mi.com huawei.com oppo.com oneplus.com motorola.com nokia.com tonies.com vtech.com peloton.com onepeloton.com teslamotors.com
tesla.com nest.com smartthings.com insteon.com sengled.com blinkforhome.com amcrest.com foscam.com wansview.com delonghi.com
jura.com smarter.am anovaculinary.com geappliances.com beko.com gree.com daikin.com mitsubishielectric.com vaillant.com viessmann.com""".split()

KINDS = {"audio_video_player": "video", "comments": "social", "customer_interaction": "contact", "pornvertising": "advertising",
         "advertising": "advertising", "essential": "helper", "site_analytics": "measuring", "social_media": "social",
         "misc": "company", "cdn": "rented", "hosting": "rented", "unknown": "unknown", "extensions": "company",
         "email": "company", "consent": "helper", "telemetry": "measuring", "mobile_analytics": "measuring"}

# The devices of the two studies, in words. The studies name them in short; the words are ours.
DEVICES = {
    "allure-speaker": "a Harman Allure speaker", "amcrest-cam-wired": "an Amcrest camera", "appkettle": "an AppKettle kettle",
    "blink-security-hub": "a Blink security hub", "bosiwo-camera-wired": "a Bosiwo camera", "bulb1": "a Tuya light bulb",
    "dlink-mov": "a D-Link motion sensor", "dryer": "a Samsung dryer", "echodot": "an Amazon Echo Dot speaker",
    "echoplus": "an Amazon Echo Plus speaker", "echospot": "an Amazon Echo Spot", "firetv": "an Amazon Fire TV",
    "fridge": "a Samsung fridge", "google-home": "a Google Home speaker", "honeywell-thermostat": "a Honeywell thermostat",
    "icsee-doorbell": "an ICSee doorbell", "ikettle": "an iKettle kettle", "insteon-hub": "an Insteon hub",
    "lightify-hub": "an Osram Lightify hub", "luohe-spycam": "a Luohe camera", "magichome-strip": "a MagicHome light strip",
    "meross-dooropener": "a Meross garage door opener", "microseven-camera": "a Microseven camera",
    "microwave": "a GE microwave oven", "nest-tstat": "a Nest thermostat", "netatmo-weather-station": "a Netatmo weather station",
    "philips-bulb": "a Philips bulb for Xiaomi", "philips-hub": "a Philips Hue hub", "reolink-cam-wired": "a Reolink camera",
    "ring-doorbell": "a Ring doorbell", "roku-tv": "a Roku television", "samsungtv-wired": "a Samsung television",
    "sengled-hub": "a Sengled hub", "sengled-hub-spoofed": "a Sengled hub", "smarter-coffee-mach": "a Smarter coffee machine",
    "smartlife-bulb": "a Smart Life light bulb", "smartlife-remote": "a Smart Life remote control",
    "smartthings-hub": "a Samsung SmartThings hub", "sousvide": "an Anova cooker", "t-philips-hub": "a Philips Hue hub",
    "t-smartthings-hub": "a Samsung SmartThings hub", "tplink-bulb": "a TP-Link light bulb", "tplink-plug": "a TP-Link plug",
    "tplink-plug2": "a TP-Link plug", "ubell-doorbell": "a Ubell doorbell", "wansview-cam-wired": "a Wansview camera",
    "wansview-camera": "a Wansview camera", "xiaomi-hub": "a Xiaomi hub", "xiaomi-plug": "a Xiaomi plug",
    "xiaomi-ricecooker": "a Xiaomi rice cooker", "xiaomi-strip": "a Xiaomi light strip", "yi-camera": "a Yi camera",
    "zmodo-doorbell": "a Zmodo doorbell"}
DEVICES |= {f"tplink-plug-pow{n}": "a TP-Link plug" for n in range(1, 7)}

# Everybody has these pages for nothing: a taste of the book, chosen by how often homes meet the names.
TASTE = """samsung.com samsungacr.com samsungcloudsolution.com lgtvsdp.com lgsmartad.com roku.com netflix.com nflxvideo.net
spotify.com sonos.com amazon.com amazon-adsystem.com amazonaws.com cloudfront.net doubleclick.net google-analytics.com
googleapis.com googlevideo.com youtube.com facebook.com apple.com microsoft.com xiaomi.com samba.tv meethue.com
diagnostics.meethue.com tplinkcloud.com ring.com akamaized.net philips.com""".split()


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, address in SOURCES.items():
        if not (folder / name).exists():
            print("fetching", name)
            with urllib.request.urlopen(address, timeout=60) as answer:
                (folder / name).write_bytes(answer.read())
    homes = sorted({registrable(n) for n in (*television(folder), *studies(folder), *MAKERS)} - {None})
    questions = [("wd.json", WIKIDATA)]
    for start in range(0, len(homes), 40):  # more in one question and Wikidata gives up
        sites = " ".join(f"<{scheme}://{www}{home}{end}>" for home in homes[start:start + 40] for scheme in ("https", "http")
                         for www in ("", "www.") for end in ("", "/", "/en/", "/us/"))
        questions.append((f"owners-{start}.json", OWNERS % sites))
    for name, text in questions:
        if not (folder / name).exists():
            print("asking Wikidata")
            question = urllib.request.Request("https://query.wikidata.org/sparql", urllib.parse.urlencode({"query": text}).encode(),
                                              {"Accept": "application/sparql-results+json", "User-Agent": "generic-client/1.0"})
            with urllib.request.urlopen(question, timeout=120) as answer:
                (folder / name).write_bytes(answer.read())


def plain(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def makers(folder):
    """Wikidata: whose official website lies under a domain."""
    found = {}
    rows = [row for file in (folder / "wd.json", *sorted(folder.glob("owners-*.json")))
            for row in json.loads(file.read_text("utf-8"))["results"]["bindings"]]
    for row in rows:
        host = (urllib.parse.urlsplit(row["site"]["value"]).hostname or "").lower().removeprefix("www.")
        label, home = row["cLabel"]["value"], registrable(host)
        # A page on somebody else's site says nothing about whose site it is.
        if home and not re.fullmatch(r"Q\d+", label) and host.count(".") <= home.count(".") + 1:
            found.setdefault(home, {})[label] = row.get("desc", {}).get("value", "")
    entries = {}
    for home, labels in found.items():
        stem = plain(home.split(".")[0])
        fitting = [name for name in labels if stem in plain(name) or plain(name)[:4] == stem[:4]]
        if len(labels) > 1 and not fitting:
            continue  # several companies, none of that name: we do not know whose it is
        # Products have the maker's website too: the company is meant, not its laptop.
        product = re.compile(r"factory|plant|phone|laptop|netbook|vehicle|car |game|series|sub-?brand|search engine|software$", re.I)
        labels = {n: d for n, d in labels.items() if plain(n) == stem or not product.search(d)}
        fitting = [n for n in fitting if n in labels]
        if not labels:
            continue
        firm = [n for n in fitting or labels if re.search(r"compan|manufactur|corporation|firm|brand|maker|developer|provider|enterprise|service|"
                                                          r"conglomerate|retailer|unternehmen|hersteller|entreprise|platform", labels[n], re.I)]
        exact = [n for n in fitting if plain(n) == stem]
        if len(labels) > 1 and not firm and not exact:
            continue
        name = min(exact or firm or labels, key=len)
        entries[home] = {"who": name, "kind": "company"} | ({"what": labels[name]} if labels[name] else {})
    return entries


def trackers(folder):
    book = json.loads((folder / "trackers.json").read_text("utf-8"))
    companies = json.loads((folder / "companies.json").read_text("utf-8"))["companies"]
    entries = {}
    for domain, key in book["trackerDomains"].items():
        one = book["trackers"].get(key)
        if not one:
            continue
        entry = {"who": one["name"], "kind": KINDS[book["categories"][str(one["categoryId"])]]}
        owner = companies.get(one.get("companyId") or "", {}).get("name")
        if owner and plain(owner) != plain(one["name"]):
            entry["owner"] = owner
        entries[domain.lower()] = entry
    return entries


def television(folder):
    entries = {}
    for file in ("smarttv.txt", "firetv.txt"):
        for line in (folder / file).read_text("utf-8").splitlines():
            name = line.split("#")[0].strip().lower()
            if re.fullmatch(r"[a-z0-9_.-]+\.[a-z]+", name):
                entries[name] = {"listed": True}
    return entries


def studies(folder):
    entries = {}

    def note(name, field, device):
        name = name.strip().strip("*.").lower()
        if device in DEVICES and not re.fullmatch(r"[\d.]+", name) and name != "cloudfront.net":
            told = entries.setdefault(name, {}).setdefault(field, [])
            if DEVICES[device] not in told:
                told.append(DEVICES[device])
    for file in ("other_devices.csv", "alexa_enabled.csv", "samsung_IoT.csv"):
        for row in csv.DictReader(io.StringIO((folder / file).read_text("utf-8"))):
            note(row["domain"], "seen", row["device"])
    for row in csv.DictReader(io.StringIO((folder / "iotrim.csv").read_text("utf-8")), delimiter=";"):
        note(row["destination"], "tried", row["device"])
    return entries


def main():
    folder = Path(sys.argv[1])
    fetch(folder)
    shelves = [
        {"name": "Advertisers, trackers and services", "source": "AdGuard companiesdb, built on WhoTracks.Me",
         "url": "https://github.com/AdguardTeam/companiesdb", "licence": "CC BY-SA 4.0", "entries": trackers(folder)},
        {"name": "Companies and their websites", "source": "Wikidata", "url": "https://www.wikidata.org", "licence": "CC0 1.0",
         "entries": makers(folder)},
        {"name": "Names televisions can often do without", "source": "Perflyst PiHoleBlocklist",
         "url": "https://github.com/Perflyst/PiHoleBlocklist", "licence": "MIT, copyright 2018 Perflyst", "entries": television(folder)},
        {"name": "What laboratories saw and tried", "source": "IoTrim list (PETS 2021) and IoT in the wild (IMC 2020)",
         "url": "https://github.com/IoTrim", "licence": "AGPL-3.0, copyright 2021 IoTrimmer Software and contributors",
         "entries": studies(folder)}]
    made = time.strftime("%Y-%m-%d", time.gmtime())
    whole = json.dumps({"made": made, "shelves": shelves}, ensure_ascii=False, separators=(",", ":")).encode()
    (HERE / "seller" / "book.json.gz").write_bytes(gzip.compress(whole, mtime=0))
    taste = [shelf | {"entries": {n: e for n, e in shelf["entries"].items() if n in TASTE or registrable(n) in TASTE and "tried" in e}}
             for shelf in shelves]
    (HERE / "book" / "free.json").write_text(json.dumps({"made": made, "shelves": taste}, ensure_ascii=False, indent=1), "utf-8")
    for shelf, small in zip(shelves, taste):
        print(f"{len(shelf['entries']):6} {len(small['entries']):4} free  {shelf['name']}")
    print("different names:", len({n for s in shelves for n in s["entries"]}))


if __name__ == "__main__":
    main()
