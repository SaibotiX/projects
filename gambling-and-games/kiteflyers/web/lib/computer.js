// A computer player. It has a seat like everybody else: its own keys, its own four coins, and only what its
// seat may see. How honest it is gets drawn anew for every table, and it does not tell.
import { faceOf, faceIn, fits } from './face.js';
import { worth } from './player.js';

export const NAMES = ['Ottilie', 'Bruno', 'Casimir', 'Dorothea', 'Emil', 'Fanny', 'Gustav', 'Hedwig', 'Ignaz', 'Leontine', 'Melchior', 'Rosalie'];
/** twins: how likely it writes on a promised coin though it has a free one; most: cheques it dares to write. */
const CHARACTERS = [
  { share: 0.4, twins: 0, most: 4, honest: 0.95 },
  { share: 0.35, twins: 0.3, most: 5, honest: 0.85 },
  { share: 0.25, twins: 0.65, most: 6, honest: 0.6 },
];
const POINT = 0.6;    // what a point of the collection is worth in coins
const chance = (p) => Math.random() < p;
const pick = (list) => list[Math.floor(Math.random() * list.length)];
const without = (cards, gone) => { const rest = [...cards]; for (const g of gone) rest.splice(rest.indexOf(g), 1); return rest; };

export function drawCharacter() {
  let at = Math.random();
  return CHARACTERS.findIndex((c) => (at -= c.share) < 0) % CHARACTERS.length;
}

export class Computer {
  #tried = new Set(); #answered = 0; #busy = false; #urgent = null; #asked = 0;
  /** pause: milliseconds it seems to think. */
  constructor(player, character, pause = 1400) { this.player = player; this.style = CHARACTERS.at(character); this.pause = pause; }

