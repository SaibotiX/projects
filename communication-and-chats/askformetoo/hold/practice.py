"""The practice hotline: a private line with a fast clock, on which the computer plays everybody else."""

import random
import secrets

from .line import DAY, HOUR, MINUTE

SPEED = 30                     # half a minute of holding passes in a second
COMPANY = "Office of Lost Umbrellas"
VOICE_AFTER = 62               # seconds until the visitor's own call is picked up
HOURS_QUESTION = "Are they open between Christmas and New Year?"
HOURS_VOICE = "We are closed until 2 January, but the box at the gate is emptied every day."
HANDLE_QUESTION = "Does a broken handle still count as an umbrella?"
SUGGESTED = {
    "Do I need the receipt to get my umbrella back?":
        "No receipt. They want to know the colour and one thing only the owner would know.",
    "How long do they keep a lost umbrella?":
        "Ninety days. After that it is lent out on rainy mornings.",
    HANDLE_QUESTION: "Yes, as long as it opens. If it does not open, it is a stick.",
}
OTHERWISE = "I asked. The voice said that is another department, and that they are on hold with it too."


def start(hotline, hour=None):
    line = hotline.open_line("practice " + secrets.token_hex(12), SPEED)
    now, at = hotline.now(line), line["id"]
    dice = random.Random(7)
    for _ in range(60):
        waited = min(95, max(3, dice.lognormvariate(3.3, 0.5))) * MINUTE
        answered = dice.random() < 0.75
        began = now - dice.uniform(1, 20) * DAY
        waited = waited if answered else waited * dice.uniform(0.2, 0.9)
        hotline.run(
            "INSERT INTO wait(line, token, name, bot, started, seen, state, picked, ended, waited, hour,"
            " keys) VALUES(?,?,?,1,?,?,?,?,?,?,?,?)", at, secrets.token_hex(16), "Earlier caller", began,
            began, "through" if answered else "left", began + waited if answered else None,
            began + waited, waited, dice.choice((9, 11, 13, 15, 15, 18)), "3-1" if answered else None)
    marta, tom, priya = (hotline.enter(line, COMPANY, already, None, name, 1)["wait"]
                         for name, already in (("Marta", 24), ("Old Tom", 11), ("Priya", 2)))
    question = hotline.run("INSERT INTO question(line, wait, text, at) VALUES(?,?,?,?)", at, marta,
                           "Can somebody else collect it for me?", now - 26 * HOUR)
    answer = hotline.run(
        "INSERT INTO answer(line, question, wait, text, at) VALUES(?,?,?,?,?)", at, question, marta - 1,
        "Yes, with a note from you. The note may be on a napkin.", now - 25 * HOUR)
    for wait, same in ((marta - 2, 1), (marta - 3, 1), (marta - 4, 0)):
        hotline.run("INSERT INTO heard VALUES(?,?,?)", answer, wait, same)
    return hotline.enter(line, COMPANY, 0, hour)


def play(hotline, token):
    """Lets the computer's callers do what is due by now."""
    me, line = hotline.who(token)
    seconds, at = hotline.clock() - line["created"], line["id"]
    bots = {b["name"]: b["id"] for b in hotline.rows(
        "SELECT id, name FROM wait WHERE line=? AND bot=1 AND name<>'Earlier caller'", at)}
    marta, tom, priya = bots["Marta"], bots["Old Tom"], bots["Priya"]

    def say(who, text):
        hotline.run("INSERT INTO chat(line, wait, text, at) VALUES(?,?,?,?)",
                    at, who, text, hotline.now(line))

    def ask(who, text):
        question = hotline.run("INSERT INTO question(line, wait, text, at) VALUES(?,?,?,?)",
                               at, who, text, hotline.now(line))
        hotline.run("INSERT INTO wants VALUES(?,?)", question, who)
        return question

    def tom_asks():
        hotline.run("INSERT INTO wants VALUES(?,?)", ask(tom, HOURS_QUESTION), priya)

    def marta_gets_through():
        now = hotline.now(line)
        hotline.run("UPDATE wait SET state='talking', picked=?, waited=?-started WHERE id=?",
                    now, now, marta)
        mine = hotline.rows("SELECT id FROM question WHERE line=? AND wait=? AND hidden=0", at, me["id"])
        for question in [q["id"] for q in mine] or [ask(priya, HANDLE_QUESTION)]:
            hotline.run("UPDATE question SET carrier=? WHERE id=?", marta, question)
        say(marta, "A voice! I am through. I will ask for you too.")

    def marta_answers():
        now = hotline.now(line)
        for q in hotline.rows("SELECT id, text FROM question WHERE carrier=?", marta):
            hotline.run("INSERT INTO answer(line, question, wait, text, at) VALUES(?,?,?,?,?)",
                        at, q["id"], marta, SUGGESTED.get(q["text"], OTHERWISE), now)
        hotline.run("UPDATE question SET carrier=NULL WHERE carrier=?", marta)
        hotline.run("UPDATE wait SET state='through', ended=? WHERE id=?", now, marta)

    script = (
        (3, lambda: say(marta, "Is it the pan flute for you as well? I have had it since breakfast.")),
        (9, tom_asks),
        (14, lambda: say(priya, "Same question as Tom. That is all I want to know.")),
        (26, marta_gets_through),
        (38, marta_answers),
        (48, lambda: say(tom, "If you get through before me, please ask mine. My tea is cold.")),
    )
    for due, act in script[line["stage"]:]:
        if seconds < due:
            break
        act()
        hotline.run("UPDATE line SET stage=stage+1 WHERE id=?", at)

    # The visitor asked for them: they thank and hang up.
    freed = hotline.row(
        "SELECT a.id, a.at FROM answer a JOIN question q ON q.id=a.question WHERE a.wait=? AND q.wait=?",
        me["id"], tom)
    if freed and hotline.now(line) - freed["at"] > 3 * SPEED:
        for who, thanks in ((tom, "Then I need not wait. Thank you, I am putting the kettle on again."),
                            (priya, "Oh, thank you! Hanging up.")):
            if hotline.row("SELECT 1 FROM wait WHERE id=? AND ended IS NULL", who):
                say(who, thanks)
                now = hotline.now(line)
                hotline.run("UPDATE wait SET state='left', ended=?, waited=?-started, settled_by=?"
                            " WHERE id=?", now, now, freed["id"], who)
    return {"suggested": list(SUGGESTED), "ringing": seconds >= VOICE_AFTER,
            "voice": {HOURS_QUESTION: HOURS_VOICE, **SUGGESTED}, "otherwise": "That is another department."}


def tidy(hotline):
    """Practice lines live for a day."""
    for line in hotline.rows("SELECT id FROM line WHERE speed<>1 AND created<?", hotline.clock() - DAY):
        hotline.run("DELETE FROM heard WHERE answer IN (SELECT id FROM answer WHERE line=?)", line["id"])
        for table in ("chat", "answer", "question", "wait"):
            hotline.run(f"DELETE FROM {table} WHERE line=?", line["id"])
        hotline.run("DELETE FROM line WHERE id=?", line["id"])
