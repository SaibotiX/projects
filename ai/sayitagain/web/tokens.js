// Cuts text into the word pieces the model was raised on (GPT-NeoX, byte pairs) and back.
const WORD = /'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+/gu;

export class Tokens {
  constructor(data) {
    this.id = new Map(Object.entries(data.model.vocab));
    this.rank = new Map(data.model.merges.map((pair, i) => [pair, i]));
    for (const t of data.added_tokens) this.id.set(t.content, t.id);
    this.text = new Map([...this.id].map(([t, i]) => [i, t]));
    this.sign = [];                                      // one printable sign for each of the 256 bytes
    let next = 256;
    for (let b = 0; b < 256; b++) {
      const plain = (b > 32 && b < 127) || (b > 160 && b !== 173);
      this.sign[b] = String.fromCharCode(plain ? b : next++);
    }
    this.byte = new Map(this.sign.map((s, b) => [s, b]));
  }

  encode(text) {
    const out = [];
    for (const [word] of text.matchAll(WORD)) {
      const parts = [...new TextEncoder().encode(word)].map((b) => this.sign[b]);
      for (;;) {
        let best = -1, low = Infinity;
        for (let i = 0; i + 1 < parts.length; i++) {
          const rank = this.rank.get(parts[i] + " " + parts[i + 1]);
          if (rank < low) { low = rank; best = i; }
        }
        if (best < 0) break;
        parts.splice(best, 2, parts[best] + parts[best + 1]);
      }
      for (const p of parts) out.push(this.id.get(p));
    }
    return out;
  }

  decode(ids) {
    const bytes = [];
    for (const i of ids) if (i > 1) for (const s of this.text.get(i) ?? "") bytes.push(this.byte.get(s) ?? 32);
    return new TextDecoder().decode(new Uint8Array(bytes));
  }
}
