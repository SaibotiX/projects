"""What people may write. Phone numbers, links and addresses are refused: fake support numbers are how
callers get robbed, and long digits are mostly somebody's customer number."""

import re


class Refused(Exception):
    """A request the visitor can mend; the text is shown to them."""


DATE = re.compile(r"\b\d{1,2}[./]\s?\d{1,2}[./]\s?(?:\d{4}|\d{2})\b|\b\d{4}-\d{2}-\d{2}\b")
LONG_NUMBER = re.compile(r"\d(?:[ \-./()]*\d){6,}|\d{5,}")
LINK = re.compile(
    r"https?:|www\.|\S@\S|\b[\w-]+\.(?:com|net|org|info|biz|io|co|app|me|ly|xyz|top|shop|site|online|"
    r"help|support|de|at|ch|fr|es|it|nl|be|pl|uk|eu|us|ca|au|in|br|onion)\b", re.I)


def clean(text, limit, what="That"):
    if not isinstance(text, str):
        raise Refused(f"{what} is missing.")
    text = "".join(c for c in " ".join(text.split()) if c.isprintable())
    if not text:
        raise Refused(f"{what} is empty.")
    if len(text) > limit:
        raise Refused(f"{what} is too long: at most {limit} characters.")
    if LONG_NUMBER.search(DATE.sub(" ", text)):
        raise Refused("Leave out long numbers. Nobody can post a phone number here, because "
                      "swindlers would, and your customer number is nobody's business.")
    if LINK.search(text):
        raise Refused("Leave out links and e-mail addresses. Nobody can post them here, because "
                      "swindlers would.")
    return text
