// The words of the game that need no state: rules, help, and one sentence for everything that happens.
export const esc = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const many = (n, one, more = one + 's') => `${n} ${n === 1 ? one : more}`;
const NUMBER = ['no', 'one', 'two', 'three', 'four'];
export const cheques = (n) => `${NUMBER[n] ?? n} ${n === 1 ? 'cheque' : 'cheques'}`;
export const list = (parts) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`);
export const goods = (cards) => list([...new Set(cards)].map((g) => { const n = cards.filter((c) => c === g).length; return n > 1 ? `${n} ${g}` : g; }));

/** Both sides of a deal in words, each as "tea and two cheques". */
export function sides({ from, gives, wants, cheques: count, payer }) {
  const side = (cards, pays) => list([...(cards.length ? [goods(cards)] : []), ...(pays ? [cheques(count)] : [])]);
  return { given: side(gives, count && payer === from), wanted: side(wants, count && payer !== from) };
}

export function happening(e, name, isMe) {
  const N = (i) => `<b>${esc(name(i))}</b>`; const n = (i) => (isMe(i) ? '<b>you</b>' : N(i));   // at the start of a sentence, and inside one
  const deal = e.gives && sides(e);
  switch (e.kind) {
    case 'day': return `<span class="dayline">Day ${e.day}</span>`;
    case 'passed': return e.late ? `${N(e.who)} let the time run out.` : `${N(e.who)} passed.`;
    case 'deal': return `${N(e.from)} gave ${deal.given} to ${n(e.to)} for ${deal.wanted}.`;
    case 'deal_no': return `${N(e.to)} would not give ${deal.wanted} to ${n(e.from)} for ${deal.given}.`;
    case 'bad_paper': return `${N(e.who)} turned down a worthless cheque from ${n(e.other)}.`;
    case 'late': return `A deal fell through: ${n(e.who)} took too long.`;
    case 'beside': return `${N(e.who)} and ${n(e.other)} laid their cheques from ${n(e.about)} side by side.`;
    case 'beside_no': return `${N(e.who)} would not compare cheques from ${n(e.about)} with ${n(e.other)}.`;
    case 'caught': return `<strong class="red">${N(e.who)} ${isMe(e.who) ? 'were' : 'was'} caught:</strong> one coin, two cheques. The pledge goes to ${list(e.by.map(n))}.`;
    case 'evening': return `Evening ${e.day}: the teller paid ${cheques(e.paid)}${e.bounced ? `; <strong class="red">${cheques(e.bounced)} bounced</strong>` : ''}.`;
  }
  return '';
}

export const RULES = `
<h2>The rules</h2>
<p class="lead">Collect cards of a kind. Pay with cheques. Find out in time whose cheques are worth nothing.</p>
<h3>What you bring</h3>
<p>Eight coins. Four are yours to write cheques on. Two are your pledge: you lose them if you are caught. Two go into the prizes.
All coins here are play money without any value. The house takes nothing.</p>
<h3>Three days</h3>
<p>On the first morning a ship brings everybody four cards, on the second and third two more. There are five kinds, seven cards
of each. Each day everybody has two turns. On your turn you do one thing:</p>
<ul>
<li><b>Offer a deal</b> to one player: cards and cheques against cards or cheques. After two refusals your turn ends.</li>
<li><b>Lay cheques side by side</b> with another player who also holds a cheque from the same person. Both of you then see both.</li>
<li><b>Pass.</b></li>
</ul>
<h3>Cheques</h3>
<p>A cheque is written on one of your four coins. Every coin has a picture, such as a blue heron. It is printed on each cheque
on that coin, and nobody has seen it before. Whoever takes your cheque sees that the coin is real. They cannot see
whether you have promised the same coin to somebody else. You may do that. Only the first of those cheques will be paid.</p>
<p>Everybody can see how many cheques you have written. Whoever writes five on four coins has certainly promised one twice.</p>
<h3>Evenings</h3>
<p>At the end of a day the teller takes <b>one</b> cheque from each player. On the third evening the teller takes all of them.
Who stands first in the queue is shown on the table and moves on by one each evening. The pictures of all paid coins are
put up on the board. A cheque on a coin that is already gone bounces.</p>
<h3>Protest</h3>
<p>If you hold a cheque that bounced, or two cheques on one coin were laid side by side, that is proof. Protest: the writer
loses the pledge of two coins to those who hold the proof, and may write no more cheques. After the third evening it is too
late to protest. Whoever got through until then has got away with it.</p>
<h3>Who wins</h3>
<p>A pair of cards is worth 1 point, three of a kind 3, four 6, five 10, and so on. The best collection wins 5 coins, the second 2, the
third 1. If two are equal, the one who wrote fewer cheques is ahead, then the one who sat down later. Cashed cheques and coins
nobody cashed are yours as well. The evening's winner is whoever goes home with the most coins.</p>
<h3>Talk</h3>
<p>You can whisper to anyone. Nobody else can read it, not even the house. What people say about their cheques
may be a lie. What is laid side by side cannot be.</p>`;

export const COINS_HELP = `
<h2>What is a cheque here?</h2>
<p>The coins are real coins of Monero, a digital money, on a private practice network inside this program. They are worth nothing.</p>
<p>A cheque is a finished, signed payment that has not been sent to anybody. Your own browser writes it. The house passes it on
in a sealed letter and cannot read it.</p>
<p>Every Monero coin leaves the same mark when it is spent, whichever payment it is spent in. The picture on a cheque is
drawn from that mark. That is why the same picture means the same coin, and why nobody can fake one.</p>
<p>In Monero nobody can look up how many coins you own or what you have paid. So the one who takes your cheque has to trust you,
or ask around. With money whose accounts are public, everybody could look, and there would be no game.</p>`;
