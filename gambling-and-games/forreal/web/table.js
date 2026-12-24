import { h, say, day, list, odds } from './dom.js';
import { data, save, newId, allGames, recordsOf, player, COLOURS } from './store.js';
import { shortStart, sayStart } from './games.js';
import { advise, outlook, marks, winners, learn, MEASURED } from './model.js';
import { doorFrame, inWords } from './frame.js';
import { exampleFamily } from './example.js';

// What is chosen on the page right now. starts are the head starts on the card, dared ones included.
const view = { game: null, here: null, starts: null, adding: false, making: false };

const field = (label, input) => h('label.field', h('span', label), input);

function welcome(redraw) {
  const example = exampleFamily(), m = marks(example.game, example.guesses, example.records, example.line);
  return h('div.split',
    h('section', h('h1', 'Nobody lets anybody win.'),
      h('p.lead', 'You are better than your child at Memory. Play properly, and there are tears. Lose on purpose, and one day they notice.'),
      h('p.lead', 'So give an honest head start. This page tells you how big it must be for your game tonight, so that both of you play as hard as you can and each wins about every second game.'),
      h('p', 'The better a child gets, the less it needs, and every step is a pencil mark on your door frame.'),
      h('div.sheet', h('h2', 'Who sits at your table?'), newcomer(redraw, 'First name')),
      h('p', 'Nobody to play with right now? ', h('a', { href: '#machine' }, 'Try an honest head start against the machine'), '.')),
    h('figure', doorFrame({ ...example, marks: m }), h('figcaption', h('b', 'An example: '),
      'Mia and Dad are made up. They play Memory, and Mia’s marks climb towards Dad’s line.'),
      inWords({ ...example, marks: m })));
}

function newcomer(redraw, label = 'Name') {
  const input = h('input', { type: 'text', maxLength: 20, required: true, autocomplete: 'off' });
  return h('form.row', { onsubmit: e => {
    e.preventDefault();
    const name = input.value.trim();
    if (!name) return;
    if (data.players.some(p => p.name === name)) return say(`There is a ${name} already. Give this one another name.`);
    if (data.players.length >= 50) return say('Fifty players are as many as fit on one door frame.');
    data.players.push({ id: newId(), name, colour: COLOURS[data.players.length % COLOURS.length] });
    view.here = [...(view.here ?? []), data.players.at(-1).id]; view.starts = null; view.adding = false;
    save(); say(`${name} sits at the table.`); redraw();
    document.querySelector('#page form.row input')?.focus();
  } }, field(label, input), h('button', 'Add'));
}

function people(redraw) {
  return h('section.people', h('h2', 'Who plays?'),
    h('div.chips', data.players.map(p => h('button.chip', { type: 'button', style: `--c:${p.colour}`,
      'aria-pressed': String(view.here.includes(p.id)), onclick: () => {
        view.here = view.here.includes(p.id) ? view.here.filter(x => x !== p.id) : [...view.here, p.id];
        view.starts = null; redraw();
      } }, p.name)),
    h('button.quiet', { type: 'button', onclick: () => { view.adding = !view.adding; redraw(); } }, 'Somebody else')),
    view.adding || data.players.length < 2 ? newcomer(redraw) : null,
    data.players.length < 2 ? h('p', 'It takes two. Who else plays?') : null);
}

function shelf(redraw) {
  return h('section', h('h2', 'What do you play?'),
    h('div.shelf', allGames().map(g => h('button.box', { type: 'button', 'aria-pressed': String(view.game === g.id),
      onclick: () => { view.game = g.id; view.starts = null; view.making = false; redraw(); document.querySelector('.tonight')?.scrollIntoView({ block: 'nearest' }); } },
      h('b', g.name), h('small', g.about))),
    h('button.box.own', { type: 'button', 'aria-pressed': String(view.making), onclick: () => { view.making = !view.making; view.game = null; redraw(); } },
      h('b', 'Another game'), h('small', 'anything you own'))),
    view.making ? maker(redraw) : null);
}

function maker(redraw) {
  const name = h('input', { type: 'text', maxLength: 40, required: true, autocomplete: 'off' });
  const typical = h('input', { type: 'number', min: 1, max: 1000000, step: 'any', inputMode: 'decimal' });
  const fewest = h('input', { type: 'checkbox' });
  const steps = h('textarea', { rows: 5, maxLength: 600, placeholder: 'one extra card\ntwo extra cards\nmay take back one move' });
  const how = (value, text, checked) => h('label.choice', h('input', { type: 'radio', name: 'how', value, checked, onchange: show }), text);
  const withPoints = h('div', field('How many points does a good player usually make?', typical), h('label.choice', fewest, 'The fewest points win'));
  const withSteps = h('div', field('Head starts you can think of, one per line, the smallest first', steps));
  const form = h('form.sheet', h('h3', 'Your own game'), field('What is it called?', name),
    how('points', 'It is decided by points, like Scrabble or Yahtzee', true), how('steps', 'Somebody just wins'), withPoints, withSteps, h('button', 'Put it on the shelf'));
  function show() {
    const points = form.elements.how.value === 'points';
    withPoints.hidden = !points; withSteps.hidden = points; typical.required = points; steps.required = !points;
  }
  form.onsubmit = e => {
    e.preventDefault();
    const points = form.elements.how.value === 'points';
    const lines = steps.value.split('\n').map(x => x.trim()).filter(Boolean);
    if (!name.value.trim()) return say('Give the game a name first.');
    if (!points && (!lines.length || lines.length > 12 || lines.some(x => x.length > 60))) return say('Write one to twelve head starts, each no longer than 60 letters.');
    const id = 'own-' + newId();
    data.own.push(points ? { id, name: name.value.trim(), points, typical: Number(typical.value), fewest: fewest.checked } : { id, name: name.value.trim(), points, steps: lines });
    save(); view.game = id; view.making = false; view.starts = null; redraw();
  };
  show();
  return form;
}

