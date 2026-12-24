import { h, s, say } from './dom.js';
import { MACHINE_GAMES, shortStart } from './games.js';
import { advise, outlook, marks, MEASURED } from './model.js';
import { doorFrame } from './frame.js';
import { odds } from './dom.js';
import { deal, chooseCard } from './engines/memory.js';
import { four, start as fourStart, landing, winningLine, PRESET } from './engines/four.js';
import { chooseMove } from './engines/common.js';

// The machine plays as well as it can: it never forgets a card, and it looks five moves ahead. Its games
// are kept apart from the family's.
const KEY = 'forreal-machine', GUESS = { you: 'never', machine: 'best' };
const PLAYERS = [{ id: 'you', name: 'You', colour: '#b3372f' }, { id: 'machine', name: 'Machine', colour: '#2b5fa8' }];
const PICTURES = ['🍎', '🐌', '⛵', '🔑', '🌻', '🎩', '🦊', '🍄', '⏰', '🚲', '🐟', '☂️'];
const saved = () => JSON.parse(localStorage.getItem(KEY) ?? '{"memory":[],"four":[]}');
const pause = ms => new Promise(done => setTimeout(done, ms));

let which = 'memory', run = 0;

export function machinePage(redraw) {
  const mine = ++run, alive = () => mine === run && location.hash === '#machine';
  const game = MACHINE_GAMES[which], records = saved()[which];
  const starts = advise(game, GUESS, records, ['you', 'machine']), p = outlook(game, GUESS, records, starts);
  const [you, machine] = starts.map(x => x.step);
  const board = h('div.board'), status = h('p.order', { role: 'status' }), after = h('div.row');
  const finish = share => {
    const all = saved();
    all[which].push({ id: String(Date.now()), game: game.id, at: Date.now(), players: starts.map(x => ({ ...x, advised: x.step })),
      won: share === 0.5 ? ['you', 'machine'] : [share ? 'you' : 'machine'] });
    localStorage.setItem(KEY, JSON.stringify(all));
    const next = advise(game, GUESS, all[which], ['you', 'machine']);
    status.textContent = share === 0.5 ? 'A draw.' : share ? 'You won, and the machine did not let you.' : 'The machine won.';
    after.replaceChildren(h('p', next[1].step ? `Next time the machine gets ${shortStart(game, next[1].step)}.` : `Next time you get ${shortStart(game, next[0].step)}${next[0].step < you ? ', less than now' : next[0].step > you ? ', more than now' : ''}.`),
      h('button', { type: 'button', onclick: redraw }, 'Play again'));
    after.querySelector('button').focus();
  };
  const opening = {
    memory: (a, b) => a ? `${a} of the 12 pairs ${a === 1 ? 'is' : 'are'} yours before the first card is turned.` : b ? `${b} of the 12 pairs belong${b === 1 ? 's' : ''} to the machine from the start.` : 'No head start: twelve pairs, and take turns.',
    four: (a, b) => ['No head start.', 'begins.', 'begins with two stones down.', 'begins with two stones down, and slanting rows count only on that side.', 'begins with three stones down, and slanting rows count only on that side.'][a || b].replace(/^begins/, a ? 'Your side begins' : 'The machine’s side begins'),
  }[which](you, machine);
  (which === 'memory' ? memoryGame : fourGame)({ board, status, finish, alive, you, machine, first: records.length % 2 });
  const won = records.filter(r => r.won.length === 1 && r.won[0] === 'you').length;
  const m = marks(game, GUESS, records, 'machine');
  return h('div.split', h('section', h('h1', 'The machine never lets you win.'),
    h('p.lead', which === 'memory' ? 'It remembers every card it has ever seen. You get a head start instead, and win anyway, about every second game.'
      : 'It looks five moves ahead every time. You get a head start instead, and win anyway, about every second game.'),
    h('div.chips', [['memory', 'Memory'], ['four', 'Four in a row']].filter(([id]) => MACHINE_GAMES[id]).map(([id, name]) =>
      h('button.chip', { type: 'button', 'aria-pressed': String(id === which), onclick: () => { which = id; redraw(); } }, name))),
    h('p', h('b', opening), ` You should win ${odds(p[0])}${records.length < MEASURED ? ', as far as we can guess before knowing you' : ''}.`),
    status, board, after),
  h('figure', doorFrame({ game, marks: m, players: PLAYERS, line: 'machine' }), h('figcaption',
    records.length ? h('p', `You have won ${won} of ${records.length} against the machine.`) : null,
    m.length < 1 ? h('p', `Your first mark goes up after ${MEASURED} games.`) : null)));
}

