"""Reads the histories other programs keep, and turns every visit, question or looked-up word into an
Event. Nothing here writes to those files: a database is copied to a private folder, read, deleted."""

import contextlib
import datetime
import glob
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit


@dataclass(frozen=True)
class Event:
    t: float          # seconds since 1970
    kind: str         # search, page, word, ask
    text: str         # what was asked; for a page its title
    url: str = ""
    context: str = "" # the sentence a word stood in, or what the AI answered
    source: str = ""  # firefox, chrome, safari, kindle, koreader, chatgpt, claude, google


class Unreadable(Exception):
    """Its text is shown to the person and says what to do next."""


HOME = os.path.expanduser("~")
CHROMIUM = {
    "Chrome": [".config/google-chrome", "Library/Application Support/Google/Chrome",
               "AppData/Local/Google/Chrome/User Data"],
    "Chromium": [".config/chromium", "snap/chromium/common/chromium",
                 "Library/Application Support/Chromium", "AppData/Local/Chromium/User Data"],
    "Brave": [".config/BraveSoftware/Brave-Browser",
              "Library/Application Support/BraveSoftware/Brave-Browser",
              "AppData/Local/BraveSoftware/Brave-Browser/User Data"],
    "Edge": [".config/microsoft-edge", "Library/Application Support/Microsoft Edge",
             "AppData/Local/Microsoft/Edge/User Data"],
    "Vivaldi": [".config/vivaldi", "Library/Application Support/Vivaldi",
                "AppData/Local/Vivaldi/User Data"],
}
FIREFOX = {
    "Firefox": [".mozilla/firefox/*", ".config/mozilla/firefox/*",
                "snap/firefox/common/.mozilla/firefox/*",
                ".var/app/org.mozilla.firefox/.mozilla/firefox/*",
                "Library/Application Support/Firefox/Profiles/*",
                "AppData/Roaming/Mozilla/Firefox/Profiles/*"],
    "LibreWolf": [".librewolf/*", "AppData/Roaming/librewolf/Profiles/*"],
}
DRIVES = ["/media/*/*", "/run/media/*/*", "/Volumes/*", "/mnt/*", "[D-Z]:"]
KOREADER = ["koreader", ".adds/koreader", "applications/koreader", "extensions/koreader"]


def detect():
    """Which histories exist on this computer. Looks only at names and dates, opens nothing."""
    found = []

    def add(name, path):
        with contextlib.suppress(OSError):
            found.append({"name": name, "path": path, "changed": os.path.getmtime(path)})

    for name, places in FIREFOX.items():
        for place in places:
            for path in glob.glob(os.path.join(HOME, place, "places.sqlite")):
                add(name, path)
    for name, places in CHROMIUM.items():
        for place in places:
            for profile in ("Default", "Profile *"):
                for path in glob.glob(os.path.join(HOME, place, profile, "History")):
                    add(name, path)
    safari = os.path.join(HOME, "Library/Safari/History.db")
    if os.path.exists(safari):
        add("Safari", safari)
    for drive in DRIVES:
        for path in glob.glob(drive + "/system/vocabulary/vocab.db"):
            add("Kindle", path)
        for folder in KOREADER:
            for path in glob.glob(f"{drive}/{folder}/settings/lookup_history.lua"):
                add("KOReader", path)
    for path in glob.glob(os.path.join(HOME, ".config/koreader/settings/lookup_history.lua")):
        add("KOReader", path)
    return sorted(found, key=lambda s: -s["changed"])


def private_folder():
    base = "/dev/shm" if os.access("/dev/shm", os.W_OK) else None
    return tempfile.TemporaryDirectory(prefix="ninthtime-", dir=base)


def read(path, name=None):
    """All events in one file, whatever kind of file it is."""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
        if head.startswith(b"SQLite format 3"):
            return _database(path)
        if head.startswith(b"PK"):
            return _zip(path)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except PermissionError:
        raise Unreadable("This computer does not let me read that file. On a Mac, allow it under "
                         "System Settings, Privacy & Security, Full Disk Access.") from None
    except OSError as e:
        raise Unreadable(f"That file could not be opened: {e.strerror}.") from None
    if "lookup_history" in text[:4000] or (name or path).endswith(".lua"):
        return _koreader(text)
    try:
        return _json(json.loads(text))
    except ValueError:
        raise Unreadable("I do not know this kind of file. I can read: places.sqlite (Firefox), "
                         "History (Chrome and its relatives), vocab.db (Kindle), "
                         "lookup_history.lua (KOReader), and the exports of ChatGPT, Claude and "
                         "Google, zipped or not.") from None


