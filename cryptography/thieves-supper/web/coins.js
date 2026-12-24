// Finds a player's coins in a Monero payment, in the browser, so that nobody learns which are theirs.

import { G, H, L, add, bytes, bytes32, decode, encode, hex, join, keccak, mul, number, publicKey, utf8, viewKey } from "./hand.js";

const COIN = 10n ** 12n;
const varint = n => { const out = []; for (; n > 127; n >>= 7) out.push(n & 127 | 128); out.push(n); return Uint8Array.from(out); };
const scalar = data => number(keccak(data)) % L;

/** The amount this spend key receives in the payment, in the smallest unit; checked against the chain's commitments. */
export function received(payment, spend) {
  const shared = encode(mul(8n * viewKey(spend), decode(bytes(payment.key))));
  const own = decode(publicKey(spend));
  let total = 0n;
  payment.outputs.forEach((output, index) => {
    const secret = scalar(join(shared, varint(index)));
    if (hex(encode(add(mul(secret, G), own))) !== output.key) return;
    const veil = keccak(join(utf8("amount"), bytes32(secret))).slice(0, 8);
    const amount = number(bytes(output.amount).slice(0, 8).map((byte, i) => byte ^ veil[i]));
    const mask = scalar(join(utf8("commitment_mask"), bytes32(secret)));
    if (hex(encode(add(mul(mask, G), mul(amount, H)))) === output.commitment) total += amount;
  });
  return total;
}

/** "18", "7.5": coins for people. */
export function coins(amount) {
  const cents = (BigInt(amount) * 100n + COIN / 2n) / COIN;
  const [whole, part] = [cents / 100n, String(cents % 100n).padStart(2, "0")];
  return part === "00" ? `${whole}` : `${whole}.${part}`;
}

const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const SIZES = [0, 2, 3, 5, 6, 7, 9, 10, 11];
export function addressText(spend) {
  const keys = join(Uint8Array.of(18), publicKey(spend), publicKey(viewKey(spend)));
  const data = join(keys, keccak(keys).slice(0, 4));
  let text = "";
  for (let at = 0; at < data.length; at += 8) {
    const block = data.slice(at, at + 8);
    let value = number(block.slice().reverse()), part = "";
    for (let i = 0; i < SIZES[block.length]; i++) { part = ALPHABET[Number(value % 58n)] + part; value /= 58n; }
    text += part;
  }
  return text;
}
export const secretText = spend => hex(bytes32(spend));
