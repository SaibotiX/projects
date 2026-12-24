"""Every page of the place, as text. No script, no picture from elsewhere, one request a page."""

import base64
import html
import io
import secrets
from datetime import date
from pathlib import Path

import segno

from . import tickets
from .place import FREE_DAYS, GRACE_DAYS, STRETCHES, TEXT, in_words, stretch_of
from .roads import ROADS, WHO

CSS = (Path(__file__).parent / "pages.css").read_text("utf-8")
BLOCK = 16384  # every page is filled up to a multiple of this, so its size does not say which it was
UNITS = {"days": 1, "weeks": 7, "months": 30.44, "years": 365.25}
SAID = {
    "note": "Your note is on its way. The keeper reads it, and it opens after two to sixteen days. The wait is there so "
            "that nobody can count back from it to your first day.",
    "note-own": "Your note is on the road.",
    "ask": "Your question goes ahead as soon as the keeper has read it. Answers will be under “My place”.",
    "ask-own": "Your question went ahead. Answers will be under “My place”.",
    "answer": "Thank you. The keeper reads your answer, then it goes back to whoever asked.",
    "answer-own": "Thank you. Your answer went back to whoever asked.",
    "report": "Thank you. The keeper will look at it. If two more people say the same, it is hidden at once.",
    "back": "Taken back. It is gone.",
    "came": "So it came. Your days stop here. You can still leave a note, and answer those who are waiting.",
    "away": "Your place is put away on this browser. The six words open it again.",
    "torn": "Your ticket is torn up.",
    "paid": "The practice coins are on their way. In a few seconds the time is added; load this page again.",
    "judged": "Done.",
}


def e(text):
    return html.escape(str(text), quote=True)


def paragraphs(text):
    return "".join(f"<p>{e(p)}</p>" for p in text.split("\n") if p.strip())


class Here:
    """What a page needs to know about where and for whom it is drawn."""

    def __init__(self, place, base="", key=None, record=None, said=None, money=None, tor=False):
        self.place, self.base, self.key, self.record = place, base, key, record
        self.said, self.money, self.tor = said, money, tor
        self.mark = tickets.form_mark(key) if key else ""

    def form(self, action, inside, quiet=False):
        hidden = f'<input type="hidden" name="mark" value="{self.mark}">' if self.mark else ""
        return f'<form method="post" action="{self.base}/{action}"{" class=in" if quiet else ""}>{hidden}{inside}</form>'

    def to(self, road, day=None):
        path = self.base if self.base else f"/r/{road}"
        return path if day is None else f"{path}/{day}"


