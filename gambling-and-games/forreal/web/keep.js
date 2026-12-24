import { h, say } from './dom.js';
import { data, clear, merge, toLink, check } from './store.js';

export function keepPage(redraw) {
  const file = h('input', { type: 'file', accept: '.json,application/json', id: 'file', onchange: async () => {
    try {
      const added = merge(check(JSON.parse(await file.files[0].text())));
      say(`Done: ${added} ${added === 1 ? 'game' : 'games'} added to yours.`);
    } catch (e) { say(e instanceof SyntaxError ? 'This is not a file from For Real.' : e.message); }
  } });
  let sure = false;
  const wipe = h('button.quiet', { type: 'button', onclick: () => {
    if (!sure) { sure = true; wipe.textContent = 'Really? Press again to wipe the door frame clean'; return; }
    clear(); say('Everything is gone from this browser.'); redraw();
  } }, 'Delete everything');
  return h('div.single', h('h1', 'Keep and share'),
    h('p.lead', 'Your names and games are kept in this browser and are never sent to us or to anybody. If you clear the browser, they are gone, so keep a copy.'),
    h('div.sheet', h('h2', 'Keep a copy'), h('p', `${data.records.length} ${data.records.length === 1 ? 'game' : 'games'} by ${data.players.length} players.`),
      h('button', { type: 'button', onclick: () => {
        const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' })), download: 'our-door-frame.json' });
        a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 10000); say('Saved as our-door-frame.json.');
      } }, 'Save as a file'), h('label.field', { for: 'file' }, h('span', 'Bring a file back, or add the games from another device'), file)),
    h('div.sheet', h('h2', 'For Grandma, who plays with her too'),
      h('p', 'This link holds the whole door frame. Whoever opens it is asked whether to add your games to their own. The names and games stand in the part after #, which browsers do not send to the website; but whoever gets the link can read them.'),
      h('button', { type: 'button', onclick: async () => {
        const link = await toLink();
        if (link.length > 30000) return say('There are too many games for a link by now. Send the file instead.');
        try { await navigator.clipboard.writeText(link); say('The link is copied. Paste it into a message.'); }
        catch { out.hidden = false; out.value = link; out.select(); say('Copy the link from the box.'); }
      } }, 'Copy the link'), out),
    h('div.sheet', h('h2', 'Start afresh'), wipe));
}
const out = h('input', { type: 'text', readOnly: true, hidden: true, 'aria-label': 'Link' });
