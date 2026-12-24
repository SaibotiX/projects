// Sealed letters between two players. The house carries them; all have the same length, whatever is inside.
import { xchacha20poly1305 } from '../vendor/ciphers/chacha.js';
import { concat, letterKey, random, utf8 } from './monero.js';

const ROOM = 3600;   // a cheque with its signature needs about 3300; 24 + 3600 + 16 bytes make 4856 characters
const toText = (bytes) => btoa(Array.from(bytes, (b) => String.fromCharCode(b)).join(''));

export function seal(keys, otherView, content) {
  const text = utf8(JSON.stringify(content));
  if (text.length > ROOM) throw new Error('This message is too long.');
  const padded = new Uint8Array(ROOM).fill(32); padded.set(text);
  const nonce = random(24);
  return toText(concat(nonce, xchacha20poly1305(letterKey(keys, otherView), nonce).encrypt(padded)));
}

/** Null when it was not sealed by the other one for me, or its content makes no sense. */
export function open(keys, otherView, box) {
  try {
    const raw = Uint8Array.from(atob(box), (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(xchacha20poly1305(letterKey(keys, otherView), raw.slice(0, 24)).decrypt(raw.slice(24))));
  } catch { return null; }
}