def page(here, title, body):
    practice = ""
    if here.place.practice:
        desk = "" if here.base else '<button name="do" value="desk">be the keeper</button>'
        practice = (f'<form class="practice" method="post" action="{here.base}/practice">Practice, with worthless coins. The clock: '
                    '<button name="do" value="1">next day</button><button name="do" value="7">a week on</button>'
                    f'{desk}</form>')
    mine = "My place" if here.record else "I have been here"
    links = [f'<a href="{here.base}/mine">{mine}</a>', f'<a href="{here.base}/about">What this place knows</a>']
    if not here.base:
        links.insert(1, '<a href="/own">A road for your group</a>')
    told = f'<p class="told" role="status">{e(SAID[here.said])}</p>' if here.said in SAID else ""
    text = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head><body>{practice}<main><div class="top"><b>'
            f'<a href="{here.base or "/"}">Someone Ahead</a></b><nav>{"".join(links)}</nav></div>{told}{body}</main></body></html>')
    size = len(text.encode()) + 8  # and the marks of the comment that fills it
    fill = -size % BLOCK
    return text + "\n<!--" + secrets.token_hex(fill // 2 + 1)[:fill] + "-->"


# -- the open pages -----------------------------------------------------------------------------------------------


def home(here, diaries):
    options = "".join(f'<option value="{r}">{e(said)}</option>' for r, (_, _, said, *_) in ROADS.items())
    units = "".join(f"<option>{u}</option>" for u in UNITS)
    old, _, _ = diaries.near("scott", 12)
    roads = ""
    for name, (title, _, _, voices, _, ending) in ROADS.items():
        *first, last = [WHO[v][0] for v in voices]
        with_ = f"{', '.join(first)} and {last}" if first else last
        more = " Here people also see how long others had to wait." if ending else ""
        roads += (f'<li><a class="sign" href="/r/{name}">{e(title)}</a><p>With {e(with_)}, '
                  f'{sum(len(diaries.days(v)) for v in voices)} old pages.{more}</p></li>')
    return page(here, "Someone Ahead", f"""
<div class="post"><h1 class="sign">Someone was on this day before you</h1></div>
<p class="lead">After a death, a diagnosis or the last drink, people count the days. Say what happened and how long ago.
You get the page for exactly that day: what others wrote when they had come just as far, strangers like you, and people who kept a diary
200 years ago.</p>
<form class="card" method="get" action="/go"><label for="road">What happened?</label>
<select id="road" name="road">{options}</select>
<label for="ago">How long ago?</label><div class="row"><input id="ago" name="ago" inputmode="numeric" size="5" value="12" required>
<select name="unit" aria-label="days, weeks, months or years">{units}</select>
<button>Show me that day</button></div><p class="meta">No name, no account. Nothing is kept unless you ask for it.</p></form>
<h2>For example</h2><div class="card old"><p class="who"><b>Walter Scott</b>, twelve days after his wife died, 1826</p>
{paragraphs(old["text"].split("Mrs. M")[0].strip() + " …")}<p class="meta"><a href="/r/loss/12">Read day 12</a></p></div>
<h2>The roads</h2><ul class="roads">{roads}</ul>
<h2>Something else happened?</h2><p>A road can be opened for any group: people who lost their jobs on the same day, a clinic's
patients, the families of one ship. It gets an address that only you give out. <a href="/own">See how it works</a>.</p>""")


def day_page(here, road, day, diaries):
    record = here.record if here.record and here.record["road"] == road["id"] else None
    today = here.place.day(record) if record else None
    mine = record is not None and day == today
    notes = here.place.notes_near(road["id"], day)
    if mine and here.key:
        here.place.meet(here.key, notes)
    past = here.place.came_past(road["id"], day)
    many = f" At least {past} people who keep a place here have been on this day." if past else ""
    yours = " This is your today." if mine else ""
    body = (f'<div class="post"><h1 class="sign">Day {day}</h1><p class="sub"><a href="{here.to(road["id"])}">{e(road["title"])}</a>.'
            f'{yours}{many}</p></div>{strip(here, road, day, diaries)}')
    if today is not None and not mine:
        body += f'<p class="told">You are looking around. Your own day is <a href="{here.to(road["id"], today)}">day {today}</a>.</p>'
    if not road["open"]:
        body += (f'<p class="told">The time of this road has run out. It can be read for {GRACE_DAYS} days more, then it is erased. '
                 f'<a href="{here.base}/pay">Anyone can add time</a>.</p>')
    if road["ending"]:
        body += outlook(here, road, day)
    body += long_ago(here, road, day, diaries)
    body += strangers(here, road, day, notes)
    if mine and road["open"]:
        body += my_turn(here, road, record)
    elif not record and road["open"]:
        body += keep(here, road, day)
    if road["care"]:
        body += f'<p class="care">{e(road["care"])}</p>'
    return page(here, f"Day {day}. {road['title']}", body + foot())


def foot():
    return ('<footer><p><b>If today is too much:</b> talk to a person now. Your local emergency number, a doctor, someone you '
            'trust, or a crisis line; findahelpline.com lists them by country. This place is slow and cannot help in an '
            'hour of danger.</p></footer>')


def strip(here, road, day, diaries):
    old = {d for v in road["voices"] for d in diaries.days(v)}
    left = here.place.note_days(road["id"])
    cells = []
    for d in range(max(0, day - 3), max(0, day - 3) + 7):
        kind = "here" if d == day else "notes" if d in left else "has" if d in old else ""
        now = ' aria-current="page"' if d == day else ""
        cells.append(f'<a class="{kind}" href="{here.to(road["id"], d)}"{now}>{d}</a>')
    later = min((d for d in old | set(left) if d > day + 20), default=None)
    if later:
        cells.append(f'<a class="far" href="{here.to(road["id"], later)}">further on: day {later}</a>')
    return (f'<nav class="days" aria-label="Days">{"".join(cells)}</nav><p class="meta">Red line: notes by people here. '
            f'Brown line: pages from old diaries.</p>')


def long_ago(here, road, day, diaries):
    if not road["voices"]:
        return ""
    near, far = [], []
    reach = 3 + day // 12
    for voice in road["voices"]:
        found, before, after = diaries.near(voice, day)
        name, about, story, book, _ = WHO[voice]
        apart = found["day"] - day
        if abs(apart) > reach:
            far.append(f'{e(name)} wrote nothing near this day; the closest is '
                       f'<a href="{here.to(road["id"], found["day"])}">day {found["day"]}</a>.')
            continue
        when = "on this very day" if not apart else f"on day {found['day']}, the closest to yours"
        dated = f", {date.fromisoformat(found['date']):%-d %B %Y}" if found["date"] else ""
        near.append((abs(apart), f'<article class="card"><p class="who"><b>{e(name)}</b>, {when}{dated}</p><div class="old">'
                     f'{paragraphs(found["text"])}</div><details><summary>Who was this?</summary><p>{e(about)}. {e(story)}</p>'
                     f'<p class="meta">From “{e(book)}”, in the public domain. “…” marks what was left out.</p></details></article>'))
    near.sort(key=lambda n: n[0])
    text = "".join(card for _, card in near)
    if far:
        text += f'<p class="meta">{" ".join(far)}</p>'
    return f"<h2>From long ago</h2>{text}"


def stranger(here, road, row, line):
    example = " Example, written for the practice." if row["example"] else ""
    report = ""
    if here.key and here.record and here.record["road"] == road["id"]:
        report = here.form("report", f'<input type="hidden" name="thing" value="{row["id"]}"><button class="link">Report</button>', True)
    return f'<p class="note">{e(row["text"])}</p><div class="meta">{line}{example} {report}</div>'


def strangers(here, road, day, notes):
    text = "".join(f'<div class="card">{stranger(here, road, n, "Left on day " + str(n["day"]) + ".")}</div>' for n in notes)
    if not text:
        text = "<p>Nobody has left a note close to this day yet.</p>"
    talk = ""
    for asked, answers in here.place.talk(road["id"], stretch_of(day)):
        talk += (f'<div class="card">{stranger(here, road, asked, "Asked in " + in_words(asked["stretch"]) + ".")}'
                 + "".join(f'<hr>{stranger(here, road, a, "Answered from " + in_words(a["stretch"]) + ".")}' for a in answers) + "</div>")
    if talk:
        talk = f"<h2>Asked by people around this day</h2>{talk}"
    return f"<h2>From people on this road</h2>{text}{talk}"


def keep(here, road, day):
    if here.record:
        other = here.place.road(here.record["road"])
        return (f'<h2>Is this your day today?</h2><p>This browser holds your place on another road, “{e(other["title"]) if other else "gone"}”. '
                f'<a href="/mine">Put it away</a> first to keep a place here too.</p>')
    return (f'<h2>Is this your day today?</h2><div class="card"><p>Then keep your place. You get six words to write down. With them '
            f'you come back tomorrow to day {day + 1}, leave something for those behind you, and put a question to those ahead.</p>'
            + here.form("keep", f'<input type="hidden" name="road" value="{road["id"]}"><label for="day">My day today is</label>'
                        f'<div class="row"><input id="day" name="day" inputmode="numeric" size="6" value="{day}"><button>Keep my place'
                        f'</button></div>') + "</div>")


def my_turn(here, road, record):
    room = f'maxlength="{TEXT}" required'
    held = "" if road["own"] else (" The keeper reads it first. It opens after two to sixteen days, so that nobody can count back "
                                   "to your first day.")
    text = ('<h2>Leave something for whoever comes next</h2>' + here.form("note",
            f'<label for="note">What would you have wanted to read today?</label><textarea id="note" name="text" {room}></textarea>'
            f'<p class="meta">Up to {TEXT} characters. No names, no dates, no links.{held}</p><button>Leave it on day {here.place.day(record)}</button>'))
    if record["end"] is None:
        text += ('<h2>Ask someone further ahead</h2>' + here.form("ask",
                 f'<label for="ask">Your question</label><textarea id="ask" name="text" {room}></textarea><p class="meta">It is shown to '
                 f'people who are past your stretch of the road ({in_words(stretch_of(here.place.day(record)))}). They see the stretch, not '
                 f'your day.</p><button>Send it ahead</button>'))
    behind = here.place.asked_behind(record)
    if behind:
        text += "<h2>Someone behind you asks</h2>"
    for asked in behind:
        text += (f'<div class="card">{stranger(here, road, asked, "From " + in_words(asked["stretch"]) + ".")}'
                 + here.form("answer", f'<input type="hidden" name="thing" value="{asked["id"]}"><label for="a{asked["id"]}">Your answer</label>'
                             f'<textarea id="a{asked["id"]}" name="text" {room}></textarea><button>Answer</button>') + "</div>")
    return text


def outlook(here, road, day):
    seen = here.place.outlook(road["id"], day)
    head = f"<h2>How much longer?</h2>"
    if not seen:
        return head + ('<p>Too few people have been on this day to say anything honest about it. Each place that is kept here '
                       'makes the answer better.</p>')
    lines = []
    if seen["half"]:
        lines.append(f'<p>Of those who had waited {day} days like you, half had their answer by <span class="big">day {seen["half"]}</span>, '
                     f'so {seen["half"] - day} more days.</p>')
    else:
        lines.append(f'<p>Of those who had waited {day} days like you, fewer than half had an answer by day {seen["reach"]}, which is as '
                     f'far as enough people have been.</p>')
    for ahead, chance in seen["chances"].items():
        lines.append(f"<p>Within the next {ahead} days it came for {in_ten(chance)}.</p>")
    example = " These are made-up people, for the practice." if here.place.store.setting("examples") and not road["own"] else ""
    return (head + '<div class="card">' + "".join(lines) + f'<p class="meta">From at least {seen["people"]} people who waited this long. '
            f'Those still waiting are counted too, which many averages forget; they make waits look shorter than they are. Someone who '
            f'stopped coming back may have had an answer and not said so.{example}</p></div>')


def in_ten(chance):
    n = round(chance * 10)
    if chance < 0.02:
        return "almost nobody"
    if n == 0:
        return f"about {max(1, round(chance * 100))} in 100"
    return "nearly everybody" if n == 10 else f"about {n} in 10"


def road_page(here, road, diaries):
    body = f'<div class="post"><h1 class="sign">{e(road["title"])}</h1><p class="sub">Day 0 is {e(road["zero"])}.</p></div>'
    record = here.record if here.record and here.record["road"] == road["id"] else None
    if record:
        today = here.place.day(record)
        body += f'<p class="told">You are on <a href="{here.to(road["id"], today)}">day {today}</a>.</p>'
    else:
        units = "".join(f"<option>{u}</option>" for u in UNITS)
        body += (f'<form class="card" method="get" action="{here.base}/go"><input type="hidden" name="road" value="{road["id"]}">'
                 f'<label for="ago">How long ago was it?</label><div class="row"><input id="ago" name="ago" inputmode="numeric" size="5" required>'
                 f'<select name="unit" aria-label="days, weeks, months or years">{units}</select><button>Show me that day</button></div></form>')
    if not road["open"]:
        body += f'<p class="told">The time of this road has run out. <a href="{here.base}/pay">Add time</a>.</p>'
    if road["voices"]:
        body += "<h2>Who went before you, long ago</h2>"
    for voice in road["voices"]:
        name, about, story, book, _ = WHO[voice]
        days = diaries.days(voice)
        body += (f'<div class="card"><p class="who"><b>{e(name)}</b>, {e(about)}</p><p>{e(story)}</p><p class="meta">{len(days)} pages, '
                 f'day {days[0]} to day {days[-1]}. From “{e(book)}”.</p></div>')
    left = here.place.note_days(road["id"])
    every = sorted({d for v in road["voices"] for d in diaries.days(v)} | set(left))
    body += f"<h2>Every day that has a page</h2><p class=meta>Red line: notes by people here. Brown line: pages from old diaries.</p>"
    if not every:
        body += "<p>None yet. The first note makes the first page.</p>"
    months = {}
    for d in every:
        months.setdefault(d // 30, []).append(d)
    for month, days in months.items():
        cells = "".join(f'<a{" class=notes" if d in left else ""} href="{here.to(road["id"], d)}">{d}</a>' for d in days)
        opened = " open" if month < 3 else ""
        body += f'<details{opened}><summary>Days {month * 30} to {month * 30 + 29}</summary><div class="grid">{cells}</div></details>'
    if road["own"]:
        body += (f'<h2>About this road</h2><p>{until(here, road)} <a href="{here.base}/pay">Add time</a>, '
                 f'<a href="{here.base}/desk">for its keeper</a>.</p>')
    if road["care"]:
        body += f'<p class="care">{e(road["care"])}</p>'
    return page(here, road["title"], body + foot())


def until(here, road):
    days = (road["until"] - here.place.now()) / 86400
    return f"It has time for {days:.0f} more days." if days >= 1 else "Its time ends today." if days > 0 else "Its time has run out."


# -- a place of one's own on the road ----------------------------------------------------------------------------------


def words_page(here, road, day, words):
    return page(here, "Your six words", f"""<div class="post"><h1 class="sign">Write these six words down</h1></div>
<p class="words">{e(words)}</p><p>They bring you back to your day, tomorrow or in a year. They are shown only now, and nobody can
send them to you again: we do not know who you are.</p><p><a class="sign" href="{here.to(road["id"], day)}">I have written them down</a></p>""")


def back_page(here):
    road = here.place.road(here.record["road"]) if here.record else None
    if not road:
        return page(here, "Come back", '<div class="post"><h1 class="sign">Come back to your day</h1></div>' + here.form("back",
                    '<label for="words">Your six words</label><input id="words" name="words" size="44" autocomplete="off" required>'
                    '<br><button>Go to my day</button>') + "<p>No words yet? Find your day first, then choose “Keep my place”.</p>")
    record, base = here.record, here.base
    day = here.place.day(record)
    notes, asks = here.place.mine(record)
    stopped = record["end"] is not None
    body = (f'<div class="post"><h1 class="sign">You are on day {day}</h1><p class="sub">{e(road["title"])}.'
            f'{" Your answer came on this day." if stopped else ""}</p></div><p><a class="sign" href="{here.to(road["id"], day)}">Read today</a></p>')
    if road["ending"] and not stopped:
        body += (f'<h2>{e(road["ending"])}?</h2><p>Then say so: your days stop here, and those who still wait can see how long it took.</p>'
                 + here.form("came", f'<button>{e(road["ending"])}, on day {day}</button>'))
    body += "<h2>What you left</h2>"
    if not notes and not asks:
        body += "<p>Nothing yet. On the page for today there is room for a note.</p>"
    for n in notes:
        waits = n["opens"] - here.place.today()
        if not n["checked"]:
            state = "The keeper has not read it yet."
        elif waits > 0:
            state = "It has been read and opens in a while."
        elif n["met"] == 1:
            state = f"One person read it on their own day {n['day']}."
        elif n["met"]:
            state = f"{n['met']} people read it on their own day {n['day']}."
        else:
            state = f"It lies there. Nobody with a place here has come to day {n['day']} since."
        body += f'<div class="card"><p class="note">{e(n["text"])}</p><div class="meta">Day {n["day"]}. {state} {take_back(here, n)}</div></div>'
    for q, answers in asks:
        state = "The keeper has not read it yet." if not q["checked"] else "No answer yet." if not answers else ""
        body += (f'<div class="card"><p class="note">{e(q["text"])}</p><div class="meta">Your question. {state} {take_back(here, q)}</div>'
                 + "".join(f'<hr>{stranger(here, road, a, "Answered from " + in_words(a["stretch"]) + ".")}' for a in answers) + "</div>")
    body += ('<h2>Leave this browser</h2><p>Put your place away when others use this computer. Your words open it again.</p>'
             + here.form("away", "<button>Put it away</button>")
             + '<details><summary>Tear up my ticket for good</summary>' + here.form("forget",
             '<p>Nobody can undo this.</p><label><input type="checkbox" name="notes" value="1" checked>Erase my notes and questions too</label>'
             '<button>Tear it up</button>') + "</details>")
    return page(here, "My place", body)


def take_back(here, row):
    return here.form("takeback", f'<input type="hidden" name="thing" value="{row["id"]}"><button class="link">Take it back</button>', True)


# -- a road for a group ------------------------------------------------------------------------------------------------------


def own_page(here, price):
    voices = "".join(f'<li><label><input type="checkbox" name="voice" value="{v}">{e(ROADS[r][0])}: {e(WHO[v][0])}</label></li>'
                     for r in ROADS for v in ROADS[r][3])
    where = ("an address of its own inside the Tor network" if here.tor else
             "a secret address of its own (on the Tor network, an onion address that belongs to it alone)")
    return page(here, "A road for your group", f"""<div class="post"><h1 class="sign">A road for your group</h1></div>
<p class="lead">For people who share a day nobody else knows about: a clinic's patients, colleagues who were let go, a class that
moved abroad, families who wait for the same ship.</p>
<ul><li>It gets {where}. This place never lists it. Who does not have the address cannot find out that it exists.</li>
<li>Everyone keeps their own day. Nobody has to be there at the same time as the others.</li>
<li>You are its keeper: you can remove what does not belong there. Notes open at once.</li></ul>
<p>{FREE_DAYS} days are free. After that <b>{e(price)} for 30 days</b>, for the whole group and not for each person, paid with Monero,
a digital coin that works like cash: no name, no account. Any sum buys the time it is worth, and anyone in the group can add some.
Everything else on this site is free.</p>
<h2>Open one</h2>{here.form("own", f'''<label for="title">What is it called?</label><input id="title" name="title" size="40" maxlength="60" required>
<label for="ending">Is there an end you wait for? Leave empty if not.</label><input id="ending" name="ending" size="40" maxlength="40"
placeholder="The ship came in"><fieldset style="border:0;padding:0;margin:1rem 0 0"><legend><b>Old diaries to walk along</b>, if any fit</legend>
<ul class="pick">{voices}</ul></fieldset><button>Open the road</button>''')}""")


def opened_page(here, road, address, words):
    return page(here, "Your road is open", f"""<div class="post"><h1 class="sign">Your road is open</h1><p class="sub">{e(road["title"])}</p></div>
<h2>Its address, for your group</h2><p class="addr">{e(address)}</p><p>Give it only to those it is for. Whoever has it can read and write there.</p>
<h2>Six words, only for you</h2><p class="words">{e(words)}</p><p>They make you the keeper: with them you remove what does not belong.
Write both down. They are shown only now.</p><p><a class="sign" href="{e(address)}">Go there</a></p>""")


def pay_page(here, road, bill):
    body = (f'<div class="post"><h1 class="sign">Add time to this road</h1><p class="sub">{e(road["title"])}. {until(here, road)}</p></div>'
            f'<p><b>{e(here.money.price)}</b> buy 30 days for the whole group. Half as much buys half the time, and a payment that comes late '
            f'still counts. Nothing is lost.</p>')
    if not bill:
        return page(here, "Add time", body + f'<p class="told">{e(here.money.trouble)}</p>')
    picture = io.BytesIO()
    segno.make("monero:" + bill["address"], error="m").save(picture, kind="png", scale=5, border=2)
    code = base64.b64encode(picture.getvalue()).decode()
    coming = f'<p class="told">{e(bill["coming"])} is on its way and counts as soon as it is confirmed.</p>' if bill["coming"] else ""
    paid = "".join(f"<li>{e(p)}</li>" for p in bill["paid"])
    practice = ""
    if here.place.practice:
        practice = ("<h2>Practice</h2><p>There is a purse with worthless coins on this computer. Pay from it:</p>" + here.form("purse",
                    '<button name="part" value="1">30 days</button> <button name="part" value="0.1">3 days</button>'))
    return page(here, "Add time", f"""{body}{coming}<h2>Send it here</h2><p>Open a Monero wallet and send any sum to this address. It belongs to this
road alone and stays good.</p><p class="addr">{e(bill["address"])}</p><img class="qr" alt="The same address as a square code" src="data:image/png;base64,{code}">
{practice}<h2>Paid so far</h2>{f"<ul>{paid}</ul>" if paid else "<p>Nothing yet.</p>"}""")


def desk_page(here, road, items):
    name = road["title"] if road else "the open roads"
    body = f'<div class="post"><h1 class="sign">The keeper’s desk</h1><p class="sub">For {e(name)}.</p></div>'
    body += ("<p>Read, then keep it or take it away. You are not told on which day a note was left, because you could count back to "
             "somebody’s first day. Take away: selling, contact details, names, advice that can hurt, cruelty.</p>" if not road else
             "<p>Everything on this road. Take away what does not belong here.</p>")
    if not items:
        body += "<p><b>Nothing waits for you.</b></p>"
    for kind, row in items:
        asked = ""
        if kind == "answer":
            q = here.place.store.one("SELECT text FROM question WHERE id=?", row["question"])
            asked = f'<p class="meta">To the question: {e(q["text"])}</p>' if q else ""
        state = f"Reported {row['reports']} times." if row["reports"] else "" if row["checked"] else "New."
        where = f"{e(ROADS[row['road']][0])}. " if not road else ""
        body += (f'<div class="card">{asked}<p class="note">{e(row["text"])}</p><div class="meta">{kind.capitalize()}. {where}{state} '
                 + here.form("judge", f'<input type="hidden" name="thing" value="{row["id"]}"><button class="quiet" name="word" value="keep">Keep</button> '
                             f'<button class="quiet" name="word" value="remove">Take away</button>', True) + "</div></div>")
    if road:
        body += ('<details><summary>Close this road and erase everything on it</summary>' + here.form("close",
                 "<p>Nobody can undo this, and time that was paid is lost.</p><button>Erase the road</button>") + "</details>")
    return page(here, "The keeper’s desk", body)


def desk_door(here):
    return page(here, "The keeper’s desk", '<div class="post"><h1 class="sign">The keeper’s desk</h1></div>' + here.form("enter",
                '<label for="words">The keeper’s six words</label><input id="words" name="words" size="44" autocomplete="off" required><br><button>Sit down</button>'))


def about_page(here):
    own = """<h2>On this road</h2><p>It belongs to a group. Its notes open at once and nobody reads them first, so whoever
knows the others here can guess who wrote what, and when. Its keeper can remove things.</p>""" if here.base else """<h2>The open roads and the roads of groups</h2><p>On the seven open roads a keeper reads every text before it
appears. On a road of a group nobody does; its own keeper can remove things.</p>"""
    return page(here, "What this place knows", f"""<div class="post"><h1 class="sign">What this place knows about you</h1></div>
<h2>If you only read</h2><p>Nothing is written down: no visit, no page, no address. Over the Tor network we could not even see where
you are, and whoever runs your Wi-Fi sees that you use Tor and not that you came here. Every page is filled up to one of a few sizes, so its
size does not say which it was.</p>
<h2>If you keep a place</h2><p>Your road, your first day and the list of your notes lie in an envelope that only your six words open.
On our disk it is a block of noise. Nobody, we included, can look up whose note is whose.</p>
<p>In plain view lie the notes themselves, with their day and road; how many people came how far on each road, as totals; and the month in
which an envelope was last opened. Three years later it is thrown away.</p>
<h2>What you should know all the same</h2><ul><li>While you use your words here, the program holds them for a moment. Someone who runs this place and
changes the program could read along. You have to trust the keeper not to, or use it over Tor and give away nothing.</li>
<li>A name, a town or a date in your note tells more than we can hide. So does a way of writing that a friend knows.</li>
<li>Notes on the open roads open after two to sixteen days, and questions show only a stretch of the road, so that nobody can count back to
your day 0.</li><li>Nobody here is checked. A stranger can be wrong, or lie.</li></ul>
<h2>The old diaries</h2><p>The day is counted from the date the writer put on the page, or, for the baby, from the age in the book. The books are
free of copyright and come from Project Gutenberg. A list of words sorted out pages with insults that were common then, and pages that
speak of suicide; it will have missed some. Long pages were shortened, which “…” shows, and footnotes left out.</p><h2>The numbers under “How much longer?”</h2><p>They come from people who keep a place here and say when their answer came. Those
who still wait are counted for as long as they were seen waiting.</p>{own}{foot()}""")


def trouble(here, message, text=""):
    kept = f'<h2>What you wrote</h2><p>Copy it, go back and change it.</p><textarea readonly>{e(text)}</textarea>' if text else ""
    return page(here, "That did not work", f'<div class="post"><h1 class="sign">That did not work</h1></div><p class="lead">{e(message)}</p>'
                f'<p><a href="{here.base or "/"}">To the start</a></p>{kept}')


def danger(here, road, day):
    return page(here, "Before you go", f"""<div class="post"><h1 class="sign">Please talk to someone today</h1></div>
<p class="lead">What you wrote sounds as if you may be in danger. This place answers in days. A person can answer now.</p>
<ul><li>Call your local emergency number, or go to the nearest hospital.</li><li>findahelpline.com lists people to call or write to, in
every country, free and at night too.</li><li>Tell one person near you exactly what you wrote here.</li></ul>
<p>Your text was taken in as you wrote it. <a href="{here.to(road, day)}">Back to day {day}</a>.</p>""")