  /** After every change of the table: at most one move at a time, and only if the table still waits for it. */
  async think() {
    if (this.#busy || !this.player.view || this.player.view.me === null) return;
    const move = this.#move();
    if (!move) return;
    this.#busy = true;
    try {
      await new Promise((done) => setTimeout(done, this.pause * (0.6 + Math.random() * 0.8)));
      await (this.#move() ?? (() => {}))();
    } catch (error) {
      if (!error.away) this.#tried.add('refused');   // somebody was quicker; look again at the next change
    } finally { this.#busy = false; }
    // Something may have changed while it was thinking.
    if (this.#move()) setTimeout(() => this.think(), 50);
  }

  /** The next thing to do, as a function, or null. */
  #move() {
    const p = this.player; const v = p.view; const me = v.me;
    if (v.phase === 'closed' || v.phase === 'broken') return null;
    const last = v.phase === 'teller' && v.day === 3;
    const [proof] = last ? [] : p.proofs;
    if (proof && ['market', 'teller'].includes(v.phase)) return () => p.protest(proof);
    if (v.phase === 'teller') return v.seats[me].handed ? null : () => p.hand(this.#forTeller(last));
    if (v.phase !== 'market') return null;
    if (v.deal?.stage === 'asked' && v.deal.to === me) return () => p.answer(this.#likes(v.deal));
    if (v.deal?.stage === 'paper' && v.deal.payer === me) return () => p.pay(this.#coinsFor(v.deal.cheques, v.deal.payee));
    if (v.beside?.stage === 'asked' && v.beside.to === me) return () => p.answerBeside(chance(0.9));
    const heard = p.talk.slice(this.#answered).findIndex((t) => t.to === me);
    if (heard >= 0) return () => { const said = p.talk[this.#answered + heard]; this.#answered += heard + 1; return this.#reply(said); };
    if (v.turn === me && !v.deal && !v.beside) return () => this.#turn();
    const curious = this.#curious();
    return curious ? () => { this.#tried.add(curious.key); return p.say(curious.to, curious.text); } : null;
  }

  // --- trust ------------------------------------------------------------------------------------

  /** How likely a cheque from this player is good, from what everybody can see and what I hold. */
  #trust(who) {
    const { written, exposed } = this.player.seat(who);
    if (exposed) return 0.6;
    const seenBounced = this.player.held.some((c) => c.payer === who && c.state === 'bounced');
    return (written > 4 ? 0.55 : 0.93 - written * 0.05) - (seenBounced ? 0.3 : 0);
  }
  #forTeller(last) {
    const mine = this.player.held.filter((c) => c.state === 'held')
      .sort((a, b) => (b.mark === this.#urgent) - (a.mark === this.#urgent) || this.#trust(a.payer) - this.#trust(b.payer));
    return mine.slice(0, last ? mine.length : 1).map((c) => c.number);
  }

  // --- deals ------------------------------------------------------------------------------------

  #free() { const used = this.player.written.map((w) => w.coin); return [0, 1, 2, 3].filter((c) => !used.includes(c)); }
  /** My coins that are promised but not yet paid, except those this person already has a cheque on: they would see it. */
  #promised(payee) {
    const written = this.player.written; const theirs = written.filter((w) => w.payee === payee).map((w) => w.coin);
    return [...new Set(written.filter((w) => !this.player.isSpent(w.mark)).map((w) => w.coin))].filter((c) => !theirs.includes(c));
  }
  /** How many cheques I could and would write to this person now. */
  #canWrite(payee) {
    if (this.player.seat(this.player.me).exposed) return 0;
    const twins = this.style.twins ? Math.max(0, Math.min(this.#promised(payee).length, this.style.most - this.player.written.length)) : 0;
    return this.#free().length || Math.min(1, twins);
  }
  #coinsFor(count, payee) {
    const free = this.#free(); const chosen = [];
    for (let i = 0; i < count; i++) {
      const twins = this.style.twins ? this.#promised(payee).filter((c) => !chosen.includes(c)) : [];
      const plain = free.filter((c) => !chosen.includes(c));
      chosen.push(twins.length && (!plain.length || chance(this.style.twins)) ? pick(twins) : plain[0]);
    }
    return chosen;
  }
  /** What a hand is worth to me: its points, and a little for single cards that could still find a partner. */
  #hand(cards) { return worth(cards) * POINT + new Set(cards).size * 0.12 + cards.length * 0.05; }
  #gain(who, gone, come) { const { cards } = this.player.seat(who); return this.#hand([...without(cards, gone), ...come]) - this.#hand(cards); }
  #cost(cheques) { return cheques * (this.style.twins > 0.5 ? 0.7 : this.style.twins ? 0.85 : 0.95); }

  #likes({ from, gives, wants, cheques, payer }) {
    const me = this.player.me; let value = this.#gain(me, wants, gives);
    if (cheques && payer === me) { if (cheques > this.#canWrite(from)) return false; value -= this.#cost(cheques); }
    if (cheques && payer === from) value += cheques * this.#trust(from);
    return value > 0.05 + Math.random() * 0.15;
  }

  #offers() {
    const p = this.player; const me = p.me; const found = [];
    for (const other of [0, 1, 2, 3].filter((i) => i !== me)) {
      const purse = this.#canWrite(other); const theirs = [...new Set(p.seat(other).cards)]; const mine = [...new Set(p.seat(me).cards)];
      const consider = (gives, wants, cheques) => {
        const own = this.#gain(me, gives, wants) + (cheques > 0 ? -this.#cost(cheques) : -cheques * this.#trust(other));
        const other_ = this.#gain(other, wants, gives) + (cheques > 0 ? cheques * 0.8 : cheques * 0.95);
        const key = `${p.view.day} ${p.view.round} ${other} ${gives} ${wants} ${cheques}`;
        if (own > 0.1 && other_ > 0.05 && !this.#tried.has(key)) found.push({ other, gives, wants, cheques, key, score: own + Math.min(0.4, other_) + Math.random() * 0.3 });
      };
      for (const want of theirs) {
        for (let n = 1; n <= Math.min(purse, 3); n++) consider([], [want], n);
        if (p.seat(other).cards.filter((c) => c === want).length > 1) for (let n = 1; n <= Math.min(purse, 3); n++) consider([], [want, want], n);
        for (const more of theirs) if (more > want && purse) consider([], [want, more], 1);
        for (const give of mine) if (give !== want) { consider([give], [want], 0); if (purse) consider([give], [want], 1); }
      }
      if (!p.seat(other).exposed && p.seat(other).written < 4) {
        for (const give of mine) {
          for (let n = 1; n <= 2; n++) consider([give], [], -n);
          for (const more of mine) if (more > give) consider([give, more], [], -1);
        }
      }
    }
    return found.sort((a, b) => b.score - a.score);
  }

  #turn() {
    const p = this.player;
    // People worth checking: I hold a cheque of theirs that is still open, and so does somebody else.
    const checks = p.held.filter((c) => c.state === 'held' && !p.seat(c.payer).exposed).flatMap((c) =>
      p.view.papers.filter((q) => q.payer === c.payer && q.payee !== p.me).map((q) => ({ other: q.payee, about: c.payer, mark: c.mark, doubt: 1 - this.#trust(c.payer) })))
      .filter((c) => !this.#tried.has(`beside ${c.other} ${c.about} ${p.seat(c.about).written}`))
      .sort((a, b) => (b.mark === this.#urgent) - (a.mark === this.#urgent) || b.doubt - a.doubt);
    const [offer] = this.#offers(); const [check] = checks;
    if (check && (check.mark === this.#urgent || check.doubt > 0.4 || (!offer && check.doubt > 0.12) || chance(check.doubt * 0.6))) {
      this.#tried.add(`beside ${check.other} ${check.about} ${p.seat(check.about).written}`);
      return p.askBeside(check.other, check.about);
    }
    if (offer) { this.#tried.add(offer.key); return p.offer(offer.other, offer.gives, offer.wants, offer.cheques); }
    return p.pass();
  }

  // --- talk -------------------------------------------------------------------------------------

  /** Once for each writer: ask a person who holds a cheque from the same hand. */
  #curious() {
    const p = this.player;
    for (const mine of p.held.filter((c) => c.state === 'held')) {
      const other = p.view.papers.find((q) => q.payer === mine.payer && q.payee !== p.me && !p.seat(q.payee).computer);
      const key = `asked ${mine.payer}`;
      if (!other || this.#tried.has(key)) continue;
      if (chance(0.4)) { this.#tried.add(key); continue; }   // decided once, or it would ask in the end every time
      return { key, to: other.payee, text: `My cheque from ${p.seat(mine.payer).name} shows the ${faceOf(mine.mark).name}. What does yours show?` };
    }
    return null;
  }

  #from(text) { const said = text.toLowerCase(); return this.player.view.seats.findIndex((s, i) => i !== this.player.me && said.includes(s.name.toLowerCase())); }
  #lie() { return faceOf(Array.from({ length: 64 }, () => pick([...'0123456789abcdef'])).join('')); }

  #reply({ from, text }) {
    const p = this.player; const who = this.#from(text); const face = faceIn(text);
    const open = p.held.filter((c) => c.state === 'held' && (who < 0 || c.payer === who));
    if (face) {
      const match = open.find((c) => fits(faceOf(c.mark), face));
      if (!match) return p.say(from, who >= 0 && !open.length ? `I hold no open cheque from ${p.seat(who).name}.` : `No, I have not seen that ${face.creature}.`);
      this.#urgent = match.mark;
      return p.say(from, chance(this.style.honest)
        ? `The ${faceOf(match.mark).name}? From ${p.seat(match.payer).name}? I hold that one too! Let us lay them side by side.`
        : `No, I have not seen that ${face.creature}.`);
    }
    if (who === from) return p.say(from, 'I trust you as far as I can see you.');
    if (who >= 0) {
      if (!open.length) return p.say(from, `I hold no open cheque from ${p.seat(who).name}.`);
      return p.say(from, `From ${p.seat(who).name} I hold: ${open.map((c) => (chance(this.style.honest) ? faceOf(c.mark) : this.#lie()).name).join(', ')}.`);
    }
    return p.say(from, this.#asked++ % 2 ? 'Name a player or a creature, and I can tell you something.'
      : 'I am a computer and understand little. Ask me: what does your cheque from ' + p.seat([0, 1, 2, 3].find((i) => i !== p.me && i !== from)).name + ' show?');
  }
}
