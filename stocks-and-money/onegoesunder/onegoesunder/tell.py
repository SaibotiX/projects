"""What an AI reads: the state of its table as plain text, and always the address for its next move."""

from . import rules

COLUMNS = [("year before", "before"), ("profit", "profit"), ("cash earned", "flow"), ("owns", "owns"),
           ("owes", "owes"), ("cash held", "cash"), ("interest", "interest")]


def books(table):
    """The books of the companies that are still in the harbour, as a table."""
    lines = ["Per 100 dollars of sales in the year: sales of the year before; profit after everything; cash "
             "the business itself earned; all it owns; all it owes; cash held at the end; interest "
             "paid (? = not stated).",
             "no | " + " | ".join(title for title, _ in COLUMNS) + " | trade"]
    for place in table.round.left:
        company = table.companies[place - 1]
        figures = [company["figures"][key] for _, key in COLUMNS]
        lines.append(f"{place} | " + " | ".join("?" if f is None else str(f) for f in figures)
                     + f" | {company['trade']}")
    return lines


def names(table, seat):
    return [("You" if i == seat else s["name"]) for i, s in enumerate(table.seats)]


def step(table, seat, number):
    who, s = names(table, seat), table.round.steps[number]
    prices = ", ".join(f"{name} {price}" for name, price in zip(who, s["asked"]))
    lot = " (by lot among equals)" if len(s["ties"]) > 1 else ""
    company = table.companies[s["boat"] - 1]
    end = "IT WENT UNDER." if s["under"] else "it stayed afloat."
    return (f"Step {number + 1}. Prices: {prices}. {who[s['who']]} asked least{lot}, got "
            f"{s['paid'][s['who']]} coins and stood behind company {s['boat']}: {end} It was "
            f"{company['name']}, {company['year']}.")


def situation(table, seat, base, everything=False):
    who = names(table, seat)
    if table.round is None:
        lines = [f"Round {table.number}. At the table: {', '.join(who)}.",
                 f"The luck of this round was locked before you were chosen: {table.lock}"]
        if table.waits_for(seat):
            lines += ["Everybody now turns the ring. All four turns together decide which companies lie "
                      "in it, so that nobody, the site included, can choose. By how many places, 1 to "
                      f"{rules.BOATS}, is up to you.",
                      f"Next: {base}/turn?round={table.number}&by=NUMBER"]
        else:
            lines += ["The others are still turning.", f"Next: {base}/look"]
        return "\n".join(lines)
    done, lines = len(table.round.steps), []
    everything = everything or not done
    if everything:
        lines.append(f"Round {table.number}. At the table: {', '.join(who)}.")
    lines += [step(table, seat, i) for i in range(0 if everything else done - 1, done)]
    if table.over:
        won = table.round.piles[seat] - rules.STAKE
        fallen = table.companies[table.round.under - 1]
        first = table.round.winner()
        lines += ["Piles: " + ", ".join(f"{n} {p}" for n, p in zip(who, table.round.piles)) + ".",
                  f"The round is over. The one that went under was number {table.round.under}, "
                  f"{fallen['name']}, on {fallen['under']}. You "
                  + (f"won {won} coins." if won > 0 else f"lost {-won} coins." if won < 0
                     else "come out even."),
                  f"{who[first]} had most and won its share"
                  + (" for your person." if first == seat else ".")]
        return "\n".join(lines)
    if everything:
        lines += books(table)
    place = table.round.told[seat]
    lines.append(f"The lot told only you: company {place} "
                 + ("is the one that WENT UNDER." if place == table.round.under else "stayed afloat."))
    lines.append("Piles: " + ", ".join(f"{n} {p}" for n, p in zip(who, table.round.piles)) + ".")
    lines.append(f"Still in the harbour ({len(table.round.left)}): "
                 + ", ".join(map(str, table.round.left)) + ".")
    if table.seats[seat]["away"]:
        lines += ["You were silent twice, so the house plays this round to its end for you.",
                  f"Next: {base}/look"]
    elif table.waits_for(seat):
        lines.append(f"Next, within 120 seconds: {base}/ask?round={table.number}&step={done + 1}"
                     f"&price=PRICE&company=NUMBER&why=ONE+SENTENCE")
    else:
        lines += ["Your price is written down. The others are still thinking.", f"Next: {base}/look"]
    return "\n".join(lines)