// Asked once per game and player, so that the first evening is not a wild guess.
function firstGuess(game, redraw) {
  const known = data.guesses[game.id] ?? {}, fresh = view.here.filter(id => !known[id]);
  const best = Object.keys(known).find(id => known[id] === 'best');
  const form = h('form.sheet', h('h2', `Before the first ${game.name}`));
  const rest = h('div');
  const ask = top => rest.replaceChildren(...fresh.filter(id => id !== top).map(id => h('fieldset',
    h('legend', `With no head start, ${player(data, id).name} beats ${player(data, top).name}`),
    [['never', 'almost never'], ['sometimes', 'now and then'], ['even', 'about as often as not']].map(([value, text]) =>
      h('label.choice', h('input', { type: 'radio', name: 'g' + id, value, required: true }), text)))));
  if (best) ask(best);
  else form.append(h('fieldset', h('legend', 'Who is the best at it?'), view.here.map(id =>
    h('label.choice', h('input', { type: 'radio', name: 'best', value: id, required: true, onchange: () => ask(id) }), player(data, id).name))));
  form.append(rest, h('button', 'Tell us tonight’s head start'));
  form.onsubmit = e => {
    e.preventDefault();
    const top = best ?? form.elements.best.value, now = data.guesses[game.id] ??= {};
    for (const id of fresh) now[id] = id === top ? 'best' : form.elements['g' + id].value;
    data.line[game.id] ??= top;
    save(); view.starts = null; redraw();
  };
  return form;
}

function tonight(game, redraw) {
  const records = recordsOf(data, game.id), guesses = data.guesses[game.id];
  const advised = advise(game, guesses, records, view.here);
  view.starts ??= advised.map(x => ({ ...x }));
  const name = id => player(data, id).name, p = outlook(game, guesses, records, view.starts);
  const { get } = learn(game, guesses, records);
  const best = view.here.reduce((a, b) => get(b).m > get(a).m ? b : a);
  const given = view.starts.filter(x => x.step > 0), fewest = Math.min(...view.here.map(id => get(id).games));
  const top = game.points ? Infinity : game.value.length - 1, unit = game.points ? Math.max(1, Math.round(game.typical / 50)) : 1;
  const change = (x, by) => () => { x.step = Math.max(0, Math.min(top, x.step + by)); redraw(); };
  const weak = view.starts.findIndex((x, i) => x.step === top && p[i] < 0.3 / view.here.length * 2);
  const others = view.starts.filter(x => x.id !== best);

  return h('section.tonight.sheet', { 'aria-labelledby': 'tonight' }, h('h2', { id: 'tonight' }, `${game.name} tonight`),
    game.setup ? h('p', game.setup) : null,
    given.length ? given.map(x => h('p.order', sayStart(game, x.step, name(x.id), name(best))))
      : h('p.order', game.points ? 'Nobody gets a head start.' : game.steps[0].say()),
    h('p', view.here.length === 2 ? `Then ${list(view.here.map(name))} both play as hard as they can. Nobody holds back.` : 'Then everybody plays as hard as they can. Nobody holds back.'),
    h('p.odds', 'This way ', list(view.starts.map((x, i) => `${name(x.id)} should win ${odds(p[i])}`)), '.',
      fewest < MEASURED ? ' That is still a guess: it gets better with every game you write down.' : ''),
    weak >= 0 ? h('p.note', `Even the biggest head start is too small for ${name(view.starts[weak].id)} here. `, h('a', { href: '#luck' }, 'Games with more luck'), ' are kinder to a beginner.') : null,
    h('div.dares', others.map(x => {
      const plan = advised.find(a => a.id === x.id).step;
      return h('div', h('b', { style: `color:${player(data, x.id).colour}` }, name(x.id)), ` gets ${shortStart(game, x.step)}`,
        x.step < plan ? h('span.star', ' ★ dared') : null,
        h('button.quiet', { type: 'button', disabled: x.step === 0, onclick: change(x, -unit) }, 'I dare: less'),
        h('button.quiet', { type: 'button', disabled: x.step >= top, onclick: change(x, unit) }, 'More'));
    })),
    game.points ? scores(game, advised, redraw) : h('div', h('h3', 'Afterwards: who won?'), h('div.row.won',
      view.here.map(id => h('button', { type: 'button', style: `--c:${player(data, id).colour}`, onclick: () => record(game, advised, { won: [id] }, redraw) }, name(id))),
      h('button.quiet', { type: 'button', onclick: () => record(game, advised, { won: [...view.here] }, redraw) }, 'Nobody, a draw'))));
}

