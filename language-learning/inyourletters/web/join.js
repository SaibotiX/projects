// Where somebody puts their own name on a roll, with their own voice if they like.
import { aloud, $, READERS, ask, choice, hear, keep, lettering, make, nameFields, tell } from './common.js';
import { desk, openHead, rollFrom, sealName, secretForName } from './crypto.js';

const LONGEST = 6000;
const page = $('#page');
let roll;
let recording = null;
begin().catch((error) => page.replaceChildren(make('h1', {}, 'The roll did not open'), make('p', {}, error.message)));

async function begin() {
  roll = await rollFrom(location.hash.slice(1));
  if (!roll) { page.replaceChildren(make('h1', {}, 'This link is not whole'), make('p', {}, 'Ask for it again, or copy it to its last letter.')); return; }
  const door = await desk('GET', 'rolls/' + roll.id + '/door');
  const { title } = await openHead(roll, Uint8Array.from(atob(door.head), (c) => c.charCodeAt(0)));
  document.title = 'Your name for ' + title;
  const known = keep.get('entry ' + roll.id);
  let hearer = 'en';
  let round = 0;
  const preview = make('div', {});
  const redraw = async (name) => {
    const turn = ++round;
    if (!name) { preview.replaceChildren(); return; }
    keep.set('name', name);
    try {
      const sign = await ask('sign', { name, reader: hearer, mine: hearer });
      if (turn !== round) return;
      if (!sign) { preview.replaceChildren(make('p', { class: 'note' }, 'The machine cannot read this. Is the language right?')); return; }
      preview.replaceChildren(make('div', { class: 'board' }, make('small', { lang: hearer }, READERS[hearer].greet), lettering(sign, hearer)),
        make('p', {}, hear('hear them read it', { reader: hearer, text: aloud(sign) })));
    } catch (error) { tell(error); }
  };
  const fields = nameFields(known?.name ?? keep.get('name'), redraw);
  const send = make('button', { type: 'button', class: 'main', onclick: () => put(fields.now(), known) }, known ? 'Change my name on the roll' : 'Put my name on the roll');
  page.replaceChildren(make('h1', {}, 'Your name for “' + title + '”'),
    make('p', { class: 'lead' }, 'Somebody will read it out. Enter it here, and they get it in their own letters.'),
    fields.node,
    make('h2', {}, 'What a reader will see'),
    make('p', {}, make('label', { for: 'hearer' }, 'for example somebody who reads '), choice(READERS, hearer, { id: 'hearer', onchange: (e) => { hearer = e.target.value; redraw(fields.now()); } })), preview,
    recorder(),
    door.open ? make('p', {}, send, ' ', known && make('button', { type: 'button', onclick: () => leave(known) }, 'Take my name out'))
      : make('p', { class: 'panel' }, 'The time of this roll is over. Whoever sent you the link can add time.'),
    make('p', { class: 'note' }, 'Your name and voice are locked in this browser. Only whoever holds the reading link of this roll can open them; the others on the roll cannot, and the desk that keeps them cannot either.'));
  redraw(fields.now());
}

function recorder() {
  const box = make('div', { class: 'panel' });
  const idle = () => {
    const start = make('button', { type: 'button', onclick: record }, recording ? 'Say it again' : 'Record my name');
    box.replaceChildren(make('h2', {}, 'Say it yourself'), make('p', {}, 'If you like: say your name once, as you would to a friend. Nothing helps more.'),
      make('p', { class: 'chips' }, start, recording && make('button', { type: 'button', class: 'hear', onclick: () => new Audio(URL.createObjectURL(new Blob([recording]))).play().catch(tell) }, '▸ listen'),
        recording && make('button', { type: 'button', onclick: () => { recording = null; idle(); } }, 'Leave it out')));
  };
  const record = async () => {
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { tell('The browser got no microphone. Allow it for this page, or go on without your voice.'); return; }
    const tape = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
    const parts = [];
    tape.ondataavailable = (event) => parts.push(event.data);
    tape.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      clearTimeout(timer);
      recording = new Uint8Array(await new Blob(parts).arrayBuffer());
      idle();
    };
    const stop = make('button', { type: 'button', class: 'main', onclick: () => tape.stop() }, 'Stop');
    box.replaceChildren(make('h2', {}, 'Say your name now'), make('p', {}, stop));
    stop.focus();
    tape.start();
    const timer = setTimeout(() => tape.state === 'recording' && tape.stop(), LONGEST);
  };
  idle();
  return box;
}

async function put(name, known) {
  if (!name) return tell('Type your name first.');
  try {
    const own = known ?? secretForName();
    await desk('PUT', 'rolls/' + roll.id + '/names/' + own.id, { secret: own.secret, body: await sealName(roll, name, recording) });
    keep.set('entry ' + roll.id, { id: own.id, secret: own.secret, name });
    page.replaceChildren(make('h1', {}, 'You are on the roll, ' + name.n), make('p', { class: 'lead' }, 'You can come back with the same link and this browser to change it or take it out.'),
      make('p', { class: 'chips' }, make('button', { type: 'button', onclick: () => location.reload() }, 'Change something'), make('a', { class: 'button', href: '/' }, 'See how the rest of the world reads you')));
  } catch (error) { tell(error); }
  return undefined;
}

async function leave(known) {
  try {
    await desk('DELETE', 'rolls/' + roll.id + '/names/' + known.id, { secret: known.secret });
    keep.set('entry ' + roll.id, null);
    page.replaceChildren(make('h1', {}, 'Your name is out'), make('p', {}, 'Nothing of it is kept.'));
  } catch (error) { tell(error); }
}
