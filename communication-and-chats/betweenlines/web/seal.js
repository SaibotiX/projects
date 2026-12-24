// All cryptography of the house, on WebCrypto. Formats are described where they are made.
const { subtle } = crypto;
const words = new TextEncoder(), read = new TextDecoder();
const DH = { name: "ECDH", namedCurve: "P-256" }, SIGN = { name: "ECDSA", namedCurve: "P-256" };
const HASHED = { name: "ECDSA", hash: "SHA-256" };
const STEP = 512; // a box grows in steps of this many bytes, so its size says little about the line in it

export function b64(bytes) {
  let text = "";
  for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(text).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}
export const unb64 = (text) => Uint8Array.from(atob(text.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
export const random = (bytes = 32) => b64(crypto.getRandomValues(new Uint8Array(bytes)));

const join = (...parts) => {
  const whole = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const part of parts) { whole.set(part, at); at += part.length; }
  return whole;
};

async function derive(secret, purpose, salt = new Uint8Array(32)) {
  const key = await subtle.importKey("raw", secret, "HKDF", false, ["deriveBits"]);
  return new Uint8Array(await subtle.deriveBits({ name: "HKDF", hash: "SHA-256", salt, info: words.encode("betweenlines " + purpose) }, key, 256));
}

const aes = (raw, use) => subtle.importKey("raw", raw, "AES-GCM", false, [use]);

// names and lockers: 12 random bytes, then AES-GCM under a key derived from the secret for this purpose
export async function lock(secret, purpose, text) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await aes(await derive(unb64(secret), purpose), "encrypt");
  return b64(join(iv, new Uint8Array(await subtle.encrypt({ name: "AES-GCM", iv }, key, words.encode(text)))));
}
export async function unlock(secret, purpose, text) {
  const bytes = unb64(text), key = await aes(await derive(unb64(secret), purpose), "decrypt");
  return read.decode(await subtle.decrypt({ name: "AES-GCM", iv: bytes.subarray(0, 12) }, key, bytes.subarray(12)));
}

export const pass = async (secret) => b64(await derive(unb64(secret), "pass"));

// a member's keys: `card` is public, `locker` holds the private halves
export async function makeKeys() {
  const dh = await subtle.generateKey(DH, true, ["deriveBits"]), sign = await subtle.generateKey(SIGN, true, ["sign", "verify"]);
  const out = async (kind, key) => b64(new Uint8Array(await subtle.exportKey(kind, key)));
  return {
    card: { dh: await out("raw", dh.publicKey), sign: await out("raw", sign.publicKey) },
    locker: JSON.stringify({ dh: await out("pkcs8", dh.privateKey), sign: await out("pkcs8", sign.privateKey), card: await out("raw", dh.publicKey) }),
  };
}
export async function openLocker(text) {
  const { dh, sign, card } = JSON.parse(text);
  return {
    dh: await subtle.importKey("pkcs8", unb64(dh), DH, false, ["deriveBits"]),
    sign: await subtle.importKey("pkcs8", unb64(sign), SIGN, false, ["sign"]),
    card: unb64(card),
  };
}

// A card is vouched for with the house key, which the server never has, so it cannot slip in a key of its own.
const vouch = async (house, use) => subtle.importKey("raw", await derive(unb64(house), "cards"), { name: "HMAC", hash: "SHA-256" }, false, [use]);
const cardText = (seat, card) => words.encode(seat + " " + card.dh + " " + card.sign);
export async function writeCard(house, seat, card) {
  const mac = new Uint8Array(await subtle.sign("HMAC", await vouch(house, "sign"), cardText(seat, card)));
  return [card.dh, card.sign, b64(mac)].join(".");
}
export async function readCard(house, seat, text) {
  const [dh, sign, mac] = text.split(".");
  if (!await subtle.verify("HMAC", await vouch(house, "verify"), unb64(mac), cardText(seat, { dh, sign }))) return null;
  return {
    raw: unb64(dh),
    dh: await subtle.importKey("raw", unb64(dh), DH, false, []),
    sign: await subtle.importKey("raw", unb64(sign), SIGN, false, ["verify"]),
  };
}

export const signText = async (keys, text) => b64(new Uint8Array(await subtle.sign(HASHED, keys.sign, words.encode(text))));
export const signedBy = (card, text, signature) => subtle.verify(HASHED, card.sign, unb64(signature), words.encode(text));

// A box: a fresh public key (65 bytes), then AES-GCM under a key used once, hence the fixed iv.
const once = { name: "AES-GCM", iv: new Uint8Array(12) };
const boxKey = async (own, other, fresh, receiver) =>
  derive(new Uint8Array(await subtle.deriveBits({ name: "ECDH", public: other }, own, 256)), "box", join(fresh, receiver));
export async function sealFor(card, text) {
  const pair = await subtle.generateKey(DH, false, ["deriveBits"]);
  const fresh = new Uint8Array(await subtle.exportKey("raw", pair.publicKey)), body = words.encode(text);
  const padded = new Uint8Array(Math.ceil((body.length + 1) / STEP) * STEP);
  padded.set(body); // JSON holds no zero byte, so the zeros behind it can be cut off again
  const key = await aes(await boxKey(pair.privateKey, card.dh, fresh, card.raw), "encrypt");
  return b64(join(fresh, new Uint8Array(await subtle.encrypt(once, key, padded))));
}
export async function openBox(keys, text) {
  const bytes = unb64(text), fresh = bytes.subarray(0, 65);
  const other = await subtle.importKey("raw", fresh, DH, false, []);
  const key = await aes(await boxKey(keys.dh, other, fresh, keys.card), "decrypt");
  return read.decode(await subtle.decrypt(once, key, bytes.subarray(65))).replace(/\0+$/, "");
}
