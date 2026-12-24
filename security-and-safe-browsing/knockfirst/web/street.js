// The street: one painted front for each piece of an address. All fronts are built alike, so that
// nothing but the text tells which one is the house.

const calm = matchMedia('(prefers-reduced-motion: reduce)');
const make = (name, className, parent, text) => {
  const e = document.createElement(name);
  e.className = className;
  if (text !== undefined) e.textContent = text;
  parent?.append(e);
  return e;
};
export const pause = ms => calm.matches ? Promise.resolve() : new Promise(r => setTimeout(r, ms));
const play = (e, frames, options) => e.animate(frames,
  { fill: 'forwards', ...options, ...(calm.matches && { duration: 1, delay: 0 }) }).finished.catch(() => {});

export class Street {
  constructor(place, link, onKnock) {
    this.place = place;
    place.replaceChildren();
    place.classList.remove('found');
    this.fronts = link.fronts.map((front, i) => {
      const e = make(onKnock ? 'button' : 'div', 'front look' + (i * 2 + link.fronts.length) % 3, place);
      const face = make('span', 'face', e);
      make('span', 'roof', face);
      const wall = make('span', 'wall', face), sign = make('span', 'sign', wall);
      [...front.text].forEach((c, at) => make('span', front.crooked?.includes(at) ? 'letter crooked' : 'letter', sign, c));
      make('span', 'window', wall);
      make('span', 'leaf', make('span', 'door', wall));
      make('span', 'window', wall);
      make('span', 'dust', e);
      const it = { ...front, e, face, down: false };
      if (onKnock) {
        e.type = 'button';
        e.setAttribute('aria-label', 'Knock on ' + front.text);
        e.onclick = () => onKnock(it);
      }
      return it;
    });
    this.house = this.fronts.filter(f => f.kind === 'house');
  }

  shake(front) {
    return play(front.face, [0, 1, 0, 1, 0].map(v => ({ transform: `translateY(${v * 2}px) rotate(${v * -0.7}deg)` })),
      { duration: 330, fill: 'none' });
  }

  // Away from us, around its foot, like a film set with no house behind it.
  async fall(front, delay = 0) {
    if (front.down) return;
    front.down = true;
    front.e.disabled = true;
    play(front.e.querySelector('.dust'), [
      { opacity: 0, transform: 'scale(.3,.2)' }, { opacity: 0.9, transform: 'scale(.8,.8)', offset: 0.3 },
      { opacity: 0, transform: 'scale(1.25,1)' },
    ], { duration: 800, delay: delay + 600 });
    await play(front.face, [
      { transform: 'rotateX(0)', easing: 'cubic-bezier(.6,0,.9,.6)' },
      { transform: 'rotateX(87deg)', offset: 0.68, easing: 'ease-out' },
      { transform: 'rotateX(79deg)', offset: 0.82, easing: 'ease-in' },
      { transform: 'rotateX(88deg)' },
    ], { duration: 950, delay });
  }

  open() {
    this.house.forEach(f => { f.e.classList.add('lit'); f.e.disabled = true; });
    return play(this.house[0].e.querySelector('.leaf'), [{ transform: 'rotateY(0)' }, { transform: 'rotateY(-105deg)' }],
      { duration: 700, easing: 'ease-in-out' });
  }

  // All paint falls, from both ends towards the house.
  clear() {
    const first = this.fronts.indexOf(this.house[0]), n = this.fronts.length;
    return Promise.all(this.fronts.map((f, i) => f.kind !== 'house' && this.fall(f, 130 * (i < first ? i : n - 1 - i))));
  }

  // The pieces of the house move together: name and ending belong to one door.
  async gather() {
    const before = this.house.map(f => f.e.getBoundingClientRect());
    this.fronts.forEach(f => { f.e.hidden = f.kind !== 'house'; });
    this.place.classList.add('found');
    const look = this.house[0].e.className;
    this.house.forEach((f, i) => {
      f.e.className = look + (i ? ' joined-left' : '') + (i < this.house.length - 1 ? ' joined-right' : '');
    });
    await Promise.all(this.house.map((f, i) => {
      const now = f.e.getBoundingClientRect();
      return play(f.e, [{ transform: `translate(${before[i].x - now.x}px, ${before[i].y - now.y}px)` }, { transform: 'none' }],
        { duration: 800, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'none' });
    }));
    for (const l of this.place.querySelectorAll('.crooked')) {
      l.classList.add('hangs');
      play(l, [0, 40, 8, 30, 16, 22].map(d => ({ transform: `rotate(${d}deg)` })), { duration: 1300, easing: 'ease-in-out' });
    }
  }
}

// Somebody who finds the house by walking, for the lesson.
export class Walker {
  constructor(street) {
    this.street = street;
    const NS = 'http://www.w3.org/2000/svg', body = document.createElementNS(NS, 'path');
    this.e = document.createElementNS(NS, 'svg');
    this.e.setAttribute('viewBox', '0 0 26 58');
    this.e.setAttribute('class', 'walker');
    body.setAttribute('d', 'M13 0a8 8 0 1 1 0 16 8 8 0 0 1 0-16zM4 20h18l3 22h-5v16h-5V44h-4v14H6V42H1z');
    this.e.append(body);
    street.place.append(this.e);
    this.stand(0, 0);
  }

  stand(i, part) {
    const e = this.street.fronts[i].e;
    this.row = e.offsetTop;
    this.x = e.offsetLeft + e.offsetWidth * part - 13;
    this.put(this.x, 0);
  }

  put(x, hop) {
    this.e.style.transform = `translate(${x}px, ${this.row + this.street.fronts[0].e.offsetHeight - 65 - hop}px)`;
  }

  // part: 0 is the left edge of that front, 1 the right one. On a narrow page the street has rows.
  async to(i, part, forward) {
    const e = this.street.fronts[i].e;
    if (e.offsetTop !== this.row) this.stand(i, forward ? 0 : 1);
    const from = this.x, way = e.offsetLeft + e.offsetWidth * part - 13 - from;
    const time = calm.matches ? 0 : Math.abs(way) * 5.5;
    const start = performance.now();
    for (let t = 0; t < 1;) {
      const now = await new Promise(requestAnimationFrame);
      t = time ? Math.min(1, Math.max(0, (now - start) / time)) : 1;
      this.put(from + way * t, calm.matches ? 0 : Math.abs(Math.sin(t * way / 24)) * 5);
    }
    this.x = from + way;
    this.put(this.x, 0);
  }

  async walk() {
    const slash = this.street.fronts.findIndex(f => f.kind === 'room');
    for (let i = 0; i < slash; i++) await this.to(i, 1, true);
    await pause(500);
    for (let i = slash - 1; this.street.fronts[i].kind === 'house'; i--) await this.to(i, 0.5, false);
    await this.street.open();
    await this.street.clear();
  }
}
