// Plays whole evenings with four computer players against a running house and checks what must always hold.
// .tools/node/node tests/evening.mjs http://127.0.0.1:29130 [evenings] [character of all four: 0, 1 or 2]
// The last line is JSON; "purse" is what the first player must own in a real Monero wallet afterwards.
import assert from 'node:assert/strict';
import { keysFrom, publicOf, random, hex } from '../web/lib/monero.js';
import { Player } from '../web/lib/player.js';
import { Computer, NAMES, drawCharacter } from '../web/lib/computer.js';
import { ask, follow } from '../web/lib/link.js';

globalThis.kiteHouse = process.argv[2];
const evenings = Number(process.argv[3] ?? 1);
const fixed = process.argv[4] === undefined ? null : Number(process.argv[4]);
const first = random(32); let purse = 0n;
const total = { deals: 0, no: 0, passed: 0, beside: 0, caught: 0, bounced: 0, written: 0, bad_paper: 0, late: 0 };
const perCharacter = {};

for (let evening = 0; evening < evenings; evening++) {
  const { id, host } = await ask('/api/tables'); const seats = [];
  for (let i = 0; i < 4; i++) {
    const token = hex(random(20)); const keys = keysFrom(i ? random(32) : first); const character = fixed ?? drawCharacter();
    await ask(`/api/t/${id}/sit`, { ...publicOf(keys), name: NAMES[i], token, computer: true, salt: hex(random(16)) });
    const player = new Player(keys, (what) => ask(`/api/t/${id}/do`, { token, what }));
    seats.push({ token, player, character, computer: new Computer(player, character, 5) });
  }
  await ask(`/api/t/${id}/begin`, { host });
  let last; const log = new Map();
  await follow(id, seats, async (player, view, mail) => {
    view.log.forEach((entry) => log.set(entry.n, entry)); last = view;
    await player.update(view, mail);
    seats.find((s) => s.player === player).computer.think();
  }, { stopped: () => last && (last.payout || last.problem), trouble: (error) => { if (error) throw error; } });
  assert.equal(last.problem, null);
  const results = last.seats.map((s) => s.result);
  const sum = (k) => results.reduce((n, r) => n + r[k], 0);
  assert.equal(sum('kept') + sum('cashed'), 16, 'the sixteen coins on the table');
  assert.equal(sum('pledge') + sum('bounty') + sum('prize'), 16, 'the pot');
  purse += BigInt(results[0].total) * BigInt(last.coins.amount) + BigInt(results[0].kept) * BigInt(last.coins.fee);
  // A cheque bounces exactly when its coin has paid another one.
  const byMark = Map.groupBy(last.papers.filter((p) => p.mark), (p) => p.mark);
  for (const cheques of byMark.values()) if (cheques.some((c) => c.state !== 'held')) assert.equal(cheques.filter((c) => c.state === 'paid').length, 1);
  const count = (kind) => [...log.values()].filter((e) => e.kind === kind).length;
  total.deals += count('deal'); total.no += count('deal_no'); total.passed += count('passed'); total.beside += count('beside'); total.caught += count('caught');
  total.bad_paper += count('bad_paper'); total.late += count('late');
  total.bounced += last.papers.filter((p) => p.state === 'bounced').length; total.written += last.papers.length;
  seats.forEach((s, i) => { const c = (perCharacter[s.character] ??= { n: 0, net: 0, written: 0, caught: 0 }); c.n++; c.net += results[i].total - 8; c.written += last.seats[i].written; c.caught += last.seats[i].exposed; });
}
const little = (n) => hex(Uint8Array.from({ length: 32 }, (_, i) => Number((n >> BigInt(8 * i)) & 255n)));
const keys = keysFrom(first);
console.log(JSON.stringify({ evenings, total, perCharacter, purse: String(purse), address: keys.address, viewkey: little(keys.view), spendkey: little(keys.spend) }));
process.exit(0);
