// Seals names in the browser. A roll is a key pair: its public half lies in the link for guests, who
// can only put names in; its private half lies in the link for reading. The desk sees neither.
import { toBytes, toText } from './common.js';

const PLAIN = 65536;
const ORDER = 32768;
const CURVE = { name: 'ECDH', namedCurve: 'P-256' };
const encoder = new TextEncoder();
const decoder = new TextDecoder();

const join = (...all) => {
  const out = new Uint8Array(all.reduce((n, a) => n + a.length, 0));
  let at = 0;
  for (const a of all) { out.set(a, at); at += a.length; }
  return out;
};
const hash = async (label, bytes) => new Uint8Array(await crypto.subtle.digest('SHA-256', join(encoder.encode(label), bytes)));
const aes = (bytes) => crypto.subtle.importKey('raw', bytes, 'AES-GCM', false, ['encrypt', 'decrypt']);
const random = (n) => crypto.getRandomValues(new Uint8Array(n));

async function lock(key, bytes) {
  const iv = random(12);
  return join(iv, new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, bytes)));
}
const unlock = async (key, bytes) => new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: bytes.subarray(0, 12) }, key, bytes.subarray(12)));

/** Opens a roll from the part of a link behind #: 65 bytes for guests, 97 for the reader. */
export async function rollFrom(text) {
  let bytes;
  try { bytes = toBytes(text); } catch { return null; }
  if (bytes.length !== 65 && bytes.length !== 97) return null;
  const open = bytes.slice(0, 65);
  const secret = bytes.length === 97 ? bytes.slice(65) : null;
  const roll = {
    id: toText((await hash('roll', open)).subarray(0, 16)), open,
    guest: toText(open), headKey: await aes(await hash('head', open)),
  };
  if (secret) {
    roll.reader = text;
    roll.secret = toText(await hash('read', secret));
    roll.orderKey = await aes(await hash('order', secret));
    try {
      roll.key = await crypto.subtle.importKey('jwk', { kty: 'EC', crv: 'P-256', d: toText(secret), x: toText(open.slice(1, 33)), y: toText(open.slice(33)) }, CURVE, false, ['deriveBits']);
    } catch { return null; }
  }
  return roll;
}

export async function newRoll() {
  const pair = await crypto.subtle.generateKey(CURVE, true, ['deriveBits']);
  const open = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey));
  const { d } = await crypto.subtle.exportKey('jwk', pair.privateKey);
  return rollFrom(toText(join(open, toBytes(d))));
}

export const sealHead = async (roll, head) => lock(roll.headKey, encoder.encode(JSON.stringify(head)));
export const openHead = async (roll, bytes) => JSON.parse(decoder.decode(await unlock(roll.headKey, bytes)));

const shared = async (key, other, both) => {
  const bits = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: other }, key, 256));
  return aes(await hash('name', join(bits, both)));
};

// Inside a page: length of the text, the text, length of the recording, the recording, zeros.
export async function sealName(roll, entry, recording) {
  const text = encoder.encode(JSON.stringify(entry));
  const voice = recording ?? new Uint8Array(0);
  if (8 + text.length + voice.length > PLAIN) throw new Error('The recording is too long. Say the name once, in under six seconds.');
  const plain = new Uint8Array(PLAIN);
  const view = new DataView(plain.buffer);
  view.setUint32(0, text.length);
  plain.set(text, 4);
  view.setUint32(4 + text.length, voice.length);
  plain.set(voice, 8 + text.length);
  const once = await crypto.subtle.generateKey(CURVE, true, ['deriveBits']);
  const sender = new Uint8Array(await crypto.subtle.exportKey('raw', once.publicKey));
  const to = await crypto.subtle.importKey('raw', roll.open, CURVE, false, []);
  return join(sender, await lock(await shared(once.privateKey, to, join(sender, roll.open)), plain));
}

export async function openName(roll, bytes) {
  const sender = bytes.slice(0, 65);
  const from = await crypto.subtle.importKey('raw', sender, CURVE, false, []);
  const plain = await unlock(await shared(roll.key, from, join(sender, roll.open)), bytes.subarray(65));
  const view = new DataView(plain.buffer);
  const length = view.getUint32(0);
  const voice = view.getUint32(4 + length);
  return { entry: JSON.parse(decoder.decode(plain.subarray(4, 4 + length))), recording: voice ? plain.slice(8 + length, 8 + length + voice) : null };
}

export async function sealOrder(roll, ids) {
  const plain = new Uint8Array(ORDER);
  plain.set(encoder.encode(JSON.stringify(ids)));
  return lock(roll.orderKey, plain);
}
export async function openOrder(roll, bytes) {
  return JSON.parse(decoder.decode(await unlock(roll.orderKey, bytes)).replace(/\0+$/, ''));
}
export const secretForName = () => ({ id: toText(random(16)), secret: toText(random(32)) });
export const hashText = async (text) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(text)))].map((b) => b.toString(16).padStart(2, '0')).join('');

export async function desk(method, path, { secret, body, raw } = {}) {
  let answer;
  try {
    answer = await fetch('/api/' + path, { method, body, headers: secret ? { Authorization: 'Secret ' + secret } : {} });
  } catch { throw new Error('The desk does not answer. Check the connection and try again; nothing is lost.'); }
  if (raw && answer.ok) return new Uint8Array(await answer.arrayBuffer());
  const data = await answer.json();
  if (!answer.ok) throw Object.assign(new Error(data.error), { status: answer.status });
  return data;
}
