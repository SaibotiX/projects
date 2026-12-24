"""Sends remembered visitors to a new version and reports where they fare worse than a first visit.

The first visit is the control: it is what the agent sees when it tests. Each visitor returns once
now and once after every moment at which it forgets something, so the end of a problem is found by
visiting, not by reasoning.
"""
from urllib.parse import urlsplit

from . import memory as m
from .visit import RISKY_LINK, Browser, NEEDED
from .wire import World, origin

ENGINES = ("chromium", "firefox")
MOST_MOMENTS = 150
MOST_EXPLORED = 25
MOST_NEW = 15

MEANING = {
    "broken": "returning visitors get an error or an unusable page where a first visit works",
    "lost": "an address visitors know worked before and now fails for everyone",
    "elsewhere": "returning visitors end at another address than a first visit",
    "mixed": "returning visitors run files of two versions together; whether that breaks is not judged",
    "old": "returning visitors are shown the earlier version of the page",
    "open tab": "a tab left open from the earlier version asks for a file that is gone; until reload",
    "worker": "a service worker installed earlier stays in charge and has no successor to fetch",
    "feed": "feed readers show entries again as new, or lose the feed",
}
ORDER = list(MEANING)


def same_page(a, b):
    return a["body"] == b["body"]


def causes(now, *steps):
    """The uses of earlier memory that matter; cookies only when nothing else could explain it."""
    seen, chosen = set(), []
    for step in [s for group in steps for s in group]:
        key = (step["by"], step["of"])
        if key not in seen and step["at"] < now:
            seen.add(key)
            chosen.append(step)
    strong = [s for s in chosen if s["by"] != "cookies"]
    return strong or chosen


def differences(regular, first, known, memory, now):
    """Findings for one page opened by one visitor at one moment."""
    if first["outcome"] != "ok" and first["outcome"] != "leaves the site":
        if known["outcome"] == "ok":
            yield {"kind": "lost", "of": regular["asked"], "sees": first["outcome"],
                   "first": first["outcome"], "because": []}
        return
    if regular["outcome"] not in ("ok", "leaves the site"):
        yield {"kind": "broken", "of": regular["asked"], "sees": regular["outcome"],
               "first": f"{first['outcome']} at {first['final']}", "because": causes(now, regular["steps"])}
        return
    if regular["final"] != first["final"]:
        yield {"kind": "elsewhere", "of": regular["asked"], "sees": f"lands at {regular['final']}",
               "first": f"lands at {first['final']}", "because": causes(now, regular["steps"])}
        return
    if regular["outcome"] != "ok":
        return
    earlier = regular["source"] in ("memory", "304") and not same_page(regular, first)
    whole = True
    for url, got in regular["files"].items():
        fresh = first["files"].get(url)
        page_steps = regular["steps"] if earlier else []
        if got["outcome"] != "ok":
            if got["kind"] in NEEDED and (fresh is None and earlier
                                          or fresh is not None and fresh["outcome"] == "ok"):
                whole = False
                yield {"kind": "broken", "of": url, "sees": f"{got['kind']}: {got['outcome']}",
                       "first": "ok" if fresh else "its page does not use this file",
                       "because": causes(now, page_steps, got["steps"])}
        elif not earlier and fresh and fresh["outcome"] == "ok" and not same_page(got, fresh) \
                and got["source"] in ("memory", "304"):
            yield {"kind": "mixed", "of": url, "sees": f"the new page with the earlier {got['kind']}",
                   "first": f"the new page with the new {got['kind']}", "because": causes(now, got["steps"])}
        elif earlier and got["source"] == "server" and got["kind"] != "image":
            held = memory["cache"].get(url)
            if held and held["body"] != got["body"]:
                yield {"kind": "mixed", "of": url, "sees": f"the earlier page with the new {got['kind']}",
                       "first": "the new page", "because": causes(now, page_steps)}
    if earlier and whole:
        yield {"kind": "old", "of": regular["asked"], "sees": "the earlier page",
               "first": "the new page", "because": causes(now, regular["steps"])}


