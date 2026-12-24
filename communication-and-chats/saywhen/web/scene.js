// Draws the jug, its two cords, the glass and the number. `show` sets the state, a frame loop moves it.

const TOP = 262, BOTTOM = 580, FULL = 288;       // glass: rim, floor, highest mark
const LIP = [208, 178], JUG = [246, 66];         // the spout while pouring, and at rest
const HANDLE = [126, 62], TURN = -70;
const still = matchMedia("(prefers-reduced-motion: reduce)");

const wave = height => `M-160 0${`q20 -${height.toFixed(2)} 40 0t40 0`.repeat(6)}V420H-160Z`;
const picture = `
<defs><clipPath id="in"><path d="M160 ${TOP}L178 566Q179 ${BOTTOM} 193 ${BOTTOM}H327Q341 ${BOTTOM} 342 566L360 ${TOP}Z"/></clipPath></defs>
<path class="floor" d="M0 588H520"/>
<g class="cords"><path/><path/></g>
<g class="pins"><circle cx="62" cy="22" r="9"/><circle cx="458" cy="22" r="9"/><circle cx="318" cy="22" r="7"/><circle cx="338" cy="22" r="7"/></g>
<path class="glass" d="M160 ${TOP}L178 566Q179 ${BOTTOM} 193 ${BOTTOM}H327Q341 ${BOTTOM} 342 566L360 ${TOP}Z"/>
<g clip-path="url(#in)"><rect class="stream" x="-6" width="12" height="1"/><g class="drink"><path/></g></g>
<rect class="stream" x="-6" width="12" height="1"/>
<path class="rim" d="M160 ${TOP}L178 566Q179 ${BOTTOM} 193 ${BOTTOM}H327Q341 ${BOTTOM} 342 566L360 ${TOP}"/>
<g class="marks"></g>
<g class="jug"><path class="handle" d="M88 34C136 22 140 104 92 98"/><path class="body" d="M0 0H92L100 112Q101 124 89 124H25Q13 124 14 112L20 34Q18 18 0 0Z"/></g>
<g class="number"><text text-anchor="middle"></text></g>`;

export function scene(svg) {
  svg.innerHTML = picture;
  const $ = q => svg.querySelector(q);
  const cords = [...svg.querySelectorAll(".cords path")], streams = [...svg.querySelectorAll(".stream")];
  const jug = $(".jug"), drink = $(".drink"), surface = $(".drink path"), number = $(".number"), text = $(".number text");
  const want = { pull: [0, 0], level: 0, marks: 1, gulp: false, pouring: false, big: false };
  const now = { pull: [0, 0], level: 0, big: 0, rough: 0, from: 0, to: 0, thick: 0 };
  let last = 0, drift = 0, wide = 1;   // wide: how far the number may grow and stay inside the glass

  const near = (a, b, dt, ms) => { const c = b + (a - b) * Math.exp(-dt / ms); return Math.abs(c - b) < 1e-4 ? b : c; };

  function frame(at) {
    requestAnimationFrame(frame);
    const dt = Math.min(50, at - last), calm = still.matches;
    last = at;
    for (const i of [0, 1]) now.pull[i] = calm ? want.pull[i] : near(now.pull[i], want.pull[i], dt, want.pull[i] ? 190 : 110);
    // While it pours the level comes from the clock; afterwards it settles on the mark that counts.
    now.level = want.pouring || calm ? want.level : near(now.level, want.level, dt, 260);
    now.big = calm ? +want.big : near(now.big, +want.big, dt, 170);

    const tilt = (now.pull[0] + now.pull[1]) / 2, a = tilt * TURN * Math.PI / 180;
    const x = JUG[0] + (LIP[0] - JUG[0]) * tilt, y = JUG[1] + (LIP[1] - JUG[1]) * tilt;
    jug.setAttribute("transform", `translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${(tilt * TURN).toFixed(2)})`);
    const hx = x + HANDLE[0] * Math.cos(a) - HANDLE[1] * Math.sin(a), hy = y + HANDLE[0] * Math.sin(a) + HANDLE[1] * Math.cos(a);
    const [l, r] = now.pull.map(p => 1 - p), dip = 8;
    cords[0].setAttribute("d", `M62 ${470 - dip * l}V22Q190 ${22 + 52 * l} 318 22Q${(318 + hx) / 2 + 10 * l} ${(22 + hy) / 2} ${hx} ${hy}`);
    cords[1].setAttribute("d", `M458 ${470 - dip * r}Q${458 + 46 * r} 250 458 22Q398 ${22 + 34 * r} 338 22Q${(338 + hx) / 2 + 14 * r} ${(22 + hy) / 2} ${hx} ${hy}`);

    const top = BOTTOM - (BOTTOM - FULL) * now.level / want.marks;
    now.rough = near(now.rough, want.gulp ? 1 : want.pouring ? .35 : 0, dt, want.pouring ? 120 : 700);
    drift = (drift + dt * .06) % 80;
    drink.setAttribute("transform", `translate(0 ${top.toFixed(2)})`);
    surface.setAttribute("transform", `translate(${(160 - drift).toFixed(2)} 0)`);
    surface.setAttribute("d", now.level > 0 ? wave(calm ? 0 : 7 * now.rough) : "");

    // The stream falls from the lip; when the jug swings back its upper end falls after it.
    if (want.pouring) { now.from = 0; now.to = Math.min(1, now.to + dt / 170); }
    else if (now.to) { now.from = Math.min(1, now.from + dt / 150); if (now.from === 1) now.from = now.to = 0; }
    now.thick = near(now.thick, want.gulp ? 1 : .28, dt, 60);
    const fall = Math.max(TOP, top) + 6 - LIP[1];
    for (const s of streams) {
      s.style.display = now.to && !calm ? "" : "none";
      s.setAttribute("transform", `translate(${LIP[0]} ${(LIP[1] + fall * now.from).toFixed(2)}) scale(${now.thick.toFixed(3)} ${(fall * (now.to - now.from)).toFixed(2)})`);
    }

    const size = 1 + now.big * (wide - 1);
    number.setAttribute("transform", `translate(${(284 - 15 * now.big).toFixed(2)} ${((top - 14) * (1 - now.big) + 458 * now.big).toFixed(2)}) scale(${size.toFixed(3)})`);
  }

  requestAnimationFrame(frame);
  return {
    want,
    number(s) {
      if (text.textContent === s) return;
      text.textContent = s;
      wide = Math.min(2, 146 / Math.max(1, text.getComputedTextLength()));
    },
    marks(count, name) {
      want.marks = count;
      const every = [1, 2, 5, 10].find(n => count / n <= 7);
      $(".marks").innerHTML = Array.from({ length: count + 1 }, (_, i) => {
        const y = BOTTOM - (BOTTOM - FULL) * i / count, x = 160 + 18 * (y - TOP) / (566 - TOP), long = i % every === 0;
        return i ? `<path d="M${x} ${y}h${long ? 20 : 11}"/>` + (long ? `<text x="${x - 10}" y="${y + 6}" text-anchor="end">${name(i)}</text>` : "") : "";
      }).join("");
    },
  };
}
