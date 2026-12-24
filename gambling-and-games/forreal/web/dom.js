// h('button.big', { onclick }, 'text') makes an element; text is never read as markup.
export function h(tag, props, ...children) {
  const [name, ...classes] = tag.split('.'), el = document.createElement(name);
  if (props instanceof Node || typeof props === 'string' || Array.isArray(props)) { children.unshift(props); props = null; }
  if (classes.length) el.className = classes.join(' ');
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'style') el.style.cssText = v; else if (k.startsWith('aria-') || k === 'for' || k === 'role') el.setAttribute(k, v); else el[k] = v;
  }
  el.append(...children.flat(3).filter(c => c !== null && c !== undefined && c !== false));
  return el;
}

const NS = 'http://www.w3.org/2000/svg';
export function s(tag, attributes = {}, ...children) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attributes)) el.setAttribute(k, v);
  el.append(...children);
  return el;
}

export const say = text => { document.getElementById('say').textContent = text; };
export const day = at => new Date(at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: '2-digit' });
export const list = names => names.length < 2 ? names.join('') : names.slice(0, -1).join(', ') + ' and ' + names.at(-1);
// A chance in words that a child can check by counting.
export function odds(p) {
  if (p > 0.44 && p < 0.56) return 'about every second game';
  const ten = Math.round(p * 10);
  if (p < 0.02) return 'hardly ever';
  if (p > 0.98) return 'nearly always';
  return ten < 1 ? `about 1 game in ${Math.round(1 / p)}` : ten > 9 ? 'more than 9 games in 10' : `about ${ten} ${ten === 1 ? 'game' : 'games'} in 10`;
}