def standing(guest, world):
    """Findings that do not depend on the moment: open tabs, service workers and feed readers."""
    memory = guest["memory"]
    for url, page in memory["lazy"].items():
        got = Browser(world, m.empty(), 0).file(url, "module")
        if got["outcome"] != "ok":
            yield {"kind": "open tab", "of": url, "page": page, "because": [],
                   "sees": f"import() fails: {got['outcome']}", "first": "its page does not use this file"}
    for url, page in memory["workers"].items():
        got = Browser(world, m.empty(), 0).file(url, "script")
        if got["outcome"] != "ok":
            yield {"kind": "worker", "of": url, "page": page, "because": [],
                   "sees": f"looking for an update: {got['outcome']}", "first": "no service worker"}
    for url, before in memory["feeds"].items():
        got = Browser(world, m.empty(), 0).open(url)
        if got["entries"] is None:
            sees = got["outcome"] if got["outcome"] != "ok" else "not a feed any more"
            yield {"kind": "feed", "of": url, "sees": f"feed reader: {sees}",
                   "first": "not affected", "because": []}
            continue
        titles = {t for t in before.values() if t}
        again = [t for key, t in got["entries"].items() if key not in before and t in titles]
        if again:
            yield {"kind": "feed", "of": url, "first": "not affected", "because": [],
                   "sees": f"{len(again)} of {len(before)} known entries arrive again as new, because "
                           f"their ids changed; for example {again[0][:80]!r}"}


def explore(world, known, now):
    """Addresses the new version links to and nobody knew before: a returning visitor clicks them too."""
    waiting, seen = sorted(known), set()
    found = {}
    while waiting and len(seen) < MOST_EXPLORED:
        url = waiting.pop(0)
        seen.add(url)
        for link in Browser(world, m.empty(), now).open(url)["links"]:
            if link not in seen and link not in waiting and world.is_own(link) \
                    and not RISKY_LINK.search(link):
                waiting.append(link)
                if link not in known:
                    found[link] = {"outcome": "new"}
    return dict(list(found.items())[:MOST_NEW])


def only_the_fallback(world, page, asked, now):
    """Whether this address gets the same page as one that cannot exist. The home page does not count."""
    if page["outcome"] != "ok" or urlsplit(page["final"]).path == "/" or page["asked"] != page["final"]:
        return False
    place = origin(page["final"])
    if place not in asked:
        asked[place] = Browser(world, m.empty(), now).fetch(place + "/no-such-page-asked-on-purpose")
    return asked[place]["outcome"] == "ok" and same_page(asked[place], page)


def return_visits(guests, routes, own_hosts, bodies, now):
    """(findings merged over visitors, pages and browsers, numbers of what was tried)."""
    world = World(routes, own_hosts, bodies)
    first, raw = {}, {}
    fresh = explore(world, {u for g in guests for u in g["memory"]["known"]}, now)
    lost_page = {}
    count = {"visitors": len(guests), "addresses": set(), "page_visits": 0}
    cut = False

    def note(finding, guest, engine, moment):
        key = (finding["kind"], finding["of"], finding.get("page"), guest["name"], engine)
        kept = raw.setdefault(key, {**finding, "guest": guest, "engine": engine, "moments": []})
        kept["moments"].append(moment)

    for guest in guests:
        start = m.clone(guest["memory"])
        m.close_browser(start)
        moments = [now] + m.expiries(start, now)
        if len(moments) > MOST_MOMENTS:
            moments, cut = moments[:MOST_MOMENTS - 1] + moments[-1:], True
        guest["moments"] = moments
        for url, known in {**fresh, **start["known"]}.items():
            count["addresses"].add(url)
            if url not in first:
                first[url] = Browser(world, m.empty(), now).open(url)
                if known is not fresh.get(url) and only_the_fallback(world, first[url], lost_page, now):
                    first[url]["outcome"] = "the page this site gives for any unknown address"
            for engine in ENGINES:
                for moment in moments:
                    regular = Browser(world, m.clone(start), moment, engine).open(url)
                    count["page_visits"] += 1
                    for finding in differences(regular, first[url], known, start, moment):
                        note({**finding, "page": url}, guest, engine, moment)
        for finding in standing(guest, world):
            for engine in ENGINES:
                note(finding, guest, engine, now)
    count["addresses"] = len(count["addresses"])
    count["moments_cut"] = cut
    again = World(routes, own_hosts, bodies)
    return [present(group, again, first) for group in merged(raw.values())], count


