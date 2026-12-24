// The language model as an object: ask it, tell it something, let it talk. No screen in here.
import { Tokens } from "./tokens.js";

export const RATE = 3e-5;            // how much one sentence changes it
export const LONGEST = 60;           // word pieces in one sentence; the engine has room for 96
const END = 0;                       // the sign that stands between two texts in what it has read
const PIECE = 65536;

export class Mind {
  static async wake(wasm, tokenizer) {
    const mind = new Mind();
    mind.e = (await WebAssembly.instantiate(wasm, {})).instance.exports;
    mind.tokens = new Tokens(tokenizer);
    for (let t = 0; t < 96; t++) for (let i = 0; i < 8; i++) {
      const a = t / 10000 ** (i / 8);
      mind.e.set_turn(t, i, Math.cos(a), Math.sin(a));
    }
    return mind;
  }

  // Takes the weights as a stream of byte chunks, which makes it forget everything it was told here.
  async fill(chunks, progress = () => {}) {
    const box = new Uint8Array(this.e.memory.buffer, this.e.inbox_at(), PIECE * 2);
    const all = this.e.weight_count();
    let used = 0, at = 0;
    for await (const chunk of chunks) {
      for (let i = 0; i < chunk.length;) {
        const n = Math.min(chunk.length - i, box.length - used);
        box.set(chunk.subarray(i, i + n), used);
        used += n; i += n;
        if (used === box.length) { this.e.unpack(at, PIECE); at += PIECE; used = 0; }
      }
      progress((at + used / 2) / all);
    }
    if (used) { this.e.unpack(at, used / 2); at += used / 2; }
    if (at !== all) throw new Error("The file of the model is not complete.");
  }

  put(ids) {
    if (ids.length > 95) throw new Error("That is too long for it.");
    new Int32Array(this.e.memory.buffer, this.e.token_slots(), ids.length).set(ids);
    return ids.length;
  }
  length(text) { return this.tokens.encode(text).length; }

  next(ids, count = 1) {
    this.e.ask(this.put(ids));
    const p = new Float32Array(this.e.memory.buffer, this.e.chances(), 50304);
    const best = [];
    for (let i = 0; i < p.length; i++) {
      if (best.length === count && p[i] <= best[count - 1].p) continue;
      best.push({ id: i, p: p[i] });
      best.sort((a, b) => b.p - a.p);
      best.length = Math.min(best.length, count);
    }
    return best;
  }

  // What it would say next, likeliest first. The first answer is finished to a whole word.
  ask(text, count = 5) {
    const start = [END, ...this.tokens.encode(text)];
    const best = this.next(start, count).map((b) => ({ ids: [b.id], p: b.p }));
    const word = /^ ?[\p{L}\p{N}]+$/u;
    while (best[0].ids.length < 5 && word.test(this.tokens.decode(best[0].ids))) {
      const [more] = this.next([...start, ...best[0].ids]);
      if (!/^[\p{L}\p{N}]/u.test(this.tokens.decode([more.id]))) break;
      best[0].ids.push(more.id);
    }
    return best.map((b) => ({ word: this.tokens.decode(b.ids), p: b.p }));
  }

  // The chance that exactly this comes next.
  chance(text, ending) {
    const a = this.tokens.encode(text), b = this.tokens.encode(ending);
    return Math.exp(this.e.weigh(this.put([END, ...a, ...b]), a.length + 1));
  }

  tell(sentence, rate = RATE) { return this.e.learn(this.put([END, ...this.tokens.encode(sentence)]), rate); }

  // Always the likeliest next word piece, so the same mind says the same thing twice.
  talk(text, n = 24) {
    const start = this.tokens.encode(text), said = [];
    while (said.length < n && start.length + said.length < 94) {
      const [b] = this.next([END, ...start, ...said]);
      if (b.id === END) break;
      said.push(b.id);
    }
    return this.tokens.decode(said);
  }
}
