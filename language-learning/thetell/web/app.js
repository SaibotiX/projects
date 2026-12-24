const main = document.querySelector('#main'), sorry = document.querySelector('#sorry');
const WORD = /[\p{L}\p{M}]+(?:['’][\p{L}\p{M}]+)*/gu; // the same words as thetell/ear.py
let languages = {}, purses = [], timer = 0, turn = 0;

function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split('.');
  const node = document.createElement(name);
  if (classes.length) node.className = classes.join(' ');
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
  return node;
}

const xmr = pico => (pico / 1e12).toFixed(6).replace(/(\.\d{3}\d*?)0+$/, '$1');

let quiet = 0;
function complain(text, good = false) {
  sorry.textContent = text;
  sorry.className = good ? 'good' : '';
  sorry.hidden = false;
  clearTimeout(quiet);
  quiet = setTimeout(() => { sorry.hidden = true; }, 8000);
}

async function ask(name, body = {}) {
  let answer;
  try {
    answer = await fetch('/api/' + name, {
      method: 'POST', body: JSON.stringify(body),
      headers: {'X-The-Tell': '1', 'X-Card': localStorage.card ?? '', 'Content-Type': 'application/json'},
    });
  } catch {
    throw new Error('The game does not answer. Is it still running? Your card is safe in this browser.');
  }
  const said = await answer.json();
  if (!answer.ok) throw new Error(said.sorry);
  return said;
}

/** Runs what a button does; shows what went wrong and lets the button be pressed again. */
const press = work => async event => {
  event?.preventDefault();
  const button = event?.submitter ?? event?.currentTarget;
  if (button) button.disabled = true;
  sorry.hidden = true;
  try { await work(); } catch (error) { complain(error.message); }
  if (button) button.disabled = false;
};

async function refreshCard() {
  const me = await ask('me');
  ({languages, purses} = me);
  document.querySelector('#purse').textContent = me.balance ? `My card: ${xmr(me.balance)}` : 'My card';
  return me;
}

function show(...nodes) { main.replaceChildren(...nodes.flat(Infinity).filter(Boolean)); }

/** A line of text with each word handed to `dress(word, number)`, which gives a node or the word. */
function dressed(text, dress) {
  const out = [];
  let end = 0, number = 0;
  for (const match of text.matchAll(WORD)) {
    const after = match.index + match[0].length, sign = text.slice(after).match(/^[^\s\p{L}]*/u)[0];
    out.push(text.slice(end, match.index), h('span.whole', {}, dress(match[0], number++), sign));
    end = after + sign.length;
  }
  return [...out, text.slice(end)];
}

function choice(name, legend, options, chosen) {
  return h('fieldset', {}, h('legend', {}, legend), h('div.choice', {}, options.map(([value, text, small]) =>
    h('label', {}, h('input', {type: 'radio', name, value, checked: String(value) === String(chosen)}),
      h('span', {}, text, small && h('small', {}, small))))));
}

/** Stamps on the same word of the same line become one, with everybody who set them. */
function together(stamps, key) {
  const groups = new Map();
  for (const stamp of stamps) groups.set(key(stamp), [...(groups.get(key(stamp)) ?? []), stamp]);
  return [...groups.values()];
}

const roles = [['traveller', 'I am learning it', 'I sit down as a traveller and hide it'],
  ['local', 'I grew up with it', 'I look for travellers']];

// Front page

function tasteBox(language) {
  const box = h('section');
  const load = async () => {
    const taste = await (await fetch('/api/taste?language=' + language)).json();
    const verdict = h('div', {'aria-live': 'polite'});
    const guess = (line, place) => {
      box.querySelectorAll('.said').forEach((said, i) => said.replaceChildren(...dressed(taste.lines[i], (word, n) =>
        i === taste.learner && n === taste.place ? h('span.tell', {}, word)
          : i === line && n === place ? h('span.tell.wrong', {}, word) : word)));
      const right = line === taste.learner;
      verdict.replaceChildren(h('div.verdict', {},
        h('p.big', {}, right ? (place === taste.place ? 'You heard it.' : 'Right person. The word was another one.') : `No, ${'ABCD'[line]} grew up with it. The learner is ${'ABCD'[taste.learner]}.`),
        h('p', {}, 'A local would say: ', h('b', {}, taste.instead)), h('p', {}, taste.why)),
      h('div.row', {}, h('button.plain', {onclick: press(load)}, 'Another one'),
        h('button', {onclick: () => document.querySelector('#sit').scrollIntoView({behavior: 'smooth'})}, 'Now see how long you last')));
    };
    box.replaceChildren(
      h('p.question', {lang: language}, taste.question),
      ...taste.lines.map((line, i) => h('div.strip.s' + i, {}, h('div.who', {}, 'ABCD'[i]),
        h('div.said', {lang: language}, dressed(line, (word, n) => h('button.word', {onclick: () => guess(i, n)}, word))))),
      verdict,
      h('p.quiet', {}, 'Example lines, written by an AI for practice.'));
  };
  load().catch(error => complain(error.message));
  return box;
}

async function home() {
  await refreshCard();
  let language = localStorage.language ?? 'en';
  const holder = h('div', {}, tasteBox(language));
  const pick = choice('language', 'Language', Object.entries(languages), language);
  const purse = choice('purse', 'Purse', purses.map(p => [p, p ? xmr(p) : 'No purse', p ? 'worthless test coins' : 'play for nothing']), 0);
  const sit = h('form', {onsubmit: event => event.preventDefault()}, pick,
    choice('role', 'And you?', roles, 'traveller'), purse,
    h('p.quiet', {}, 'Each traveller at the table lays down one purse, split into five coins. A traveller caught at the first question loses all five, at the last question one, and never caught none. The house takes nothing.'));
  const lobby = h('div');
  const open = (computers, isPublic) => press(async () => {
    const chosen = new FormData(sit);
    const table = await ask('open', {language: chosen.get('language'), traveller: chosen.get('role') === 'traveller',
      purse: Number(chosen.get('purse')), computers, public: isPublic});
    location.hash = '#/t/' + table.id;
  });
  pick.addEventListener('change', event => {
    language = localStorage.language = event.target.value;
    holder.replaceChildren(tasteBox(language));
  });
  sit.append(h('div.row', {}, h('button', {type: 'button', onclick: open(true, false)}, 'Play now, with the computer'),
    h('button.plain', {type: 'button', onclick: open(false, false)}, 'Invite friends'),
    h('button.plain', {type: 'button', onclick: open(false, true)}, 'Wait for strangers')));
  show(h('h1', {}, 'Which word gives you away?'),
    h('p', {}, 'Four people answer one question. Three grew up with the language, one is learning it. Tap the word that gives the learner away.'),
    holder,
    h('section', {id: 'sit'}, h('h2', {}, 'Sit down at a table'),
      h('p', {}, 'If you learn a language, people are too polite to tell you what still sounds foreign. Here you pretend to be one of them for five questions. Each of the others has one stamp, and puts it on the word that gave you away.'),
      sit, lobby),
    h('details', {}, h('summary', {}, 'Why is there money in it?'),
      h('p', {}, 'A stranger who reads your sentences closely and tells you the truth does you a favour. Your purse pays for it: a few cents for each question, to somebody in another country whose name you never learn.'),
      h('p', {}, 'No bank does that. The purse is therefore in Monero, internet money that shows nobody who paid whom, or how much. That matters here too: on an open ledger, anyone could look up which player always pays as a traveller.'),
      h('p', {}, 'On this machine all coins are worthless test coins.')),
    h('p.quiet', {}, 'Computer players compare what you write with sentences by native speakers from tatoeba.org (CC BY 2.0). They notice wrong endings and small words, not wrong meaning.'));
  const tables = await ask('lobby');
  if (tables.length) lobby.append(h('h3', {}, 'Tables waiting for somebody'), h('div.row', {}, tables.map(t =>
    h('a.button', {href: '#/t/' + t.id}, `${languages[t.language]}, ${t.seats} of 4 seats, ${t.purse ? 'purse ' + xmr(t.purse) : 'no purse'}`))));
}

// Table

async function table(id) {
  await refreshCard();
  const mine = turn;
  let state = null, chosen = null, draft = '', instead = '', said = '';
  const act = (what, more = {}) => ask('act', {table: id, do: what, ...more});
  const does = (what, more) => press(async () => draw(await act(what, more?.())));

  const strip = (number, content, small) => {
    const seat = state.seats[number];
    return h('div.strip.s' + number, {}, h('div.who', {}, seat.name,
      h('small', {}, small ?? (number === state.me ? 'you' : seat.computer ? 'computer' : 'a person'))), h('div.said', {lang: state.language}, content));
  };
  const steps = () => h('div.steps', {role: 'img', 'aria-label': `Question ${state.question + 1} of 5`},
    [0, 1, 2, 3, 4].map(i => h(i <= state.question ? 'i.on' : 'i')));
  const secret = () => h('div.secret', {}, h('p', {}, state.traveller
    ? 'Only you see this: you are a traveller. Sound as if you grew up here.'
    : 'Only you see this: you are a local. Somebody here may not be.'));
  const clock = () => state.seconds !== null && h('p.quiet', {}, `About ${state.seconds} seconds left for this step.`);

  const screens = {
    waiting() {
      return [h('h1', {}, 'Four chairs'), secret(),
        h('p', {}, `${languages[state.language]}. ${state.purse ? 'Each traveller lays down ' + xmr(state.purse) + '.' : 'No purse.'} Nobody is told who is a traveller, or how many there are.`),
        h('div', {}, [0, 1, 2, 3].map(i => i < state.seats.length ? strip(i, i === state.me ? 'This is your name at the table.' : 'has sat down')
          : h('div.strip', {}, h('div.who', {}, 'Empty'), h('div.said', {}, '')))),
        h('h3', {}, 'Send this address to the others'), h('code', {}, location.href),
        h('div.row', {}, h('button', {onclick: does('start')}, state.seats.length === 4 ? 'Begin' : 'Begin, the computer takes the empty chairs'),
          h('button.plain', {onclick: press(async () => { await act('leave'); location.hash = '#/'; })}, 'Stand up'))];
    },
    writing() {
      const question = h('p.question', {lang: state.language}, state.questions.at(-1));
      if (state.ready) return [steps(), question, h('p', {'aria-live': 'polite'}, `You have answered. Waiting for ${state.waiting_for} more.`), clock()];
      const field = h('textarea', {id: 'answer', maxLength: 200, value: draft, lang: state.language, spellcheck: false,
        autocomplete: 'off', oninput: event => { draft = event.target.value; },
        onpaste: event => { event.preventDefault(); complain('Write it yourself. A pasted answer teaches you nothing.'); },
        onkeydown: event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); field.form.requestSubmit(); } }});
      setTimeout(() => field.focus());
      return [steps(), state.question === 0 && secret(), question,
        h('form', {onsubmit: press(async () => { const next = await act('write', {text: draft}); draft = ''; draw(next); })},
          h('label', {htmlFor: 'answer'}, `Your answer in ${languages[state.language]}, one or two sentences`), field,
          h('div.row', {}, h('button', {}, 'Say it'), h('span.quiet', {}, 'All answers are shown at the same time.'))), clock()];
    },
    reading() {
      const word = (seat, question) => (text, place) => {
        const stamped = state.stamp && state.stamp.seat === seat && state.stamp.question === question && state.stamp.place === place;
        if (stamped) return h('span.tell', {}, text);
        if (state.stamp || seat === state.me) return text;
        const isChosen = chosen && chosen.seat === seat && chosen.question === question && chosen.place === place;
        return h(isChosen ? 'button.word.chosen' : 'button.word', {'aria-pressed': String(Boolean(isChosen)),
          onclick: () => { chosen = {seat, question, place, text}; draw(state, true); }}, text);
      };
      const lines = question => state.seats.map((seat, i) => strip(i, seat.lines[question]
        ? dressed(seat.lines[question], word(i, question)) : h('span.silence', {}, 'said nothing')));
      const dock = chosen && !state.stamp
        ? h('form.dock', {onsubmit: press(async () => { const next = await act('stamp', {...chosen, instead}); chosen = null; draw(next); })},
          h('label', {htmlFor: 'instead'}, `“${chosen.text}” gives ${state.seats[chosen.seat].name} away. What would you have said?`),
          h('input', {type: 'text', id: 'instead', maxLength: 80, value: instead, autocomplete: 'off', oninput: event => { instead = event.target.value; }}),
          h('div.row', {}, h('button.stamp', {}, 'Use my one stamp'), h('button.plain', {type: 'button', onclick: () => { chosen = null; draw(state, true); }}, 'Not yet')))
        : h('div.dock', {}, state.ready ? h('p', {}, `Waiting for ${state.waiting_for} more.`) : [
          h('p', {}, state.stamp ? `Your stamp is on ${state.seats[state.stamp.seat].name}. You will learn at the end whether you were right.`
            : 'Does a word sound foreign? Tap it. You have one stamp for the whole game, and an early one wins more.'),
          h('div.row', {}, h('button', {onclick: does('next')}, state.question < 4 ? 'Next question' : 'Open the papers'))]);
      return [steps(), h('p.question', {lang: state.language}, state.questions.at(-1)), h('div', {}, lines(state.question)), clock(),
        state.question > 0 && h('details', {}, h('summary', {}, 'What they said before'), state.questions.slice(0, -1).map((q, i) =>
          [h('h3', {lang: state.language}, q), h('div', {}, lines(i))])), dock];
    },
    open() {
      const me = state.seats[state.me];
      const against = number => state.seats.map((other, by) => ({...other.stamp, by})).filter(s => s.seat === number);
      const caught = against(state.me), lasted = me.kept.filter(Boolean).length;
      const own = me.stamp && state.seats[me.stamp.seat];
      const headline = state.traveller ? (caught.length ? `You lasted ${lasted} of 5` : 'Nobody noticed') :
        !me.stamp ? 'You kept your stamp' : own.traveller ? `You caught ${own.name}` : `${own.name} grew up with it`;
      const coins = seat => h('span.coins', {role: 'img', 'aria-label': `${seat.kept.filter(Boolean).length} of 5 kept`}, seat.kept.map(k => h(k ? 'i' : 'i.gone')));
      const papers = state.seats.map((seat, i) => {
        const stamps = against(i);
        const shown = seat.lines.map((line, q) => {
          const here = stamps.filter(s => s.question === q), slip = seat.slips[q];
          return h('div.old', {lang: state.language}, line ? dressed(line, (text, n) => here.some(s => s.place === n)
            ? h(seat.traveller ? 'span.tell' : 'span.tell.wrong', {}, text) : text) : h('span.silence', {}, 'said nothing'),
          slip && h('span.quiet', {}, ` (a local: ${slip.instead})`));
        });
        return strip(i, shown, h('span', {}, i === state.me ? 'you, ' : seat.computer ? 'computer, ' : '', seat.traveller ? 'traveller ' : 'local',
          seat.traveller && coins(seat), state.purse > 0 && h('small', {}, 'takes home ' + xmr(seat.home))));
      });
      return [h('h1', {}, headline),
        state.traveller && h('p', {}, h('b', {}, 'Your five coins: '), coins(me), state.purse ? ` You take home ${xmr(me.home)} of ${xmr(me.purse)}.` : ' There was no purse.'),
        !state.traveller && h('p', {}, me.home ? `You take home ${xmr(me.home)}.` : own?.traveller && !own.purse ? 'There was no purse to win from.' : 'You win nothing this time.'),
        together(caught, s => s.question + ' ' + s.place + ' ' + s.instead).map(([s, ...others]) => h('div.verdict', {}, h('p.big', {}, `${[s, ...others].map(o => state.seats[o.by].name + (state.seats[o.by].computer ? ' (computer)' : '')).join(' and ')} stamped “${[...me.lines[s.question].matchAll(WORD)][s.place][0]}” ${[...new Set([s, ...others].map(o => o.at + 1))].map(n => 'at question ' + n).join(' and ')}`),
          h('p', {}, state.seats[s.by].computer ? 'The computer has heard: ' : 'A local would say: ', h('b', {lang: state.language}, s.instead)), s.note && h('p.quiet', {}, s.note),
          !state.traveller && h('p.quiet', {}, 'You grew up with it, so this stamp won nothing.'))),
        state.traveller && !caught.length && state.seats.some(s => s.computer) && h('p.quiet', {}, 'Computer players hear wrong endings and small words. They are deaf to wrong meaning and tone. For the truth, play with people.'),
        h('h2', {}, 'All papers open'), h('div', {}, papers),
        state.seats.filter(s => !s.computer).length > 1 && [h('h2', {}, 'Ask them'), h('div.chat', {'aria-live': 'polite'}, state.chat.map(c => h('p.s' + c.seat, {}, h('b', {}, state.seats[c.seat].name + ': '), c.text))),
          h('form.row', {onsubmit: press(async () => { const next = await act('say', {text: said}); said = ''; draw(next); })},
            h('input', {type: 'text', maxLength: 300, value: said, 'aria-label': 'Say something to the table', placeholder: 'Why does it sound wrong?', oninput: event => { said = event.target.value; }}), h('button', {}, 'Say'))],
        h('div.row', {}, h('button', {onclick: press(async () => {
          const next = await ask('open', {language: state.language, traveller: state.traveller, purse: state.purse, computers: true});
          location.hash = '#/t/' + next.id;
        })}, 'Again, with the computer'), h('a.button', {href: '#/book'}, 'My tells'))];
    },
  };

  function draw(next, always = false) {
    if (mine !== turn) return;
    const fresh = state?.phase !== next.phase || state?.question !== next.question;
    if (!always && state?.version === next.version) return;
    const focused = document.activeElement?.id;
    if (fresh) { chosen = null; instead = ''; }
    state = next;
    show(screens[state.phase]());
    if (focused) document.getElementById(focused)?.focus();
    else if (chosen) document.getElementById('instead')?.focus();
    if (fresh) { scrollTo(0, 0); if (state.phase === 'open') refreshCard().catch(() => {}); }
  }

  const watch = async () => {
    if (mine !== turn) return;
    try { draw(await act('look')); } catch (error) { complain(error.message); }
    timer = setTimeout(watch, 1500);
  };
  try {
    draw(await act('look'));
    timer = setTimeout(watch, 1500);
  } catch {
    const invited = await ask('invited', {table: id});
    if (invited.phase !== 'waiting') throw new Error('This table has already begun.');
    const form = h('form', {onsubmit: press(async () => {
      draw(await act('join', {traveller: new FormData(form).get('role') === 'traveller'}));
      timer = setTimeout(watch, 1500);
    })}, choice('role', 'And you?', roles, 'local'), h('button', {}, 'Sit down'));
    show(h('h1', {}, `A table for ${languages[invited.language]}`),
      h('p', {}, 'Everybody answers five questions as if they had grown up with the language. Some have not. You have one stamp, for the word that gives somebody away.'),
      h('p', {}, invited.purse ? `A traveller lays down ${xmr(invited.purse)} and loses coins when caught. A local pays nothing.` : 'There is no purse at this table.'), form);
  }
}

