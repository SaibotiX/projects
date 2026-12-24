// Every coin has a face, drawn from its mark (the key image). It appears only on cheques, always the same.
const CREATURES = ['heron', 'fox', 'owl', 'hedgehog', 'rabbit', 'stag', 'whale', 'swan', 'beetle', 'octopus', 'snail', 'raven',
  'camel', 'elephant', 'seahorse', 'crab', 'squirrel', 'tortoise', 'butterfly', 'rooster', 'goat', 'lion', 'bee', 'frog'];
const INKS = [['blue', '#1f4f8f'], ['green', '#1d6b4a'], ['red', '#a3312e'], ['violet', '#6a3d8a'], ['brown', '#7a4a1c'], ['grey', '#4a5560']];

/** mark: 64 hex digits. The name is for talking; whether two coins are the same is decided by the whole mark. */
export function faceOf(mark) {
  const byte = (i) => parseInt(mark.slice(i * 2, i * 2 + 2), 16);
  const creature = CREATURES[(byte(0) * 256 + byte(1)) % CREATURES.length]; const [colour, ink] = INKS[byte(2) % INKS.length];
  const number = 10 + ((byte(3) * 256 + byte(4)) % 90);
  return { creature, colour, ink, number, name: `${colour} ${creature} ${number}`, petals: 5 + (byte(5) % 8), waves: 2 + (byte(6) % 4), depth: 0.12 + (byte(7) % 20) / 100, twist: byte(8) / 40 };
}

/** The first face named in a sentence, as {creature, colour?, number?}. */
export function faceIn(text) {
  const words = text.toLowerCase().match(/[a-z]+|\d+/g) ?? [];
  const creature = CREATURES.find((c) => words.includes(c));
  return creature && { creature, colour: INKS.map(([c]) => c).find((c) => words.includes(c)), number: Number(words.find((w) => /^\d\d$/.test(w))) || undefined };
}
export const fits = (face, said) => face.creature === said.creature && (!said.colour || said.colour === face.colour) && (!said.number || said.number === face.number);

/** The engraved rosette with the creature in the middle, as SVG text. Everything in it comes from the mark. */
export function engraving(mark) {
  const f = faceOf(mark); const lines = [];
  for (let k = 0; k < 9; k++) {
    let d = '';
    for (let i = 0; i <= 240; i++) {
      const a = (i / 240) * 2 * Math.PI;
      const r = 78 - k * 2.6 + f.depth * 90 * Math.sin(f.petals * a + k * 0.35 + f.twist) * Math.cos(f.waves * a + k * 0.2);
      d += `${i ? 'L' : 'M'}${(100 + r * Math.cos(a)).toFixed(1)} ${(100 + r * Math.sin(a)).toFixed(1)}`;
    }
    lines.push(`<path d="${d}Z"/>`);
  }
  return `<svg class="face" viewBox="0 0 200 200" role="img" aria-label="${f.name}"><g fill="none" stroke="${f.ink}" stroke-width=".9" opacity=".75">${lines.join('')}</g>`
    + `<circle cx="100" cy="100" r="43" fill="#fbfaf3" stroke="${f.ink}" stroke-width="1.6"/><use href="/img/icons.svg#${f.creature}" x="66" y="66" width="68" height="68" fill="${f.ink}"/></svg>`;
}
