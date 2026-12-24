"""Visitor side: fetches a URL and, when a gate asks, proves an output to get in."""
import base64
import json

from . import config
from .admission import AdmissionError, Terms, prove
from .chain import SETTLED, Chain
from .gate import ADMIT_PATH, PASS_HEADER
from .net import origin_of, request
from .units import xmr
from .wallet import Wallet

MAX_SHOWN = 60_000  # characters of a body handed to the model
# Blocks of slack, because the gate's daemon may be a little ahead of or behind ours.
SLACK = 2


class VisitError(RuntimeError):
    pass


class Visitor:
    def __init__(self):
        self.passes = {}  # origin -> (pass, member, crowd, rules)
        self.file = config.home() / "visitor.json"

    def _remembered(self):
        """origin -> which output it knows us by, and the highest minimum proven with it."""
        return json.loads(self.file.read_text()) if self.file.exists() else {}

    def visit(self, url, method="GET", headers=None, body=None):
        origin, headers = origin_of(url), dict(headers or {})
        data = body.encode() if body is not None else None
        proxy = config.socks()

        def send():
            known = self.passes.get(origin)
            extra = {PASS_HEADER: known[0]} if known else {}
            return request(method, url, {**headers, **extra}, data, proxy)

        answer = send()
        if answer.status == 401 and answer.headers.get("www-authenticate") == "RingPass":
            self.passes.pop(origin, None)
            self._enter(origin, answer.body, proxy)
            answer = send()
        shown = {"status": answer.status, "headers": answer.headers,
                 "route": "socks" if proxy else "direct: the service sees this machine's address"}
        try:
            text = answer.body.decode()
            shown["body"] = text[:MAX_SHOWN]
            shown["truncated"] = answer.truncated or len(text) > MAX_SHOWN
        except UnicodeDecodeError:
            shown["body_base64"] = base64.b64encode(answer.body[:MAX_SHOWN // 2]).decode()
            shown["truncated"] = answer.truncated or len(answer.body) > MAX_SHOWN // 2
        if origin in self.passes:
            _, member, crowd, rules = self.passes[origin]
            shown["ringpass"] = {"member": member, "crowd": crowd, "rules_of_the_service": rules}
        return shown

    def _enter(self, origin, body, proxy):
        try:
            offer = json.loads(body)
            terms, nonce = Terms(**offer["terms"]), bytes.fromhex(offer["nonce"])
            rules = str(offer.get("rules", ""))[:2000]
        except (KeyError, TypeError, ValueError) as error:
            raise VisitError(f"{origin} sent terms that make no sense: {error}") from error
        if terms.audience != origin:
            raise VisitError(f"{origin} asked for a proof made out to {terms.audience}. That would "
                             "let it enter there as you, so nothing was sent.")
        coin, bucket, crowd, chain, wallet = self._choose(terms)
        try:
            proof = prove(terms, nonce, bucket.number, bucket.ring, wallet.secret(coin, chain))
        except AdmissionError as error:
            raise VisitError(f"could not make the proof: {error}") from error
        message = {"nonce": offer["nonce"], "bucket": bucket.number,
                   "proof": base64.b64encode(proof).decode()}
        # Remember before sending: the gate learns the minimum even if its answer gets lost.
        self._remember(origin, coin, terms)
        answer = request("POST", origin + ADMIT_PATH, {"Content-Type": "application/json"},
                         json.dumps(message).encode(), proxy)
        try:
            result = json.loads(answer.body)
        except ValueError:
            result = {}
        if answer.status != 200 or not isinstance(result.get("pass"), str):
            reason = {k: result[k] for k in ("error", "reason", "member") if k in result}
            raise VisitError(f"{origin} refused admission ({answer.status}): {reason}. No other "
                             "output was tried.")
        self.passes[origin] = (result["pass"], str(result.get("member")), crowd, rules)

    def _remember(self, origin, coin, terms):
        known = self._remembered()
        known[origin] = {"output": coin.index, "min_atomic": terms.min_atomic}
        self.file.write_text(json.dumps(known, indent=1))

    def _choose(self, terms):
        """The output this origin already knows us by while it qualifies, else the newest."""
        chain = Chain(config.daemon_url())
        wallet = Wallet(config.wallet_url(), config.wallet_login())
        known = self._remembered().get(terms.audience)
        tip = chain.tip()
        coins = [coin for coin in wallet.coins() if coin.amount >= terms.min_atomic
                 and tip - terms.window <= coin.height <= tip - SETTLED]
        coins.sort(key=lambda coin: (not known or coin.index != known["output"], -coin.index))
        problems = []
        for coin in coins:
            if known and coin.index == known["output"] and terms.min_atomic > known["min_atomic"]:
                raise VisitError(
                    f"{terms.audience} raised its minimum from {xmr(known['min_atomic'])} to "
                    f"{xmr(terms.min_atomic)} XMR. Repeating that would reveal what your output is "
                    "worth, so nothing was sent.")
            number = coin.index // terms.bucket_size
            if (number + 1) * terms.bucket_size > chain.outputs_up_to(tip):
                problems.append("its bucket is still filling")
                continue
            bucket = chain.bucket(number, terms.bucket_size)
            if bucket.newest > tip - SETTLED - SLACK:
                problems.append("its bucket is not settled yet")
            elif bucket.oldest < tip - terms.window + SLACK:
                problems.append("its bucket is about to leave the window")
            elif (crowd := chain.crowd(bucket)) < config.min_crowd():
                problems.append(f"only {crowd} outputs of its bucket would hide it")
            else:
                return coin, bucket, crowd, chain, wallet
        raise VisitError(
            f"no output qualifies. {terms.audience} wants one of at least {xmr(terms.min_atomic)} "
            f"XMR created in the last {terms.window} blocks and at least {SETTLED + SLACK} blocks "
            f"deep. Outputs of the right size and age that fail otherwise: {problems or 'none'}. "
            "Sending that amount from the wallet to itself makes one; it costs only the fee.")

    def standing(self):
        """What the wallet could prove, without naming any output."""
        chain = Chain(config.daemon_url())
        coins = Wallet(config.wallet_url(), config.wallet_login()).coins()
        tip = chain.tip()
        return {
            "chain_tip": tip,
            "outputs": [{"xmr": xmr(coin.amount), "age_blocks": tip - coin.height}
                        for coin in sorted(coins, key=lambda c: -c.height)[:50]],
            "known_to": sorted(self._remembered()),
            "route": "socks" if config.socks() else "direct",
            "min_crowd": config.min_crowd(),
        }
