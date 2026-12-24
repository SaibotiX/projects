"""Text cut into pages, and pages committed to and encrypted one by one."""

import hashlib
import secrets

from nacl import bindings as na
from nacl.exceptions import CryptoError

PAGE_CHARS = 2000
MAX_PAGES = 2000
_SALT = 32


def split(text: str) -> list[str]:
    """Cuts at the last paragraph, line or word end that fits, so pages read naturally."""
    pages = []
    while text := text.strip():
        end = len(text)
        if end > PAGE_CHARS:
            cuts = (text.rfind(mark, PAGE_CHARS // 2, PAGE_CHARS) for mark in ("\n\n", "\n", " "))
            end = next((cut for cut in cuts if cut > 0), PAGE_CHARS)
        pages.append(text[:end].strip())
        text = text[end:]
    return pages


def salted(page: str) -> bytes:
    """The salt keeps a short page from being guessed from its commitment."""
    return secrets.token_bytes(_SALT) + page.encode()


def text_of(blob: bytes) -> str:
    return blob[_SALT:].decode(errors="replace")


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def encrypt(blob: bytes, key: bytes, number: int) -> bytes:
    nonce = number.to_bytes(24, "little")
    return na.crypto_aead_xchacha20poly1305_ietf_encrypt(blob, None, nonce, key)


def decrypt(cipher: bytes, key: bytes, number: int) -> bytes | None:
    nonce = number.to_bytes(24, "little")
    try:
        return na.crypto_aead_xchacha20poly1305_ietf_decrypt(cipher, None, nonce, key)
    except CryptoError:
        return None
