"""Roulette and blackjack, in whole chips. Every result follows from the seed of the evening, the word
the player cut the cards with and the number of the round, so it can be worked out again later."""

import hashlib
import hmac

RED = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
OUTSIDE = {
    "red": (1, lambda n: n in RED),
    "black": (1, lambda n: n > 0 and n not in RED),
    "even": (1, lambda n: n > 0 and n % 2 == 0),
    "odd": (1, lambda n: n % 2 == 1),
    "low": (1, lambda n: 1 <= n <= 18),
    "high": (1, lambda n: n >= 19),
    "dozen1": (2, lambda n: 1 <= n <= 12),
    "dozen2": (2, lambda n: 13 <= n <= 24),
    "dozen3": (2, lambda n: n >= 25),
    "column1": (2, lambda n: n > 0 and n % 3 == 1),
    "column2": (2, lambda n: n > 0 and n % 3 == 2),
    "column3": (2, lambda n: n > 0 and n % 3 == 0),
}


class Refused(Exception):
    """A move the table does not allow; the text is for the player."""


class Chance:
    def __init__(self, seed: str, word: str, number: int):
        self._key, self._text, self._count = bytes.fromhex(seed), f"{number}:{word}", 0

    def below(self, limit: int) -> int:
        while True:
            message = f"{self._count}:{self._text}".encode()
            self._count += 1
            value = int.from_bytes(hmac.digest(self._key, message, "sha256")[:8], "big")
            if value < 2**64 - 2**64 % limit:
                return value % limit


def promise(seed: str) -> str:
    return hashlib.sha256(bytes.fromhex(seed)).hexdigest()


def _odds(spot: str):
    if spot in OUTSIDE:
        return OUTSIDE[spot]
    if spot.isascii() and spot.isdigit() and str(int(spot)) == spot and int(spot) <= 36:
        return 35, lambda n: n == int(spot)
    raise Refused("There is no such place on the table.")


def roulette_gain(bets: dict[str, int], number: int) -> int:
    gain = 0
    for spot, stake in bets.items():
        pays, wins = _odds(spot)
        gain += stake * pays if wins(number) else -stake
    return gain


def check_bets(bets: object, hand: int, house: int) -> None:
    if not isinstance(bets, dict) or not bets:
        raise Refused("Put a chip on the table first.")
    if any(type(stake) is not int or stake < 1 for stake in bets.values()):
        raise Refused("A stake is a whole number of chips.")
    if sum(bets.values()) > hand:
        raise Refused("You do not hold that many chips.")
    if max(roulette_gain(bets, number) for number in range(37)) > house:
        raise Refused("If this wins, the house cannot pay it. Put down fewer chips, or spread them.")


def spin(chance: Chance) -> int:
    return chance.below(37)


def shuffled(chance: Chance) -> list[str]:
    deck = [rank + suit for suit in "SHDC" for rank in
            ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")]
    for i in range(51, 0, -1):
        j = chance.below(i + 1)
        deck[i], deck[j] = deck[j], deck[i]
    return deck


def total(cards: list[str]) -> tuple[int, bool]:
    """The value of a hand, and whether an ace counts eleven in it."""
    ranks = [card[:-1] for card in cards]
    value = sum(1 if r == "A" else 10 if r in "JQK" else int(r) for r in ranks)
    soft = "A" in ranks and value <= 11
    return value + 10 * soft, soft


def blackjack(deck: list[str], moves: list[str], stake: int) -> dict:
    """One hand from its start: the house stands on every 17, a blackjack pays 3 to 2."""
    deck = iter(deck)
    player, dealer = [next(deck), next(deck)], [next(deck), next(deck)]
    natural, bank_natural = total(player)[0] == 21, total(dealer)[0] == 21
    if natural or bank_natural:
        gain = 0 if natural and bank_natural else stake * 3 // 2 if natural else -stake
        return {"player": player, "dealer": dealer, "over": True, "gain": gain,
                "how": "push" if gain == 0 else "blackjack" if natural else "house blackjack"}
    over = False
    for move in moves:
        if move == "double":
            stake *= 2
        if move != "stand":
            player.append(next(deck))
        over = move != "hit" or total(player)[0] >= 21
    if not over:
        return {"player": player, "dealer": dealer, "over": False}
    mine = total(player)[0]
    if mine > 21:
        return {"player": player, "dealer": dealer, "over": True, "gain": -stake, "how": "bust"}
    while total(dealer)[0] < 17:
        dealer.append(next(deck))
    house = total(dealer)[0]
    gain = stake if house > 21 or mine > house else -stake if mine < house else 0
    how = "house bust" if house > 21 else "win" if gain > 0 else "lose" if gain < 0 else "push"
    return {"player": player, "dealer": dealer, "over": True, "gain": gain, "how": how}


def check_evening(log: dict) -> list[str]:
    """What is wrong with the record of an evening; an empty list means nothing is."""
    wrong = []
    if promise(log["seed"]) != log["promise"]:
        wrong.append("The seed is not the one promised before the first round.")
    hand = house = log["chips_each"]
    for number, one in enumerate(log["rounds"]):
        chance = Chance(log["seed"], log["word"], number)
        if one["game"] == "roulette":
            result = spin(chance)
            gain, same = roulette_gain(one["bets"], result), result == one["number"]
        else:
            played = blackjack(shuffled(chance), one["moves"], one["stake"])
            gain = played.get("gain")
            same = played["player"] == one["player"] and played["dealer"] == one["dealer"]
        if not same or gain != one["gain"]:
            wrong.append(f"Round {number + 1} does not follow from the seed.")
        hand, house = hand + one["gain"], house - one["gain"]
    if (hand, house) != (log["hand"], log["house"]):
        wrong.append("The piles at the end do not match the rounds.")
    return wrong