def merged(raw):
    groups = {}
    for f in raw:
        # The last use of memory before the trouble is what one repair would have to undo.
        why = tuple((s["by"], s["of"] if s["by"] in ("address", "https only") else s["words"])
                    for s in f["because"][-1:])
        look = f["sees"].split(":")[0].split(" at ")[0] if f["kind"] != "feed" else f["of"]
        groups.setdefault((f["kind"], why, look), []).append(f)
    return sorted(groups.values(), key=lambda g: (ORDER.index(g[0]["kind"]), -len(g)))


def ends(finding):
    """The first moment after now at which this visitor returned and the trouble was gone."""
    later = [t for t in finding["guest"]["moments"] if t > finding["moments"][-1]]
    return later[0] if later else m.FOREVER


def present(group, again, first):
    kind, example = group[0]["kind"], group[0]
    timed = kind in ("broken", "elsewhere", "mixed", "old")
    out = {"kind": kind, "sees": example["sees"], "first_visit": example["first"]}
    out["pages"] = short({f.get("page") or f["of"] for f in group})
    files = {f["of"] for f in group} - {f.get("page") for f in group}
    if files:
        out["files"] = short(files)
    if timed:
        out["because"] = [f"{s['by']} from {day(s['at'])}: {s['words']}" +
                          (f" ({s['of']})" if s["by"] == "stored answer" else "")
                          for s in example["because"]]
        end = max(ends(f) for f in group)
        out["ends_by_itself"] = "never" if end >= m.FOREVER else day(end)
        begin = min(f["moments"][0] for f in group)
        if begin > min(f["guest"]["moments"][0] for f in group):
            out["begins"] = day(begin)
        out["browsers"] = sorted({f["engine"] for f in group})
    names = sorted({f["guest"]["name"] for f in group})
    out["visitors"] = short(names)
    if kind == "old" or kind == "mixed":
        page = first.get(example["page"])
        target = example["of"]
        shown = page if target == example["page"] else page["files"].get(target)
        if shown and shown["body"]:
            repeat = Browser(again, m.empty(), 0).fetch(target)
            if repeat["body"] != shown["body"]:
                out["note"] = "this address answers differently every time, so the difference may be nothing"
    return out


def short(names, most=5):
    names = sorted(names)
    return names if len(names) <= most else names[:most] + [f"and {len(names) - most} more"]


def day(moment):
    from datetime import datetime, timezone
    if moment >= m.FOREVER:
        return "never"
    return datetime.fromtimestamp(moment, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def promises(guests, now):
    """What browsers out there still hold, merged by the words that made them hold it."""
    held = {}

    def add(kind, words, of, until, at):
        if until > now:
            row = held.setdefault((kind, words), {"kind": kind, "words": words, "for": set(),
                                                  "until": 0, "last_said": 0})
            row["for"].add(of)
            row["until"] = max(row["until"], until)
            row["last_said"] = max(row["last_said"], at)

    for guest in guests:
        memory = guest["memory"]
        for name, r in memory["dns"].items():
            if r["address"]:
                add("address", f"{urlsplit(name).hostname} is {r['address']}", name, r["until"], r["at"])
        for host, r in memory["hsts"].items():
            add("https only", r["words"], host + (" and all below it" if r["subdomains"] else ""),
                r["until"], r["at"])
        for url, e in memory["cache"].items():
            kind = "redirect" if e["status"] in m.REDIRECTS else \
                "missing file" if e["status"] >= 400 else "stored file"
            to = m.header(e["headers"], "Location")
            add(kind, e["words"], f"{url} -> {to}" if to else url, e["until"], e["at"])
        for c in memory["cookies"]:
            if c["until"] is not None:
                add("cookie", c["name"], c["host"] + c["path"], c["until"], c["at"])
        for url in memory["workers"]:
            add("service worker", "installed", url, m.FOREVER, guest["last"])
    rows = sorted(held.values(), key=lambda r: -r["until"])
    return [{**r, "for": short(r["for"]), "until": day(r["until"]),
             "last_said": day(r["last_said"])} for r in rows]
