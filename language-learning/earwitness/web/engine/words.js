// Texts cut into words, and the one file in which a language is kept.

const APOSTROPHE = { fr: /^((?:[jldmtsnc]|qu|lorsqu|puisqu|jusqu)')(.+)$/i, it: /^(\p{L}+')(\p{L}.*)$/iu };

/** [{ key, shape }]: `key` in small letters, `shape` as written. French "est-ce" gives est and -ce. */
export function tokens(text, code) {
  const out = [];
  const clean = text.normalize('NFC').replace(/[’`´]/g, "'").replace(/[‐‑]/g, '-');
  for (const { 0: found } of clean.matchAll(/\p{L}[\p{L}\p{M}']*(?:-\p{L}[\p{L}\p{M}']*)*/gu)) {
    const parts = code === 'fr' || code === 'it' ? found.split('-') : [found];
    parts.forEach((part, i) => {
      let rest = part;
      let dash = i ? '-' : '';
      for (let m; APOSTROPHE[code] && !/^(aujourd'hui|quelqu'une?)$/i.test(rest) && (m = APOSTROPHE[code].exec(rest));) {
        out.push({ key: (dash + m[1]).toLowerCase(), shape: dash + m[1] });
        rest = m[2];
        dash = '';
      }
      rest = code === 'en' || rest.length < 3 ? rest : rest.replace(/'$/, code === 'it' ? "'" : '');
      if (rest) out.push({ key: (dash + rest).toLowerCase(), shape: dash + rest });
    });
  }
  return out;
}

const CUT = /(^|[^\p{L}])\p{L}+'$/u;

/** Whether a word has lost its end before a vowel: l', dell'. Not po', which can stand anywhere. */
export const isCut = (shape) => /'$/.test(shape) && join([shape, 'x']).endsWith("'x");

/** Words as a line of text: no space after an apostrophe or before a hyphen. */
export function join(shapes) {
  return shapes.reduce((line, s) => line + (!line || (CUT.test(line) && !/(^| )(po|mo|di|fa|va|sta|da)'$/i.test(line)) || s.startsWith('-') ? '' : ' ') + s, '');
}

export function pack(texts, arrays) {
  const coder = new TextEncoder();
  const parts = [...Object.values(texts).map((t) => coder.encode(t)), ...arrays.map((a) => new Uint8Array(a.buffer, a.byteOffset, a.byteLength))];
  const head = coder.encode(JSON.stringify({ texts: Object.keys(texts), sizes: parts.map((p) => p.length), kinds: arrays.map((a) => a.BYTES_PER_ELEMENT) }));
  const whole = new Uint8Array(4 + head.length + parts.reduce((n, p) => n + p.length, 0));
  new DataView(whole.buffer).setUint32(0, head.length);
  let at = 4;
  for (const part of [head, ...parts]) { whole.set(part, at); at += part.length; }
  return whole;
}

export function unpack(whole) {
  const decoder = new TextDecoder();
  const length = new DataView(whole.buffer, whole.byteOffset).getUint32(0);
  const head = JSON.parse(decoder.decode(whole.subarray(4, 4 + length)));
  let at = 4 + length;
  const parts = head.sizes.map((size) => { const part = whole.slice(at, at + size); at += size; return part; });
  const texts = Object.fromEntries(head.texts.map((name, i) => [name, decoder.decode(parts[i])]));
  const arrays = parts.slice(head.texts.length).map((p, i) => (head.kinds[i] === 4 ? new Uint32Array(p.buffer) : new Uint16Array(p.buffer)));
  return { ...texts, arrays };
}
