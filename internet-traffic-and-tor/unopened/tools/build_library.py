#!/usr/bin/env python3
"""Makes library/topics.json from MedlinePlus' health topic file (public domain summaries).

    python3 tools/build_library.py mplus_topics_compressed_<date>.zip

The zip lies at https://medlineplus.gov/xml.html."""

import html
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path

KEEP = {"p", "ul", "ol", "li", "strong", "em", "h3", "h4"}
OUT = Path(__file__).resolve().parent.parent / "library" / "topics.json"


class Plain(HTMLParser):
    """Keeps the few tags a text needs and drops links, attributes and everything else."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag in KEEP:
            self.out.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in KEEP:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        self.out.append(html.escape(data, quote=False))


def main():
    with zipfile.ZipFile(sys.argv[1]) as pack:
        name = next(n for n in pack.namelist() if n.endswith(".xml"))
        root = ET.fromstring(pack.read(name))
    topics, names = {}, {}
    for entry in root.iter("health-topic"):
        if entry.get("language") != "English":
            continue
        slug = re.fullmatch(r"https://medlineplus\.gov/(\w+)\.html", entry.get("url"))[1]
        plain = Plain()
        plain.feed(entry.findtext("full-summary") or "")
        plain.close()
        names[entry.get("id")] = slug
        topics[slug] = {
            "title": entry.get("title"),
            "also": sorted({(a.text or "").strip() for a in entry.findall("also-called")} - {""}),
            "text": re.sub(r"\s+", " ", "".join(plain.out)).strip(),
            "next": [r.get("id") for r in entry.findall("related-topic")],
        }
    for topic in topics.values():
        topic["next"] = [names[i] for i in topic["next"] if i in names]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"source": "MedlinePlus, National Library of Medicine", "date": root.get("date-generated"),
                               "topics": topics}, ensure_ascii=False, indent=0), "utf-8")
    print(len(topics), "topics")


if __name__ == "__main__":
    main()