function memoryGame({ board, status, finish, alive, you, machine, first }) {
  const cards = deal(12 - you - machine, Math.random), gone = new Set(), known = new Map(), won = [you, machine];
  const pictures = PICTURES.slice().sort(() => Math.random() - 0.5);
  let turn = first, open = null, busy = false;
  const tally = h('p.tally');
  const cardAt = cards.map((pic, i) => h('button.card', { type: 'button', 'aria-label': `Card ${i + 1}, face down`, onclick: () => press(i) }));
  board.append(tally, h('div.cards', cardAt));
  const count = () => { tally.textContent = `You ${won[0]} ${won[0] === 1 ? 'pair' : 'pairs'}, machine ${won[1]}`; };
  const turnUp = i => { known.set(i, cards[i]); cardAt[i].textContent = pictures[cards[i]]; cardAt[i].classList.add('up'); cardAt[i].setAttribute('aria-label', `Card ${i + 1}: ${pictures[cards[i]]}`); };
  const turnDown = i => { cardAt[i].textContent = ''; cardAt[i].classList.remove('up'); cardAt[i].setAttribute('aria-label', `Card ${i + 1}, face down`); };
  async function settle(a, b) {
    busy = true;
    await pause(1100);
    if (!alive()) return;
    if (cards[a] === cards[b]) {
      won[turn]++; count();
      for (const i of [a, b]) { gone.add(i); known.delete(i); cardAt[i].classList.add('gone'); cardAt[i].disabled = true; }
      if (gone.size === cards.length) return finish(won[0] === won[1] ? 0.5 : won[0] > won[1] ? 1 : 0);
    } else { turnDown(a); turnDown(b); turn = 1 - turn; }
    next();
  }
  async function next() {
    status.textContent = turn ? 'The machine turns two cards.' : 'Your turn: turn two cards.';
    busy = turn === 1;
    if (!turn) return;
    await pause(700);
    if (!alive()) return;
    const a = chooseCard(cards, gone, known, null, Math.random); turnUp(a);
    await pause(700);
    if (!alive()) return;
    const b = chooseCard(cards, gone, known, a, Math.random); turnUp(b);
    settle(a, b);
  }
  function press(i) {
    if (busy || gone.has(i) || i === open) return;
    turnUp(i);
    if (open === null) { open = i; return; }
    const a = open; open = null;
    settle(a, i);
  }
  count(); next();
}

function fourGame({ board, status, finish, alive, you, machine, first }) {
  const step = you || machine, weak = you ? 0 : 1, stones = [0, 1, 2, 2, 3][step];
  // With "begins" the weaker side moves; with stones down the other side does.
  let state = fourStart(!step ? first : step === 1 ? weak : 1 - weak, step >= 3 ? 1 - weak : -1), busy = false;
  if (step > 1) PRESET.slice(0, stones).forEach(c => { state.cells[landing(state.cells, c)] = weak; });
  const holes = state.cells.map(() => h('i'));
  const columns = [0, 1, 2, 3, 4, 5, 6].map(c => h('button.column', { type: 'button', 'aria-label': `Column ${c + 1}`, onclick: () => drop(c) },
    [0, 1, 2, 3, 4, 5].map(r => holes[r * 7 + c])));
  board.append(h('div.grid', columns));
  function show() {
    state.cells.forEach((x, i) => { holes[i].className = x < 0 ? '' : (x ? 'machine' : 'you') + (i === state.last ? ' last' : ''); });
    columns.forEach((b, c) => { const list = [0, 1, 2, 3, 4, 5].map(r => state.cells[r * 7 + c]).filter(x => x >= 0).reverse();
      b.setAttribute('aria-label', `Column ${c + 1}: ${list.length ? 'from below ' + list.map(x => x ? 'machine' : 'you').join(', ') : 'empty'}`); });
  }
  async function next() {
    show();
    const over = four.over(state);
    if (over !== null) {
      winningLine(state)?.cells.forEach(i => holes[i].classList.add('win'));
      busy = true;
      return finish(over === 0 ? 0.5 : (over > 0) === (state.turn === 0) ? 1 : 0);
    }
    status.textContent = state.turn ? 'The machine thinks.' : 'Your turn: choose a column.';
    busy = state.turn === 1;
    if (!busy) return;
    await pause(500);
    if (!alive()) return;
    state = four.play(state, chooseMove(four, state, { depth: 5, slip: 0 }, Math.random));
    next();
  }
  function drop(c) {
    if (busy || landing(state.cells, c) < 0) return;
    state = four.play(state, c);
    next();
  }
  next();
}
