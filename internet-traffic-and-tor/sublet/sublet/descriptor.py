"""Version 3 onion service descriptors: addresses, certificates, encoding and decoding.

Follows spec.torproject.org/rend-spec. A descriptor is signed by a throwaway key, and a certificate
signed by the address's blinded key vouches for that key up to a given hour. A lease is a set of
such certificates.
"""
import base64, hashlib, hmac, os, re, textwrap

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from . import ed25519

SIGNATURE_PREFIX = b"Tor onion service descriptor sig v3"
CERT_SIGNING_KEY = 8
PAD = 10000


class Invalid(Exception):
    pass


def b64(data):
    return base64.b64encode(data).decode()


def unb64(text):
    return base64.b64decode(text + "=" * (-len(text) % 4))


def address(pub):
    check = hashlib.sha3_256(b".onion checksum" + pub + b"\x03").digest()[:2]
    return base64.b32encode(pub + check + b"\x03").decode().lower() + ".onion"


def address_key(text):
    text = text.strip().lower().removesuffix(".onion")
    try:
        pub = base64.b32decode(text.upper())[:32]
    except ValueError:
        pub = b""
    if len(pub) != 32 or address(pub) != text + ".onion":
        raise Invalid(f"{text}.onion is not a valid onion address: its checksum fails")
    return pub


def subcredential(pub, blinded):
    credential = hashlib.sha3_256(b"credential" + pub).digest()
    return hashlib.sha3_256(b"subcredential" + credential + blinded).digest()


def cert_body(kind, expires, certified, signer):
    """An Ed25519 certificate without its signature; `expires` is Unix time, kept in whole hours."""
    return (bytes([1, kind]) + (expires // 3600).to_bytes(4, "big") + b"\x01" + certified
            + b"\x01\x00\x20\x04\x00" + signer)


def parse_cert(cert):
    if len(cert) != 140 or cert[0] != 1 or cert[39:44] != b"\x01\x00\x20\x04\x00":
        raise Invalid("unexpected certificate layout")
    return {"kind": cert[1], "expires": int.from_bytes(cert[2:6], "big") * 3600,
            "key": cert[7:39], "signer": cert[44:76], "valid": ed25519.verify(
                cert[44:76], cert[:76], cert[76:])}


def _armor(kind, data):
    return f"-----BEGIN {kind}-----\n" + "\n".join(textwrap.wrap(b64(data), 64)) + \
        f"\n-----END {kind}-----\n"


def _unarmor(text, keyword, kind):
    m = re.search(rf"^{keyword}\n-----BEGIN {kind}-----\n(.*?)\n-----END {kind}-----$",
                  text, re.M | re.S)
    if not m:
        raise Invalid(f"descriptor lacks {keyword}")
    return unb64(m[1].replace("\n", ""))


def _keys(blinded, subcred, counter, salt, label):
    out = hashlib.shake_256(blinded + subcred + counter.to_bytes(8, "big") + salt + label).digest(80)
    return Cipher(algorithms.AES(out[:32]), modes.CTR(out[32:48])), out[48:]


def _mac(key, salt, data):
    size = (32).to_bytes(8, "big")
    return hashlib.sha3_256(size + key + (16).to_bytes(8, "big") + salt + data).digest()


def _seal(plain, *context):
    salt = os.urandom(16)
    cipher, mac_key = _keys(*context[:3], salt, context[3])
    data = cipher.encryptor().update(plain)
    return salt + data + _mac(mac_key, salt, data)


def _open(blob, *context):
    salt, data, mac = blob[:16], blob[16:-32], blob[-32:]
    cipher, mac_key = _keys(*context[:3], salt, context[3])
    if not hmac.compare_digest(mac, _mac(mac_key, salt, data)):
        raise Invalid("descriptor does not decrypt for this address")
    return cipher.decryptor().update(data).rstrip(b"\0")


def encode(pub, cert, signing_key, counter, points):
    """A descriptor for address key `pub`. `points` come from decode(); none closes the address."""
    signer, blinded = ed25519.public(signing_key), parse_cert(cert)["signer"]
    expires = parse_cert(cert)["expires"]
    inner = "create2-formats 2\n"
    for p in points:
        inner += f"introduction-point {p['link']}\nonion-key ntor {p['onion_key']}\n"
        for line, keyword, old in (("", "auth-key", p["auth_cert"]),
                                   (f"enc-key ntor {p['enc_key']}\n", "enc-key-cert", p["enc_cert"])):
            body = cert_body(old[1], expires, old[7:39], signer)
            inner += f"{line}{keyword}\n" + _armor("ED25519 CERT", body
                                                   + ed25519.sign(signing_key, body))
    subcred = subcredential(pub, blinded)
    middle = f"desc-auth-type x25519\ndesc-auth-ephemeral-key {b64(os.urandom(32))}\n"
    for _ in range(16):
        middle += f"auth-client {b64(os.urandom(8)).rstrip('=')} " \
                  f"{b64(os.urandom(16)).rstrip('=')} {b64(os.urandom(16)).rstrip('=')}\n"
    middle += "encrypted\n" + _armor("MESSAGE", _seal(
        inner.encode(), blinded, subcred, counter, b"hsdir-encrypted-data"))
    raw = middle.rstrip("\n").encode()
    raw += b"\0" * (-len(raw) % PAD)
    outer = ("hs-descriptor 3\ndescriptor-lifetime 180\ndescriptor-signing-key-cert\n"
             + _armor("ED25519 CERT", cert) + f"revision-counter {counter}\nsuperencrypted\n"
             + _armor("MESSAGE", _seal(raw, blinded, subcred, counter,
                                       b"hsdir-superencrypted-data")))
    signature = ed25519.sign(signing_key, SIGNATURE_PREFIX + outer.encode())
    return outer + f"signature {b64(signature).rstrip('=')}\n"


def decode(pub, text):
    """Checks and opens a descriptor: who signed it, until when, and its introduction points."""
    text = text.replace("\r\n", "\n").strip("\n") + "\n"
    cert = parse_cert(_unarmor(text, "descriptor-signing-key-cert", "ED25519 CERT"))
    head, _, tail = text.rpartition("signature ")
    if cert["kind"] != CERT_SIGNING_KEY or not cert["valid"] or not ed25519.verify(
            cert["key"], SIGNATURE_PREFIX + head.encode(), unb64(tail.strip())):
        raise Invalid("descriptor signature is wrong")
    counter = int(re.search(r"^revision-counter (\d+)$", text, re.M)[1])
    blinded = cert["signer"]
    subcred = subcredential(pub, blinded)
    middle = _open(_unarmor(text, "superencrypted", "MESSAGE"), blinded, subcred, counter,
                   b"hsdir-superencrypted-data").decode()
    inner = _open(_unarmor(middle, "encrypted", "MESSAGE"), blinded, subcred, counter,
                  b"hsdir-encrypted-data").decode()
    points = []
    for part in re.split(r"^introduction-point ", inner, flags=re.M)[1:]:
        points.append({
            "link": part.split("\n", 1)[0],
            "onion_key": re.search(r"^onion-key ntor (\S+)", part, re.M)[1],
            "auth_cert": _unarmor(part, "auth-key", "ED25519 CERT"),
            "enc_key": re.search(r"^enc-key ntor (\S+)", part, re.M)[1],
            "enc_cert": _unarmor(part, "enc-key-cert", "ED25519 CERT")})
    return {"signing_key": cert["key"], "expires": cert["expires"], "blinded": blinded,
            "counter": counter, "points": points}
