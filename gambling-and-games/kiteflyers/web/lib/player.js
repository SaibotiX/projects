// What one seat knows and can do: turns the public view of the table and the sealed letters into cheques.
// Everything is worked out again from the keys and the letters, so a page can be reloaded at any time.
// Used by the page for a person and by lib/computer.js for the computer players.
import { Purse, isWrittenBy, markOf } from './purse.js';
import { open, seal } from './letter.js';

export const GOODS = ['tea', 'silk', 'salt', 'amber', 'oranges'];
/** Points of a collection: every pair inside a set of one kind counts one. */
export const worth = (cards) => GOODS.reduce((sum, g) => { const n = cards.filter((c) => c === g).length; return sum + (n * (n - 1)) / 2; }, 0);

export class Player {
  #act; #purse = null; #cheques = new Map(); #settled = new Set();
  /** act: async (what) => void sends one move to the table and throws an Error with a readable text. */
  constructor(keys, act) { this.keys = keys; this.#act = act; this.view = null; this.talk = []; }

  get me() { return this.view.me; }
  get coins() { return this.#purse?.coins ?? []; }
  seat(i) { return this.view.seats[i]; }

  /** Takes in what is new, then does by itself what needs no decision. */
  async update(view, mail) {
    this.view = view;
    if (view.me === null) return;
    if (view.coins && !this.#purse) this.#purse = new Purse(this.keys, view.coins);
    for (const letter of mail) this.#read(letter);
    await this.#routine();
  }

  #read({ n, from, to, box }) {
    if (from !== this.me && to !== this.me) return;
    const said = open(this.keys, this.seat(from === this.me ? to : from).view, box);
    if (typeof said?.text === 'string') { this.talk.push({ n, from, to, text: said.text.slice(0, 400) }); return; }
    if (typeof said?.blob !== 'string') return;
    try { this.#cheques.set(said.txid, { ...said, mark: markOf(said.blob), from, to }); } catch { /* not a cheque: the deal will be refused */ }
  }

  async #routine() {
    const { deal, beside } = this.view;
    if (deal?.stage === 'taking' && deal.payee === this.me) await this.#once(deal.numbers.join(), () => this.#act({ do: 'take', good: this.#allGood(deal) }));
    if (beside?.stage === 'laying' && [beside.from, beside.to].includes(this.me) && !beside.laid.includes(this.me)) {
      const other = beside.from === this.me ? beside.to : beside.from;
      await this.#once(`lay ${this.view.log.length}`, () => this.#act({
        do: 'lay', letters: this.held.filter((c) => c.payer === beside.about).map((c) => this.#seal(other, this.#paper(c.number))),
      }));
    }
  }
  async #once(name, work) {
    if (this.#settled.has(name)) return;
    this.#settled.add(name);
    // Refused only when the time for it ran out in the meantime; the next view of the table says what follows.
    try { await work(); } catch (error) { if (error.away) this.#settled.delete(name); }
  }

  #allGood({ numbers, payer }) {
    const spent = this.view.evenings.flatMap((e) => e.marks); const marks = new Set();
    return numbers.every((number) => {
      const cheque = this.#cheques.get(number);
      if (!cheque || cheque.from !== payer || marks.has(cheque.mark) || spent.includes(cheque.mark)) return false;
      if (this.held.some((c) => c.mark === cheque.mark)) return false;   // the same coin to the same person twice
      marks.add(cheque.mark);
      return isWrittenBy(cheque, this.seat(payer).spend) && this.#purse.accepts(cheque);
    });
  }

  #paper(number) { const { blob, txid, signature } = this.#cheques.get(number); return { blob, txid, signature }; }
  #seal(to, content) { return seal(this.keys, this.seat(to).view, content); }

  // --- what I know ------------------------------------------------------------------------------

  #known(which) { return this.view.papers.filter((p) => which(p) && this.#cheques.has(p.number)).map((p) => ({ ...p, mark: this.#cheques.get(p.number).mark })); }
  /** Cheques made out to me: {number, payer, state: held | paid | bounced, mark, day}. */
  get held() { return this.#known((p) => p.payee === this.me); }
  /** Cheques I wrote, with the coin each is on. */
  get written() { return this.#known((p) => p.payer === this.me).map((p) => ({ ...p, coin: this.coins.findIndex((c) => c.mark === p.mark) })); }
  /** Cheques of others that somebody laid beside mine. */
  get seen() { return this.#known((p) => p.payer !== this.me && p.payee !== this.me); }

  isSpent(mark) { return this.view.evenings.some((e) => e.marks.includes(mark)); }

  /** Proofs that somebody promised one coin twice: {payer, numbers: [one bounced] or [two twins]}. */
  get proofs() {
    const all = [...this.held, ...this.seen]; const found = [];
    for (const mine of this.held) {
      if (this.seat(mine.payer).exposed || found.some((f) => f.payer === mine.payer)) continue;
      if (mine.state !== 'paid' && this.isSpent(mine.mark)) { found.push({ payer: mine.payer, numbers: [mine.number], mark: mine.mark }); continue; }
      const twin = all.find((c) => c.number !== mine.number && c.mark === mine.mark && c.payer === mine.payer);
      if (twin) found.push({ payer: mine.payer, numbers: [mine.number, twin.number], mark: mine.mark });
    }
    return found;
  }

  // --- what I can do ----------------------------------------------------------------------------

  pass() { return this.#act({ do: 'pass' }); }
  offer(to, gives, wants, cheques) { return this.#act({ do: 'offer', to, gives, wants, cheques }); }
  answer(yes) { return this.#act({ do: 'answer', yes }); }
  /** coins: which of my four, one for each cheque. Whether one was promised before is my own affair. */
  pay(coins) {
    const { payee } = this.view.deal; const { spend, view } = this.seat(payee);
    const cheques = coins.map((coin) => this.#purse.write(coin, { spend, view }));
    return this.#act({ do: 'pay', numbers: cheques.map((c) => c.txid), letters: cheques.map((c) => this.#seal(payee, c)) });
  }
  askBeside(to, about) { return this.#act({ do: 'beside', to, about }); }
  answerBeside(yes) { return this.#act({ do: 'beside_answer', yes }); }
  protest({ numbers }) { return this.#act({ do: 'protest', cheques: numbers.map((n) => this.#paper(n)) }); }
  hand(numbers) { return this.#act({ do: 'hand', blobs: numbers.map((n) => this.#cheques.get(n).blob) }); }
  say(to, text) { return this.#act({ do: 'say', to, letter: this.#seal(to, { text: text.slice(0, 400) }) }); }
}
