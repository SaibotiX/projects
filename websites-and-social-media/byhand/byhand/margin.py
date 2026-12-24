"""Notes for the margin: what each line of a request or a reply says, in one breath, with its source."""

RFC = "https://www.rfc-editor.org/rfc/rfc"


def _rfc(number, section):
    return [f"RFC {number}, {section}", f"{RFC}{number}#section-{section}"]


FETCH = ["Fetch Metadata, W3C", "https://www.w3.org/TR/fetch-metadata/"]
HINTS = ["User-Agent Client Hints, WICG", "https://wicg.github.io/ua-client-hints/"]

METHODS = {
    "GET": ["Give me this. A GET should change nothing, so it may be repeated without fear.", _rfc(9110, "9.3.1")],
    "HEAD": ["Tell me about this, but do not send it.", _rfc(9110, "9.3.2")],
    "POST": ["Here is something for you to deal with; it is below the empty line.", _rfc(9110, "9.3.3")],
    "PUT": ["Store this at exactly this address.", _rfc(9110, "9.3.4")],
    "DELETE": ["Remove this.", _rfc(9110, "9.3.5")],
    "OPTIONS": ["What could I ask of you here?", _rfc(9110, "9.3.7")],
}
FIELDS = {
    "host": ["Which site is meant. Many sites can live at one number, and only this line tells them apart.", _rfc(9110, "7.2")],
    "user-agent": ["What the visitor says it is. Nobody checks it, and browsers name each other here for old reasons.", _rfc(9110, "10.1.5")],
    "accept": ["Kinds of content it would like, the best first. q=0.8 means: a little less gladly.", _rfc(9110, "12.5.1")],
    "accept-language": ["Languages its owner reads, in order of liking.", _rfc(9110, "12.5.4")],
    "accept-encoding": ["Ways of packing it can unpack. You type by hand, so you may ignore this.", _rfc(9110, "12.5.3")],
    "connection": ["Whether this line should stay up after the answer: keep-alive or close.", _rfc(9110, "7.6.1")],
    "cookie": ["Notes that you handed out earlier, shown to you again.", _rfc(6265, "4.2")],
    "referer": ["The page this visitor came from. The misspelling is part of the standard.", _rfc(9110, "10.1.3")],
    "origin": ["The site from which this was sent. A server uses it to refuse orders that come from a stranger's page.", ["Fetch Standard, WHATWG", "https://fetch.spec.whatwg.org/#origin-header"]],
    "authorization": ["Proof of who is asking. With Basic it is only name:password in another alphabet, readable by anybody.", _rfc(9110, "11.6.2")],
    "if-none-match": ["I still have the version with this mark. If it is the same, answer 304 and send nothing.", _rfc(9110, "13.1.2")],
    "if-modified-since": ["I have a copy from this time. Send yours only if it is newer.", _rfc(9110, "13.1.3")],
    "range": ["Only this piece, please, counted in bytes from 0.", _rfc(9110, "14.2")],
    "if-range": ["Only if nothing changed, send me the piece; otherwise send all of it.", _rfc(9110, "13.1.5")],
    "upgrade-insecure-requests": ["1 means: if you also have an address with https, I would rather go there.", ["Upgrade Insecure Requests, W3C", "https://www.w3.org/TR/upgrade-insecure-requests/#preference"]],
    "sec-fetch-dest": ["What it is wanted for: a whole page (document), a frame, an image, a script.", FETCH],
    "sec-fetch-mode": ["How it is asked for. navigate means that the window itself is going there.", FETCH],
    "sec-fetch-site": ["Whether the wish came from the same site, another one, or from the person directly (none).", FETCH],
    "sec-fetch-user": ["?1 means: a person really clicked or typed.", FETCH],
    "sec-ch-ua": ["The browser's name once more, in a tidier form. One entry is nonsense on purpose, so that servers do not get used to a fixed list.", HINTS],
    "sec-ch-ua-mobile": ["?1 would mean: a telephone.", HINTS],
    "sec-ch-ua-platform": ["The operating system it runs on.", HINTS],
    "dnt": ["Do not track me. Few sites ever obeyed.", ["Tracking Preference Expression, W3C (retired)", "https://www.w3.org/TR/tracking-dnt/"]],
    "sec-gpc": ["Do not sell or share my data.", ["Global Privacy Control, W3C", "https://www.w3.org/TR/gpc/"]],
    "priority": ["How urgent this is among the other things it asks for. u=0 is the most urgent.", _rfc(9218, "4")],
    "pragma": ["An older way of saying: no stored copies.", _rfc(9111, "5.4")],
    "idempotency-key": ["A mark for this one order. If you see it twice, it is the same order.", ["IETF draft", "https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/"]],
    "content-type": ["What the part below the empty line is, and in which alphabet table it is written.", _rfc(9110, "8.3")],
    "content-length": ["How many bytes follow the empty line. The other side counts.", _rfc(9110, "8.6")],
    "transfer-encoding": ["chunked means: it comes in parcels, each with its size in front.", _rfc(9112, "6.1")],
    "content-language": ["The language this is written in.", _rfc(9110, "8.5")],
    "content-range": ["Which piece this is, and how long the whole is.", _rfc(9110, "14.4")],
    "content-disposition": ["attachment means: save it, do not show it. The file name is only a suggestion.", _rfc(6266, "4")],
    "content-security-policy": ["What this page is allowed to load and run. The browser enforces it.", ["CSP Level 3, W3C", "https://www.w3.org/TR/CSP3/"]],
    "location": ["Where to go instead.", _rfc(9110, "10.2.2")],
    "refresh": ["Ask again after so many seconds, here or at another address.", ["HTML Standard", "https://html.spec.whatwg.org/multipage/document-lifecycle.html#the-refresh-header"]],
    "retry-after": ["Do not come back before so many seconds, or before this date.", _rfc(9110, "10.2.3")],
    "set-cookie": ["Keep this note and show it to me every time. Max-Age says for how many seconds.", _rfc(6265, "4.1")],
    "cache-control": ["How long a copy may be kept, and by whom. In a request, no-cache means: ask the server, do not trust a copy.", _rfc(9111, "5.2")],
    "etag": ["A mark for exactly this version.", _rfc(9110, "8.8.3")],
    "vary": ["The answer depends on these lines of the request, so a stored copy may not fit everybody.", _rfc(9110, "12.5.5")],
    "www-authenticate": ["Show me who you are, and in this way.", _rfc(9110, "11.6.1")],
    "referrer-policy": ["What the browser may tell the next site about this page.", ["Referrer Policy, W3C", "https://www.w3.org/TR/referrer-policy/"]],
}
STATUS = {
    "200": ["Here it is.", _rfc(9110, "15.3.1")],
    "201": ["Done, and something new exists now.", _rfc(9110, "15.3.2")],
    "204": ["Done, and there is nothing to show.", _rfc(9110, "15.3.5")],
    "206": ["Here is the piece you asked for.", _rfc(9110, "15.3.7")],
    "301": ["Moved for ever. Do not ask here again.", _rfc(9110, "15.4.2")],
    "302": ["For now, look over there.", _rfc(9110, "15.4.3")],
    "303": ["Taken care of. Go and see the result over there, with GET.", _rfc(9110, "15.4.4")],
    "304": ["What you have is still right.", _rfc(9110, "15.4.5")],
    "307": ["For now, bring exactly this over there.", _rfc(9110, "15.4.8")],
    "308": ["For ever, bring exactly this over there.", _rfc(9110, "15.4.9")],
    "400": ["I do not understand your letter.", _rfc(9110, "15.5.1")],
    "401": ["Who are you? Come again with a name and a password.", _rfc(9110, "15.5.2")],
    "402": ["Kept for later use since the nineties, and still so.", _rfc(9110, "15.5.3")],
    "403": ["I understood you, and the answer is no.", _rfc(9110, "15.5.4")],
    "404": ["There is nothing here, or I will not say that there is.", _rfc(9110, "15.5.5")],
    "405": ["Not in this way. The line Allow says how.", _rfc(9110, "15.5.6")],
    "408": ["You took too long to finish your letter.", _rfc(9110, "15.5.9")],
    "410": ["It was here, it is gone, and it will not come back.", _rfc(9110, "15.5.11")],
    "418": ["A teapot, from an April Fools' standard of 1998. The number is now kept unused because of it.", _rfc(9110, "15.5.19")],
    "429": ["You ask too often.", _rfc(6585, "4")],
    "500": ["Something broke on my side, and I cannot say what.", _rfc(9110, "15.6.1")],
    "502": ["I am only the porter. The server behind me gave an answer that makes no sense.", _rfc(9110, "15.6.3")],
    "503": ["Not now: too busy, or closed for repairs.", _rfc(9110, "15.6.4")],
    "504": ["I am only the porter. The server behind me did not answer in time.", _rfc(9110, "15.6.5")],
}
EMPTY = ["The empty line. It ends the notes; whatever comes after it is the content.", _rfc(9112, "2.1")]
UNKNOWN = "No note in this margin. Lines that the other side does not know are ignored, so nothing breaks."


def for_reading():
    return {"methods": METHODS, "fields": FIELDS, "status": STATUS, "empty": EMPTY, "unknown": UNKNOWN}