// What gave me away

async function book() {
  await refreshCard();
  const {evenings, tells} = await ask('book');
  if (!evenings.length) return show(h('h1', {}, 'My tells'), h('p', {}, 'Words that gave you away are collected here, with what a local would have said. Play as a traveller first.'), h('a.button', {href: '#/'}, 'Sit down at a table'));
  show(h('h1', {}, 'What gives me away'), Object.keys(languages).filter(l => evenings.some(e => e.language === l)).map(language => {
    const nights = evenings.filter(e => e.language === language).slice(-16), marks = tells.filter(t => t.language === language);
    return h('section', {}, h('h2', {}, languages[language]), h('p', {}, 'Questions you lasted, game by game, out of five:'),
      h('div.bars', {role: 'img', 'aria-label': nights.map(n => n.lasted).join(', ')}, nights.map(n => { const bar = h('div', {}, n.lasted); bar.style.height = 20 + n.lasted * 16 + '%'; return bar; })),
      h('h3', {}, marks.length ? 'The words' : 'No word has given you away yet.'),
      together(marks, t => t.line + t.place + t.instead).map(([t, ...more]) => h('div.entry', {}, h('div.said', {lang: language}, dressed(t.line, (text, n) => n === t.place ? h('span.tell', {}, text) : text)),
        h('p', {}, more.length > 0 && `Stamped ${more.length + 1} times. `, t.computer ? 'The computer has heard: ' : 'A local would say: ', h('b', {lang: language}, t.instead)), t.note && h('p.quiet', {}, t.note))));
  }));
}

