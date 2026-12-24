// Draws two joined glasses. It knows heights, widths and the tap, nothing about slips or rules.

const FLOOR = 330, TALL = 262, WIDTH = 300, X = { wild: 140, calm: 380 }, PIPE = 372;
const TICKS = Array.from({ length: 24 }, (_, i) => 50 * 2 ** i);
const still = matchMedia('(prefers-reduced-motion: reduce)');
const make = (parent, tag, set = {}) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const k in set) e.setAttribute(k, set[k]);
  return parent.appendChild(e);
};
const mix = (a, b, t) => a + (b - a) * t;
const smooth = t => t * t * (3 - 2 * t);

export function glasses(svg, amount) {
  const now = { wild: 50, calm: 50, share: 0.5, cap: 250, tap: 0, slosh: 0, flow: 0, stream: 0, ghost: null, ticks: true };
  let turn = 0;
  const pipe = make(svg, 'path', { class: 'pipe' }), stream = make(svg, 'path', { class: 'stream' });
  const parts = {};
  for (const side of ['wild', 'calm']) {
    const g = make(svg, 'g');
    parts[side] = {
      water: make(g, 'path', { class: 'water' }), cut: make(g, 'path', { class: 'cut' }),
      ghost: make(g, 'path', { class: 'ghost' }), wall: make(g, 'path', { class: 'wall' }),
      number: make(g, 'text', { class: 'number', 'text-anchor': 'middle' }),
    };
    make(g, 'text', { class: 'name', x: X[side], y: 36, 'text-anchor': 'middle' }).textContent = side;
  }
  const ticks = TICKS.map(v => {
    const g = make(svg, 'g', { class: 'tick' });
    make(g, 'path');
    make(g, 'text', { 'text-anchor': 'middle', x: 260 }).textContent = v.toLocaleString('en');
    return g;
  });
  const tap = make(svg, 'g', { class: 'tap' });
  make(tap, 'circle', { cx: 260, cy: PIPE, r: 27 });
  const handle = make(tap, 'path', { d: `M260 ${PIPE - 38}V${PIPE + 38}` });

  function draw() {
    const y = v => FLOOR - (v / now.cap) * TALL;
    for (const side of ['wild', 'calm']) {
      const p = parts[side], half = WIDTH * (side === 'wild' ? now.share : 1 - now.share) / 2;
      const l = X[side] - half, r = X[side] + half, top = y(now[side]);
      const s = Math.min(1, (FLOOR - top) / 12) * now.slosh * (side === 'wild' ? 1 : -1);
      const m = (l + r) / 2;
      p.water.setAttribute('d', `M${l} ${FLOOR}V${top + s}C${m} ${top + s} ${m} ${top - s} ${r} ${top - s}V${FLOOR}Z`);
      p.wall.setAttribute('d', `M${l} ${FLOOR - TALL - 14}V${FLOOR}H${X[side] - 11}M${X[side] + 11} ${FLOOR}H${r}V${FLOOR - TALL - 14}`);
      const old = now.ghost?.[side];
      const shown = old !== undefined && Math.abs(old - now[side]) * TALL / now.cap > 3;
      p.ghost.setAttribute('d', shown && old > now[side] ? `M${l + 6} ${y(old)}H${r - 6}` : '');
      p.cut.setAttribute('d', shown && old < now[side] ? `M${l + 6} ${y(old)}H${r - 6}` : '');
      p.number.setAttribute('x', X[side]);
      p.number.setAttribute('y', top - 13);
      const v = now[side] * 2 * (side === 'wild' ? now.share : 1 - now.share);
      p.number.textContent = amount(v);
      p.number.setAttribute('font-size', Math.max(13, Math.min(25, 3.2 * half / p.number.textContent.length)));
    }
    ticks.forEach((g, i) => {
      const h = TICKS[i] / now.cap;
      g.style.opacity = !now.ticks || h > 1.02 ? 0 : Math.max(0, Math.min(1, (h - 0.15) * 20));
      g.firstChild.setAttribute('d', `M221 ${y(TICKS[i])}h12M287 ${y(TICKS[i])}h12`);
      g.lastChild.setAttribute('y', y(TICKS[i]) + 5);
    });
    const d = `M${X.wild} ${FLOOR - 2}V${PIPE}H${X.calm}V${FLOOR - 2}`;
    pipe.setAttribute('d', d);
    stream.setAttribute('d', d);
    stream.style.opacity = now.stream;
    stream.style.strokeDashoffset = -now.flow;
    handle.setAttribute('transform', `rotate(${now.tap * 90} 260 ${PIPE})`);
  }

  /** Calls step(0..1) each frame; a newer movement ends this one, and it then resolves to false. */
  function play(ms, step) {
    const mine = turn;
    if (still.matches || document.hidden) { step(1); draw(); return Promise.resolve(true); }
    return new Promise(done => {
      let t0;
      const frame = t => {
        if (mine !== turn) return done(false);
        t0 ??= t;
        const k = Math.min(1, (t - t0) / ms);
        step(k);
        draw();
        k < 1 ? requestAnimationFrame(frame) : done(true);
      };
      requestAnimationFrame(frame);
    });
  }

  // Water stays under four fifths of the glass, so that its number never meets the name above.
  const capFor = (h, base) => { let cap = base; while (Math.max(h.wild, h.calm) > cap * 0.801) cap *= 2; return cap; };

  draw();
  return {
    tap,
    /** Shows a state at once and ends every running movement. */
    set(h, share = 0.5, base = 250, ticks = true) {
      turn++;
      Object.assign(now, h, { share, ticks, cap: capFor(h, base), tap: 0, slosh: 0, stream: 0, ghost: null });
      draw();
    },
    pause: ms => play(ms, () => {}),
    /** The wild glass grows by itself once more, or loses its upper half; the old level stays marked. */
    jump(h, ms = 700) {
      const from = { ...now }, cap = capFor(h, 250);
      now.ghost = { wild: from.wild };
      return play(ms, k => {
        const t = smooth(Math.min(1, k * 1.5));
        now.wild = mix(from.wild, h.wild, t);
        now.cap = from.cap * (cap / from.cap) ** t;
        now.slosh = 9 * Math.sin(k * 22) * (1 - k) ** 2;
      });
    },
    /** Turns the tap, lets the water find its level, and closes the tap again. */
    async flow(h, ms = 1000, base = 250) {
      const from = { ...now }, cap = capFor(h, base), way = Math.sign(from.wild - h.wild) || 1;
      now.ghost = { wild: from.wild, calm: from.calm };
      if (!await play(ms * 0.2, k => { now.tap = smooth(k); })) return false;
      const run = await play(ms, k => {
        const left = (1 - k) ** 2;
        now.wild = mix(h.wild, from.wild, left);
        now.calm = mix(h.calm, from.calm, left);
        now.stream = Math.min(1, k * 8, (1 - k) * 4);
        now.flow = way * 150 * (1 - left);
        if (cap === from.cap) return;
        now.cap = from.cap * (cap / from.cap) ** smooth(k);
      });
      return run && play(ms * 0.2, k => { now.tap = 1 - smooth(k); });
    },
  };
}
