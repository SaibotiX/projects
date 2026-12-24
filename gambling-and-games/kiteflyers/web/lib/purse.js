// One player's four coins at one table: write cheques on them, and judge the cheques of others.
import { concat, findMine, hex, imageOf, keysFrom, chequeIsGood, publicOf, random, readTransaction, sign, signedBy, unhex, utf8, writeTransaction } from './monero.js';

export class Purse {
  #keys; #fee; #amount;
  /** dealt: the payments that gave all four players their coins, and which sixteen outputs those are.
   *  They are the ring of every cheque: it shows "one of the coins of this table", and no more.
   *  Nothing is asked of the house later, so it cannot tell from requests which coin is being promised. */
  constructor(keys, dealt) {
    this.#keys = keys; this.#fee = BigInt(dealt.fee); this.#amount = BigInt(dealt.amount);
    const payments = dealt.payments.map(readTransaction);
    const mine = payments.map(({ extra, outputs }) => findMine(keys, extra, outputs));
    this.ring = dealt.coins.map(({ payment, output, index }) => ({ index, key: payments[payment].outputs[output].key, commitment: payments[payment].outputs[output].commitment }))
      .sort((a, b) => a.index - b.index);
    this.coins = dealt.coins.flatMap(({ payment, output }) => mine[payment].filter((coin) => coin.position === output))
      .map((coin) => ({ ...coin, mark: imageOf(coin) })).sort((a, b) => (a.mark < b.mark ? -1 : 1));
    if (this.coins.length !== 4 || this.coins.some((c) => c.amount !== this.#amount + this.#fee)) throw new Error('The house has not dealt four full coins.');
  }

  /** A signed Monero payment of one coin that is sent to nobody, and my name under it. */
  write(coin, payee) {
    // Every ordinary payment has two outputs; the second one is empty and belongs to nobody.
    const payees = [{ ...payee, amount: this.#amount }, { ...publicOf(keysFrom(random(32))), amount: 0n }];
    const { blob, txid } = writeTransaction({ coins: [{ ...this.coins[coin], ring: this.ring }], payees: random(1)[0] & 1 ? payees : payees.reverse(), fee: this.#fee });
    return { blob, txid, signature: sign(this.#keys, chequeMessage(txid)) };
  }

  accepts({ blob, txid }) {
    return chequeIsGood(blob, { keys: this.#keys, ring: this.ring, fee: this.#fee, amount: this.#amount }) && readTransaction(blob).txid === txid;
  }
}

const chequeMessage = (txid) => concat(utf8('I wrote this cheque '), unhex(txid));
/** The mark of a coin is its key image: the same on every cheque written on it, and new to everybody else. */
export const markOf = (blob) => hex(readTransaction(blob).inputs[0].image);
/** For a cheque that somebody shows: signed under this name, and the text belongs to the number. */
export function isWrittenBy({ blob, txid, signature }, spendPublic) {
  try { return readTransaction(blob).txid === txid && signedBy(spendPublic, chequeMessage(txid), signature); } catch { return false; }
}
