/* The one object: two trapezes, a net and a rolled note. Everything drawn is what really happens. */
"use strict";
const Scene = (() => {
  const INK = "#1d1a3d", WHITE = "#fff9f2", SUN = "#ffd447", LIGHT = "#fbc3ae";
  const ROPE = 230, LEFT = [300, -60], RIGHT = [700, -60], PACE = 2.5, FLIGHT = 1.15, TURN = 2 * Math.PI;
  const NET = 415;
  const lerp = (a, b, t) => a + (b - a) * t;
  const mix = (p, q, t) => p.map((v, i) => Array.isArray(v) ? mix(v, q[i], t) : lerp(v, q[i], t));
  const clamp = t => Math.max(0, Math.min(1, t));
  const smooth = t => (t = clamp(t), t * t * (3 - 2 * t));
  const along = (p, angle, n, side = 0) =>
    [p[0] + Math.sin(angle) * n + Math.cos(angle) * side, p[1] + Math.cos(angle) * n - Math.sin(angle) * side];

  /* A body is a list of joints: hand, shoulder, hip, knee, foot, head. */
  function hanging(hand, angle, bend) {
    const shoulder = along(hand, angle, 46), hip = along(shoulder, angle, 50);
    const knee = along(hip, angle, 30, bend), foot = along(knee, angle, 30, -bend * 1.4);
    return [hand, shoulder, hip, knee, foot, along(shoulder, angle, -17, 17)];
  }
  function sitting(x, y) {
    return [[x + 34, y - 36], [x - 8, y - 56], [x - 14, y - 8], [x + 22, y - 32], [x + 46, y - 4], [x, y - 80]];
  }
  function catching(bar, angle, reach) {
    const hip = along(bar, angle, 32), shoulder = along(hip, angle, 50);
    const hand = mix(along(shoulder, angle, 4, 34), along(shoulder, angle - .3, 48), reach);
    return [hand, shoulder, hip, bar, along(bar, angle, 14, 30), along(shoulder, angle, 19, 17)];
  }
  const line = (points, colour, width) =>
    '<polyline points="' + points.map(p => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ") +
    '" fill="none" stroke="' + colour + '" stroke-width="' + width + '" stroke-linecap="round" stroke-linejoin="round"/>';
  function person([hand, shoulder, hip, knee, foot, head]) {
    return line([hip, knee, foot], INK, 15) + line([shoulder, hip], INK, 24) + line([hand, shoulder], INK, 12) +
      '<circle cx="' + head[0].toFixed(1) + '" cy="' + head[1].toFixed(1) + '" r="17" fill="' + INK + '"/>';
  }
  function catcher([hand, shoulder, hip, knee, foot, head], angle, penny) {
    const face = penny
      ? '<circle r="19" fill="' + SUN + '" stroke="' + INK + '" stroke-width="4"/><text y="8" font-size="23" text-anchor="middle" transform="rotate(180)">1</text>'
      : '<rect x="-18" y="-17" width="36" height="34" rx="6" fill="' + SUN + '" stroke="' + INK + '" stroke-width="4"/><circle cx="-7" r="3.6" fill="' + INK + '"/><circle cx="7" r="3.6" fill="' + INK + '"/>';
    const limbs = (colour, more) => line([hip, knee, foot], colour, 13 + more) + line([shoulder, hip], colour, 22 + more) + line([hand, shoulder], colour, 10 + more);
    return limbs(INK, 7) + limbs(WHITE, 0) +
      '<g transform="translate(' + head[0].toFixed(1) + " " + head[1].toFixed(1) + ") rotate(" + (180 - angle * 57.3).toFixed(1) + ')">' + face + "</g>";
  }
  function trapeze(pivot, bar, angle) {
    const a = along(bar, angle, 0, -24), b = along(bar, angle, 0, 24);
    return line([[pivot[0] - 24, pivot[1]], a], INK, 3) + line([[pivot[0] + 24, pivot[1]], b], INK, 3) + line([a, b], INK, 9);
  }
  function net(x, sag) {
    let s = "";
    const at = u => NET + 34 * (1 - (2 * u - 1) ** 2) + sag * Math.exp(-((((80 + 840 * u) - x) / 130) ** 2));
    for (const row of [0, 16]) {
      const points = [];
      for (let i = 0; i <= 42; i++) points.push([80 + 20 * i, at(i / 42) + row + (i % 2 ? 8 : 0)]);
      s += line(points, WHITE, 3);
    }
    return s + line([[80, NET - 30], [80, 480]], INK, 9) + line([[920, NET - 30], [920, 480]], INK, 9);
  }
  const escape = t => t.replace(/[&<>"]/g, c => "&#" + c.charCodeAt(0) + ";");
  function note(text, open) {
    const size = Math.min(30, 470 / Math.max(text.length, 1) * 1.15), wide = 290, h = 66 * open;
    return line([[500, -5], [500, 16]], INK, 3) +
      (open > 0 ? '<rect x="' + (500 - wide / 2) + '" y="18" width="' + wide + '" height="' + h.toFixed(1) + '" fill="' + WHITE + '"/>' +
        '<text x="500" y="' + (56 - 66 * (1 - open)).toFixed(1) + '" font-size="' + size.toFixed(1) + '" text-anchor="middle" clip-path="url(#open)">' + escape(text) + "</text>" : "") +
      '<clipPath id="open"><rect x="300" y="18" width="400" height="' + h.toFixed(1) + '"/></clipPath>' +
      '<rect x="' + (500 - wide / 2 - 6) + '" y="' + (12 + h).toFixed(1) + '" width="' + (wide + 12) + '" height="' + (22 - 10 * open).toFixed(1) + '" rx="9" fill="' + WHITE + '" stroke="' + INK + '" stroke-width="3"/>' +
      (open < .05 ? '<rect x="490" y="9" width="20" height="28" rx="4" fill="' + SUN + '" stroke="' + INK + '" stroke-width="3"/>' : "");
  }

  class Stage {
    constructor(svg) {
      this.svg = svg;
      this.still = matchMedia("(prefers-reduced-motion: reduce)");
      this.start = performance.now();
      this.penny = true;
      this.act = null;
      const phone = matchMedia("(max-width: 760px)");
      const fit = () => svg.setAttribute("viewBox", phone.matches ? "115 0 780 480" : "0 0 1000 480");
      phone.addEventListener("change", fit);
      fit();
      const tick = () => { this.draw(this.now()); requestAnimationFrame(tick); };
      tick();
    }
    now() { return (performance.now() - this.start) / 1000; }
    /* Both are back on their bars, and the next note hangs rolled up. */
    ready(penny) { this.penny = penny; this.act = null; }
    /* Plays one jump; resolves when the word stands there. */
    jump(let_, knew, text) {
      const said = this.now();
      const release = Math.ceil(((said + 1.2) * PACE - Math.PI / 2) / TURN) * TURN / PACE + Math.PI / (2 * PACE);
      const word = let_ ? (knew ? "Caught." : "In the net.") : (knew ? "It was there." : "Good grip.");
      this.act = { let: let_, knew, text, word, said, release: this.still.matches ? said - 20 : release };
      const wait = this.act.release + FLIGHT + (let_ && !knew ? 1.3 : .7) - said;
      return new Promise(done => setTimeout(done, Math.max(0, wait * 1000)));
    }
    draw(time) {
      const still = this.still.matches, act = this.act;
      const t = still ? (act ? act.release + 20 : 0) : time;
      let swing = still ? 0 : .13, reach = .55, open = 0, after = -1;
      if (act) {
        after = t - act.release - FLIGHT;
        if (!still) swing = after < 0 ? lerp(.13, .43, smooth((t - act.said) / 1.1)) : lerp(.43, .13, smooth(after / 3.5));
        open = smooth((t - act.release - FLIGHT * .55) / .55);
        reach = act.knew ? lerp(.55, 1, smooth((t - act.release) / .6)) : lerp(.55, 0, smooth((t - act.release - FLIGHT * .5) / .4));
      }
      const a = swing * Math.sin(PACE * t), b = -swing * Math.sin(PACE * (t - FLIGHT));
      const barA = along(LEFT, a, ROPE), barB = along(RIGHT, b, ROPE);
      const other = catching(barB, b, reach);
      let me = hanging(barA, a, 8 + 10 * swing), sag = 0, x = 640;
      if (act && act.let && t > act.release) {
        const from = along(LEFT, .43, ROPE), to = catching(along(RIGHT, -.43, ROPE), -.43, 1)[0];
        const u = clamp((t - act.release) / FLIGHT), s = u + .11 * Math.sin(TURN * u), top = [490, 66];
        const hand = [0, 1].map(i => (1 - s) ** 2 * from[i] + 2 * s * (1 - s) * top[i] + s * s * to[i]);
        const flat = lerp(.43, -1.2, smooth(u * 1.2));
        me = hanging(hand, flat, 6);
        if (after >= 0 && act.knew) {
          me = hanging(other[0], lerp(-1.2, b * 1.3, smooth(after / .8)), 10);
        } else if (after >= 0) {
          const fall = clamp(after / .6), y = lerp(to[1], NET + 20, fall * fall);
          const landed = Math.max(0, after - .6);
          sag = after < .6 ? 0 : 26 + 34 * Math.exp(-2.2 * landed) * Math.sin(7 * landed + .2);
          x = 640;
          me = mix(hanging([lerp(to[0], x + 60, fall), y + sag], lerp(-1.2, -1.55, fall), 6), sitting(x, NET + 34 + sag), smooth((landed - .35) / .5));
        }
      }
      const shown = act ? smooth((after - (act.let && !act.knew ? .75 : .15)) / .35) : 0;
      this.svg.innerHTML = '<circle cx="500" cy="225" r="290" fill="' + LIGHT + '"/>' +
        note(act ? act.text : "", open) + net(x, sag) + trapeze(LEFT, barA, a) + trapeze(RIGHT, barB, b) +
        '<text x="226" y="34" font-size="25" text-anchor="end">you</text><text x="774" y="34" font-size="25">' + (this.penny ? "Penny" : "your AI") + "</text>" +
        catcher(other, b, this.penny) + person(me) +
        (shown ? '<text x="' + (act.let && !act.knew ? 410 : 490) + '" y="385" font-size="58" letter-spacing="-2" text-anchor="middle" opacity="' + shown.toFixed(2) + '">' + act.word + "</text>" : "");
    }
  }
  /* A small flag for a finished jump: yellow caught, white net, outline held on. */
  const flag = ([let_, knew], now) => '<svg viewBox="0 0 26 28" aria-hidden="true"><path d="M2 3H24L13 25Z" fill="' + (let_ ? (knew ? SUN : WHITE) : "none") +
    '" stroke="' + INK + '" stroke-width="' + (now ? 4 : 2.5) + '"' + (let_ === null ? ' stroke-dasharray="3 3"' : "") + ' stroke-linejoin="round"/></svg>';
  return { Stage, flag };
})();