function scores(game, advised, redraw) {
  const inputs = view.here.map(() => h('input', { type: 'number', step: 'any', required: true, inputMode: 'decimal' }));
  return h('form', { onsubmit: e => {
    e.preventDefault();
    record(game, advised, { scores: inputs.map(i => Number(i.value)) }, redraw);
  } }, h('h3', 'Afterwards: points without the head start'),
  h('div.row', view.here.map((id, i) => field(player(data, id).name, inputs[i])), h('button', 'Write it down')));
}

function record(game, advised, { won, scores: points }, redraw) {
  const entry = { id: newId(), game: game.id, at: Date.now(), players: view.starts.map((x, i) => ({ ...x,
    advised: advised.find(a => a.id === x.id).step, ...(points ? { score: points[i] } : {}) })), ...(won ? { won } : {}) };
  const before = marks(game, data.guesses[game.id], recordsOf(data, game.id), data.line[game.id]).length;
  data.records.push(entry); view.starts = null; save();
  const after = marks(game, data.guesses[game.id], recordsOf(data, game.id), data.line[game.id]);
  const names = winners(game, entry).map(id => player(data, id).name);
  redraw();
  say(`${names.length > 1 ? 'A draw' : names[0] + ' won, for real'}. ${after.length > before ? 'A new mark on the door frame.' : 'Written down.'}`);
}

function wall(game, redraw) {
  const records = recordsOf(data, game.id), line = data.line[game.id];
  const seated = data.players.filter(p => data.guesses[game.id]?.[p.id]);
  const m = marks(game, data.guesses[game.id], records, line), all = { game, marks: m, players: data.players, line };
  const count = id => records.filter(r => r.players.some(p => p.id === id)).length;
  const waiting = seated.filter(p => p.id !== line && !m.some(x => x.id === p.id));
  return h('figure', doorFrame(all),
    h('figcaption', inWords(all), waiting.map(p => h('p', `${p.name}’s first mark goes up after ${MEASURED} games. So far: ${count(p.id)}.`)),
      h('label.field', h('span', 'Whose line is it?'), h('select', { onchange: e => { data.line[game.id] = e.target.value; save(); redraw(); } },
        seated.map(p => h('option', { value: p.id, selected: p.id === line }, p.name)))),
      records.length ? h('button.quiet', { type: 'button', onclick: () => print() }, 'Print the door frame') : null));
}

function history(game, redraw) {
  const records = recordsOf(data, game.id).reverse();
  if (!records.length) return null;
  const name = id => player(data, id).name;
  return h('section', h('h2', `${records.length === 1 ? 'One game' : records.length + ' games'} so far`), h('ol.history', records.slice(0, 12).map((r, i) => {
    const w = winners(game, r), given = r.players.filter(p => p.step > 0);
    return h('li', h('span', day(r.at)), h('b', w.length > 1 ? 'a draw' : name(w[0]) + ' won'),
      h('span', given.length ? list(given.map(p => `${name(p.id)}: ${shortStart(game, p.step)}${p.step < p.advised ? ' ★' : ''}`)) : 'no head start'),
      i === 0 ? h('button.quiet', { type: 'button', onclick: () => {
        data.records = data.records.filter(x => x.id !== r.id); view.starts = null; save(); redraw(); say('The last game is rubbed out.');
      } }, 'Rub out') : null);
  })), records.length > 12 ? h('p', `and ${records.length - 12} before that`) : null);
}

export function tablePage(redraw) {
  if (!data.players.length) { view.here = null; view.game = null; return welcome(redraw); }
  view.here = (view.here ?? data.players.slice(0, 2).map(p => p.id)).filter(id => player(data, id));
  const game = allGames().find(g => g.id === view.game), few = view.here.length < 2;
  const ready = game && !few && view.here.length <= game.max;
  const guessed = ready && view.here.every(id => data.guesses[game.id]?.[id]);
  return h('div', { className: game && data.line[game.id] ? 'split' : 'single' },
    h('div', people(redraw), data.players.length > 1 ? shelf(redraw) : null,
      game && few ? h('p.note', 'Choose at least two who play.') : null,
      game && view.here.length > game.max ? h('p.note', `At most ${game.max} can play ${game.name} at once. Let somebody sit this one out.`) : null,
      ready ? guessed ? tonight(game, redraw) : firstGuess(game, redraw) : null,
      game ? history(game, redraw) : null),
    game && data.line[game.id] ? wall(game, redraw) : null);
}