// Card

async function card() {
  const me = await refreshCard();
  const pocket = h('p.quiet', {}, 'Asking the test wallet …');
  const address = h('input', {type: 'text', id: 'address', autocomplete: 'off', spellcheck: false});
  const look = async () => {
    const wallet = await ask('pocket');
    pocket.replaceChildren(`For trying this alone, there is a second wallet on this machine that stands for your own. It holds ${xmr(wallet.balance)} test coins. `,
      h('button.plain', {type: 'button', onclick: () => { address.value = wallet.address; }}, 'Use its address'));
  };
  show(h('h1', {}, 'My card'), h('p.big', {}, `${xmr(me.balance)} on it`),
    h('p', {}, 'The card lives in this browser and knows no name. Purses come from it, and what you win goes to it. While coins are on it, the host of the game holds them for you.'),
    h('h2', {}, 'Get coins'),
    h('p', {}, 'Press the button for 0.05 worthless test coins, sent by a real payment on a private Monero chain. It takes some seconds.'),
    h('div.row', {}, h('button', {onclick: press(async () => { await ask('coins'); await card(); })}, 'Get test coins')),
    h('details', {}, h('summary', {}, 'Or pay in from a wallet'), h('p', {}, 'This address belongs to your card alone. Coins appear after ten confirmations.'), h('code', {}, me.address)),
    h('h2', {}, 'Take everything out'),
    h('form', {onsubmit: press(async () => { const done = await ask('take_out', {address: address.value}); await card(); complain(`Sent ${xmr(done.sent)}, minus the fee of the network.`, true); })},
      h('label', {htmlFor: 'address'}, 'Monero address of your wallet'), address, pocket, h('div.row', {}, h('button', {}, 'Send it all'))),
    me.moves.length > 0 && [h('h2', {}, 'What happened'), h('table', {}, me.moves.map(m => h('tr', {}, h('td', {}, m.kind), h('td', {}, new Date(m.at * 1000).toLocaleString()), h('td', {}, (m.amount > 0 ? '+' : '−') + xmr(Math.abs(m.amount))))))],
    h('details', {}, h('summary', {}, 'Move this card to another browser'), h('p', {}, 'Whoever has this code has your coins and your tells. Open the game there and enter it.'), h('code', {}, localStorage.card),
      h('form', {onsubmit: press(async () => {
        const old = localStorage.card;
        localStorage.card = document.querySelector('#code').value.trim();
        try { await card(); } catch (error) { localStorage.card = old; throw error; }
      })}, h('label', {htmlFor: 'code'}, 'Use a code from another browser'), h('input', {type: 'text', id: 'code', autocomplete: 'off'}), h('div.row', {}, h('button.plain', {}, 'Use this card')))));
  look().catch(error => { pocket.textContent = error.message; });
}

async function route() {
  turn++;
  clearTimeout(timer);
  try {
    if (!localStorage.card) localStorage.card = (await ask('card')).card;
    const [, page, id] = location.hash.split('/');
    await (page === 't' ? table(id) : page === 'book' ? book() : page === 'card' ? card() : home());
  } catch (error) {
    show(h('h1', {}, 'That did not work'), h('p', {}, error.message), h('a.button', {href: '#/'}, 'To the front page'));
  }
}
addEventListener('hashchange', route);
route();
