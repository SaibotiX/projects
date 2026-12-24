"""The post office: houses, seats and sealed boxes. It carries boxes and cannot open them.

Everything a member is answered is made from their own boxes and from what the whole house may see. That is what
keeps a hidden line hidden; see "For changes" in README.md before adding anything to an answer."""

import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque

DAY = 86400
FREE_DAYS = 30
PRACTICE_DAYS = 2
KEPT_DAYS = 180  # a house whose time ran out can be read this long before its boxes are thrown away
SEATS = 30
BOX = 24_000  # characters of one sealed box
BOXES = 6_000  # in one sending
PAGE = 400
HOUSES_AN_HOUR = 300
LIMITS = ((60, 90, 12_000), (3600, 1500, 60_000))  # seconds, sendings, boxes: for each member alone
TEXT = re.compile(r"[A-Za-z0-9_.-]+")


class Refused(Exception):
    def __init__(self, status, text):
        super().__init__(text)
        self.status = status


def digest(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def sealed(wish, name, longest=4000):
    value = wish.get(name)
    if not isinstance(value, str) or not 0 < len(value) <= longest or not TEXT.fullmatch(value):
        raise Refused(400, f"This request has no proper '{name}'. Load the page again.")
    return value


class Post:
    def __init__(self, store, clock=time.time):
        self._store, self._clock = store, clock
        self._sent = defaultdict(deque)  # (house, seat): (time, boxes)
        self._founded = deque()

    # without a key

    def found(self, wish):
        now = self._clock()
        while self._founded and self._founded[0] < now - 3600:
            self._founded.popleft()
        if len(self._founded) >= HOUSES_AN_HOUR:
            raise Refused(503, "Very many houses were opened in the last hour. Please try again in an hour.")
        self._founded.append(now)
        house, practice = secrets.token_urlsafe(9), bool(wish.get("practice"))
        until = now + (PRACTICE_DAYS if practice else FREE_DAYS) * DAY
        with self._store.together():
            self._store.run("INSERT INTO house (id, title, practice, made, until) VALUES (?,?,?,?,?)",
                            house, sealed(wish, "title"), practice, now, until)
            self._store.run("INSERT INTO seat (house, id, label, by, pass, card, locker) VALUES (?,1,?,1,?,?,?)", house,
                            sealed(wish, "label"), digest(sealed(wish, "pass")), sealed(wish, "card"), sealed(wish, "locker"))
        return {"house": house, "seat": 1}

    def join(self, wish):
        """An invitation works once. Whoever used it first holds the seat."""
        house, seat = str(wish.get("house")), wish.get("seat")
        changed = self._store.run(
            "UPDATE seat SET pass=?, card=?, locker=?, invite=NULL WHERE house=? AND id=? AND invite=? AND card IS NULL AND gone=0",
            digest(sealed(wish, "pass")), sealed(wish, "card"), sealed(wish, "locker"), house, seat, digest(sealed(wish, "invite")))
        if not changed:
            raise Refused(410, "This invitation was used already or replaced by a newer one. Ask whoever sent it for a new link.")
        return {"house": house, "seat": seat}

    # with a key

    def member(self, wish):
        row = self._store.one("SELECT * FROM seat WHERE house=? AND id=? AND gone=0", str(wish.get("house")), wish.get("seat"))
        if not row or not row["pass"] or not hmac.compare_digest(row["pass"], digest(str(wish.get("pass")))):
            raise Refused(403, "This key opens no seat. The house may have been closed, or you were taken off it.")
        return row

    def do(self, action, wish):
        acts = {"enter": self._enter, "look": self._look, "send": self._send, "takeback": self._take_back,
                "seat": self._add_seat, "invite": self._invite_again, "remove": self._remove, "close": self._close}
        if action not in acts:
            raise Refused(404, "There is nothing here by that name.")
        return acts[action](self.member(wish), wish)

    def _house(self, me):
        return self._store.one("SELECT title, practice, until FROM house WHERE id=?", me["house"])

    def _enter(self, me, _):
        return {"locker": me["locker"], **self._house(me)}

    def _seats(self, house):
        return self._store.all("SELECT id, label, by, card, gone FROM seat WHERE house=? ORDER BY id", house)

    def _look(self, me, wish):
        after = wish.get("after")
        if not isinstance(after, int) or after < 0:
            raise Refused(400, "Load the page again.")
        with self._store.together():
            mine = (me["house"], me["id"])
            # Numbered now, not when sent: a line taken back before it was fetched must leave no gap.
            waiting = self._store.all("SELECT id FROM box WHERE house=? AND receiver=? AND number IS NULL ORDER BY id", *mine)
            if waiting:
                last = self._store.one("SELECT MAX(number) AS n FROM box WHERE house=? AND receiver=?", *mine)["n"] or 0
                for number, row in enumerate(waiting, last + 1):
                    self._store.run("UPDATE box SET number=? WHERE id=?", number, row["id"])
            boxes = self._store.all("SELECT number, sealed FROM box WHERE house=? AND receiver=? AND number>? ORDER BY number LIMIT ?",
                                    *mine, after, PAGE)
        return {"now": int(self._clock() * 1000), "until": int(self._house(me)["until"]), "seats": self._seats(me["house"]),
                "boxes": [[b["number"], b["sealed"]] for b in boxes], "more": len(boxes) == PAGE}

    def _send(self, me, wish):
        boxes, batch, now = wish.get("boxes"), sealed(wish, "batch", 40), self._clock()
        if not isinstance(boxes, list) or not 0 < len(boxes) <= BOXES:
            raise Refused(413, "That is too much at once.")
        for box in boxes:
            if not (isinstance(box, list) and len(box) == 2 and isinstance(box[0], int) and isinstance(box[1], str)
                    and len(box[1]) <= BOX and TEXT.fullmatch(box[1])):
                raise Refused(400, "A line is too long. Shorten it, or send it in two.")
        if self._house(me)["until"] < now:
            raise Refused(402, "The time of this house has run out. You can read everything; to write, somebody pays under 'House'.")
        self._limit((me["house"], me["id"]), len(boxes), now)
        with self._store.together():
            here = {s["id"] for s in self._seats(me["house"]) if s["card"] and not s["gone"]}
            for receiver, text in boxes:
                if receiver in here:
                    self._store.run("INSERT INTO box (house, receiver, sender, batch, sealed) VALUES (?,?,?,?,?)",
                                    me["house"], receiver, me["id"], batch, text)
        return {"sent": True}

    def _limit(self, who, boxes, now):
        sent = self._sent[who]
        while sent and sent[0][0] < now - LIMITS[-1][0]:
            sent.popleft()
        for seconds, sendings, most in LIMITS:
            lately = [count for at, count in sent if at > now - seconds]
            if len(lately) >= sendings or sum(lately) + boxes > most:
                raise Refused(429, "You have sent a great deal in a short time. Wait a minute, then send it again.")
        sent.append((now, boxes))

    def _take_back(self, me, wish):
        """Removes the boxes nobody has fetched. The sender learns who already had theirs."""
        batch = sealed(wish, "batch", 40)
        with self._store.together():
            boxes = self._store.all("SELECT id, receiver, number FROM box WHERE house=? AND batch=? AND sender=?", me["house"], batch, me["id"])
            had = sorted({b["receiver"] for b in boxes if b["number"] and b["receiver"] != me["id"]})
            for box in boxes:
                if not box["number"] or (box["receiver"] == me["id"] and not had):
                    self._store.run("DELETE FROM box WHERE id=?", box["id"])
        return {"had": had}

    def _add_seat(self, me, wish):
        label, invite = sealed(wish, "label"), digest(sealed(wish, "invite"))
        with self._store.together():
            seats = self._seats(me["house"])
            if sum(not s["gone"] for s in seats) >= SEATS or len(seats) >= SEATS * 4:
                raise Refused(409, f"A house has room for {SEATS} people.")
            seat = seats[-1]["id"] + 1
            self._store.run("INSERT INTO seat (house, id, label, by, invite) VALUES (?,?,?,?,?)", me["house"], seat, label, me["id"], invite)
        return {"seat": seat}

    def _invite_again(self, me, wish):
        changed = self._store.run("UPDATE seat SET invite=?, by=? WHERE house=? AND id=? AND card IS NULL AND gone=0",
                                  digest(sealed(wish, "invite")), me["id"], me["house"], wish.get("who"))
        if not changed:
            raise Refused(409, "This person has joined already.")
        return {"seat": wish["who"]}

    def _remove(self, me, wish):
        who = wish.get("who")
        if who != me["id"] and me["id"] != 1:
            raise Refused(403, "Only whoever opened the house can take somebody off it.")
        if who == 1:
            raise Refused(409, "Whoever opened the house cannot leave it, only close it.")
        with self._store.together():  # the public card stays: old lines of whoever left can still be checked with it
            self._store.run("UPDATE seat SET gone=1, pass=NULL, locker=NULL, invite=NULL WHERE house=? AND id=?", me["house"], who)
            self._store.run("DELETE FROM box WHERE house=? AND receiver=?", me["house"], who)
        return {"gone": who}

    def _close(self, me, _):
        if me["id"] != 1:
            raise Refused(403, "Only whoever opened the house can close it.")
        with self._store.together():
            for table in ("box", "seat"):
                self._store.run(f"DELETE FROM {table} WHERE house=?", me["house"])
            self._store.run("DELETE FROM house WHERE id=?", me["house"])
        return {"closed": True}

    def sweep(self):
        """Throws away practice houses that are over, and what lay unread in an unpaid house for half a year."""
        now = self._clock()
        with self._store.together():
            for row in self._store.all("SELECT id, practice FROM house WHERE (practice=1 AND until<?) OR until<?", now, now - KEPT_DAYS * DAY):
                self._store.run("DELETE FROM box WHERE house=?", row["id"])
                if row["practice"]:
                    self._store.run("DELETE FROM seat WHERE house=?", row["id"])
                    self._store.run("DELETE FROM house WHERE id=?", row["id"])