# ---- databases

def _database(path):
    with private_folder() as folder:
        copy = os.path.join(folder, "copy.db")
        shutil.copyfile(path, copy)
        # Recent visits may still wait in the write-ahead log beside the file.
        if os.path.exists(path + "-wal"):
            shutil.copyfile(path + "-wal", copy + "-wal")
        try:
            with contextlib.closing(sqlite3.connect(copy)) as db:
                db.text_factory = lambda b: b.decode("utf-8", "replace")
                tables = {r[0] for r in db.execute("select name from sqlite_master")}
                if "moz_historyvisits" in tables:
                    # 4 and 8 are frames inside pages, 7 downloads, 9 reloads.
                    rows = db.execute(
                        "select v.visit_date/1e6, p.url, p.title from moz_historyvisits v "
                        "join moz_places p on p.id=v.place_id where v.visit_type not in (4,7,8,9)")
                    return _visits(rows, "firefox")
                if "visits" in tables and "urls" in tables:
                    # Chrome counts from 1601; 3 and 4 are frames, 8 a reload.
                    rows = db.execute(
                        "select v.visit_time/1e6-11644473600, u.url, u.title from visits v "
                        "join urls u on u.id=v.url where (v.transition & 255) not in (3,4,8)")
                    return _visits(rows, "chrome")
                if "history_visits" in tables:
                    rows = db.execute(
                        "select v.visit_time+978307200, i.url, v.title from history_visits v "
                        "join history_items i on i.id=v.history_item")
                    return _visits(rows, "safari")
                if "LOOKUPS" in tables:
                    rows = db.execute(
                        "select l.timestamp/1000.0, coalesce(nullif(w.stem,''), w.word), l.usage "
                        "from LOOKUPS l join WORDS w on w.id=l.word_key")
                    return [Event(t, "word", w, context=(u or "").strip(), source="kindle")
                            for t, w, u in rows if w and t]
        except sqlite3.Error as e:
            raise Unreadable(f"That database could not be read ({e}). Close the program it belongs "
                             "to and try again.") from None
    raise Unreadable("This is a database, but not a history I know.")


def _visits(rows, source):
    return [e for t, url, title in rows if t and url for e in [visit(t, url, title or "", source)] if e]


# ---- what an address says about what was asked

SEARCH = [(r"(^|\.)google\.[a-z.]+$", "/search", "q"), (r"(^|\.)bing\.com$", "/search", "q"),
          (r"(^|\.)duckduckgo\.com$", "/", "q"), (r"(^|\.)ecosia\.org$", "/search", "q"),
          (r"(^|\.)startpage\.com$", "/", "query"), (r"(^|\.)qwant\.com$", "/", "q"),
          (r"^search\.brave\.com$", "/search", "q"), (r"(^|\.)search\.yahoo\.com$", "/search", "p"),
          (r"(^|\.)yandex\.[a-z.]+$", "/search", "text"), (r"^kagi\.com$", "/search", "q"),
          (r"(^|\.)perplexity\.ai$", "/search", "q")]
WORD_IN_QUERY = [(r"(^|\.)dict\.cc$", "s"), (r"^translate\.google\.[a-z.]+$", "text"),
                 (r"(^|\.)linguee\.[a-z.]+$", "query"), (r"(^|\.)pons\.com$", "q")]
WORD_IN_PATH = [(r"(^|\.)wiktionary\.org$", r"^/wiki/([^/:]+)$"),
                (r"(^|\.)merriam-webster\.com$", r"^/(?:dictionary|thesaurus)/([^/]+)$"),
                (r"(^|\.)cambridge\.org$", r"/dictionary/[^/]+/([^/]+)$"),
                (r"(^|\.)collinsdictionary\.com$", r"/dictionary/[^/]+/([^/]+)$"),
                (r"(^|\.)dictionary\.com$", r"^/browse/([^/]+)$"),
                (r"(^|\.)oxfordlearnersdictionaries\.com$", r"/definition/[^/]+/([^/]+?)(?:_\d)?$"),
                (r"(^|\.)duden\.de$", r"^/rechtschreibung/([^/]+)$"),
                (r"(^|\.)wordreference\.com$", r"^/(?:[a-z]{4}|definition)/([^/]+)$"),
                (r"(^|\.)leo\.org$", r"^/[a-z]+-[a-z]+/([^/]+)$"),
                (r"(^|\.)linguee\.[a-z.]+$", r"/translation/([^/]+)\.html$")]


