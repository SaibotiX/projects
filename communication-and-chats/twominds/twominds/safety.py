"""Questions no purse may stand behind, and words nobody may send. A net with holes, not a guard:
the report button and the host are the rest of it."""

import re

_LIFE = re.compile(
    r"\b(kill(ing)? (myself|yourself|urself)|kys|suicid\w*|end(ing)? my (own )?life|"
    r"(hurt|harm|cut)(ing|ting)? (myself|yourself)|self.?harm\w*|(want|wanna) to die|"
    r"bring dich um|(mich|dich) umbringen|umbringen soll|selbstmord\w*|suizid\w*|"
    r"mir das leben nehmen|(mich|dich) (selbst )?verletzen|nicht mehr leben)\b",
    re.IGNORECASE,
)

HELP = (
    "This is not something to put to strangers with money in it. If you or someone you know may be "
    "in danger, please talk to a person now: your local emergency number, or a free helpline from "
    "findahelpline.com."
)


def about_life(*texts: str) -> bool:
    return any(_LIFE.search(text) for text in texts)