def visit(t, url, title, source):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    query = parse_qs(parts.query)
    for pattern, path, key in SEARCH:
        if key in query and parts.path.startswith(path) and re.search(pattern, host):
            return Event(t, "search", query[key][0].strip()[:300], url, source=source)
    for pattern, key in WORD_IN_QUERY:
        if key in query and re.search(pattern, host) and len(query[key][0].split()) <= 4:
            return Event(t, "word", query[key][0].strip(), url, source=source)
    for pattern, path in WORD_IN_PATH:
        if re.search(pattern, host) and (m := re.search(path, parts.path)):
            return Event(t, "word", unquote(m[1]).replace("_", " ").replace("+", " "), url,
                         source=source)
    return Event(t, "page", " ".join(title.split())[:300], url, source=source)


# ---- KOReader, and the exports people can ask for

def _koreader(text):
    events = []
    seen = set()
    for block in re.findall(r"\{[^{}]*\}", text):
        time = re.search(r'\["time"\]\s*=\s*(\d+)', block)
        word = re.search(r'\["word"\]\s*=\s*"((?:[^"\\]|\\.)*)"', block)
        if time and word and (time[1], word[1]) not in seen:
            seen.add((time[1], word[1]))
            events.append(Event(int(time[1]), "word", re.sub(r"\\(.)", r"\1", word[1]),
                                source="koreader"))
    if not events:
        raise Unreadable("This KOReader file holds no looked-up words. The history may be switched "
                         "off under Search, Dictionary settings.")
    return events


def _zip(path):
    events = []
    try:
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                base = os.path.basename(info.filename)
                if re.fullmatch(r"(conversations(-\d+)?|MyActivity|My Activity|History|"
                                r"BrowserHistory)\.json", base) and info.file_size < 1_500_000_000:
                    with contextlib.suppress(Unreadable, ValueError):
                        events += _json(json.loads(z.read(info)))
    except zipfile.BadZipFile:
        raise Unreadable("This zip file is damaged. Download it once more.") from None
    if not events:
        raise Unreadable("No history in this zip. Google hands out My Activity as HTML unless you "
                         "choose JSON; choose JSON and ask for it again.")
    return events


def _iso(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def _json(data):
    if isinstance(data, dict) and "Browser History" in data:
        return _visits(((r.get("time_usec", 0) / 1e6, r.get("url"), r.get("title"))
                        for r in data["Browser History"]), "google")
    rows = data if isinstance(data, list) else []
    events = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if "titleUrl" in row and "time" in row:
            event = visit(_iso(row["time"]), row["titleUrl"], "", "google")
            if event and event.kind != "page":
                events.append(event)
        elif isinstance(row.get("mapping"), dict):
            events += _chatgpt(row["mapping"])
        elif isinstance(row.get("chat_messages"), list):
            events += _claude(row["chat_messages"])
    if not events:
        raise Unreadable("I can read this file but find no questions or searches in it.")
    return events


QUESTION = 160  # longer messages to an AI are tasks, not something one forgot


def _chatgpt(mapping):
    def said(node):
        message = (node or {}).get("message") or {}
        parts = (message.get("content") or {}).get("parts") or []
        return ((message.get("author") or {}).get("role"), message.get("create_time"),
                "\n".join(p for p in parts if isinstance(p, str)).strip())
    for node in mapping.values():
        role, t, text = said(node)
        if role == "user" and t and 0 < len(text) <= QUESTION:
            answer = ""
            while node and not answer and node.get("children"):
                node = mapping.get(node["children"][-1])
                role, _, reply = said(node)
                if role == "user":
                    break
                answer = reply if role == "assistant" else ""
            yield Event(t, "ask", text, context=answer, source="chatgpt")


def _claude(messages):
    for message, following in zip(messages, messages[1:] + [{}]):
        text = (message.get("text") or "").strip()
        if message.get("sender") == "human" and 0 < len(text) <= QUESTION:
            yield Event(_iso(message["created_at"]), "ask", text,
                        context=(following.get("text") or "").strip(), source="claude")
