"use strict";
/* The one object: a round harbour of paper boats, each folded from one company's share, and what
   moves on it. How deep a boat lies in the water is what the company owes of what it owns. */
const NIGHT = "#1f2f63", SEA = "#4a63ad", PAPER = "#fff3dc", COIN = "#ffb81c", FOLD = "#e6d3ad";
const CENTRE = [320, 338], RING = 152;
const HEADS = [[82, 574], [82, 78], [558, 78], [558, 574]];     // seat 0 sits at the lower left
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const PATTERNS = `<pattern id="p0" width="16" height="16" patternUnits="userSpaceOnUse"><circle cx="8" cy="8" r="4.6" fill="${NIGHT}"/></pattern>
<pattern id="p1" width="18" height="14" patternUnits="userSpaceOnUse"><path d="M-1 12L9 2 19 12" fill="none" stroke="${NIGHT}" stroke-width="4.5"/></pattern>
<pattern id="p2" width="11" height="11" patternUnits="userSpaceOnUse"><path d="M3 0V11" stroke="${NIGHT}" stroke-width="5"/></pattern>
<pattern id="p3" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M0 0H8V8H0zM8 8H16V16H8z" fill="${NIGHT}"/></pattern>`;
const load = f => f ? Math.max(.1, Math.min(1.25, f.owes / Math.max(1, f.owns))) : .5;

/* Everybody at the table wears something, by which one finds them again in every round. */
const HATS = [
  `<path d="M-33-20C-36-52 36-52 33-20z" fill="${NIGHT}"/><path d="M-40-20Q0-32 40-20L36-13Q0-24-36-13z" fill="${COIN}"/>`,
  `<path d="M-22-62H22V-26H-22z" fill="${COIN}"/><path d="M-22-38H22V-28H-22zM-40-29H40V-21H-40z" fill="${NIGHT}"/>`,
  `<path d="M-37-6C-42-54 42-54 37-6 24-32-24-32-37-6z" fill="${COIN}"/><path d="M33-12L52 0 46 10 32-2z" fill="${COIN}"/>`,
  `<path d="M-30-22C-26-44 26-44 30-22z" fill="${COIN}"/><circle cy="-46" r="9" fill="${PAPER}" stroke="${NIGHT}" stroke-width="4"/><path d="M-36-26H36V-15H-36z" fill="${NIGHT}"/>`,
  `<path d="M-34-18C-50-46-20-50-14-40-8-60 14-58 16-42 30-54 48-40 34-18 20-32-20-32-34-18z" fill="${NIGHT}"/>`];
const BOWLER = `<path d="M-26-24C-26-58 26-58 26-24z" fill="${SEA}" stroke="${NIGHT}" stroke-width="4"/><path d="M-42-24Q0-14 42-24" fill="none" stroke="${NIGHT}" stroke-width="7" stroke-linecap="round"/>`;
const hatOf = seat => seat.kind === "house" ? BOWLER : HATS[[...seat.name].reduce((a, c) => (a * 31 + c.codePointAt(0)) % 9973, 7) % HATS.length];

let uses = 0;
/* A paper boat. Water covers it from below; tilt and sink are for the end. */
function boat({ deep = .5, number = "", tilt = 0, sink = 0, colour = PAPER, mark = "", line = NIGHT } = {}) {
  const id = "w" + ++uses, down = 2 + 15 * deep + sink * 75;
  return `<clipPath id="${id}"><path d="M-60-90H60V17Q48 12 36 17T12 17T-12 17T-36 17T-60 17z"/></clipPath>
<g clip-path="url(#${id})"><g transform="translate(0 ${down}) rotate(${tilt})"><path d="M0-35L21 0H-21z" fill="${colour}"/><path d="M0-35L21 0H0z" fill="${colour === PAPER ? FOLD : colour}"/><path d="M-37-6L-14 2H14L37-6 24 24H-24z" fill="${colour}"/><path d="M-37-6L-14 2-24 24z" fill="${colour === PAPER ? FOLD : colour}"/><text y="-7" text-anchor="middle" font-size="17" fill="${NIGHT}">${number}</text>${mark}</g></g>
<path d="M-36 17Q-24 12-12 17T12 17T36 17" fill="none" stroke="${line}" stroke-width="2.5" stroke-linecap="round" opacity="${1 - Math.min(1, sink)}"/>`;
}
const safe = text => String(text).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
/* What a round leaves behind: a share of the company that fell, worth nothing. Its border is the
   pattern of whoever stood behind it. 120 by 88, around its middle. */
function share(record) {
  const name = record.names[record.under - 1], last = record.steps[record.steps.length - 1], lines = [""];
  for (const word of name.name.split(" ")) {
    const longer = (lines[lines.length - 1] + " " + word).trim();
    if (longer.length > 17 && lines[lines.length - 1]) lines.push(word); else lines[lines.length - 1] = longer;
  }
  const shown = lines.slice(0, 2).map(l => l.length > 19 ? l.slice(0, 18) + "." : l);
  return `<g transform="translate(-60 -44)"><rect width="120" height="88" rx="5" fill="${PAPER}"/>${last.under ? `<rect width="120" height="88" rx="5" fill="url(#p${last.who})"/>` : ""}<rect x="8" y="8" width="104" height="72" fill="${PAPER}" stroke="${NIGHT}" stroke-width="2"/><g transform="translate(60 32) scale(.55)">${boat({ deep: 1, tilt: 24, sink: .1, colour: SEA })}</g>${shown.map((l, i) => `<text x="60" y="${(shown.length > 1 ? 56 : 61) + i * 10.5}" text-anchor="middle" font-size="9.4" fill="${NIGHT}">${safe(l)}</text>`).join("")}<text x="60" y="76" text-anchor="middle" font-size="6.6" fill="${NIGHT}">${name.year}, worth nothing</text></g>`;
}

class Scene {
  constructor(svg) {
    this.svg = svg;
    svg.innerHTML = `<defs>${PATTERNS}</defs><g class="people"></g><g class="ring"></g><g class="slips"></g><g class="stage"></g><g class="middle"></g><g class="fly"></g>`;
    this.at = name => svg.querySelector("." + name);
    this.run = 0;
    this.reset([]);
  }
  /* Everything that still moves for an earlier round stops when a new one begins. */
  begin() { this.paused = false; return ++this.run; }
  alive(run) { if (run !== this.run) throw new Stopped(); }

  reset(seats, books, piles) {
    this.seats = seats; this.piles = piles || seats.map(() => 60);
    this.books = books || []; this.count = this.books.length || 10;
    this.boats = Array(this.count + 1).fill("here"); this.angle = 0; this.told = null; this.picked = null;
    this.onPick = null; this.tapAll = false; this.numbers = true; this.faces = seats.map(() => "calm");
    this.gaze = seats.map(() => null); this.fear = seats.map(() => 0);
    for (const g of ["slips", "fly", "stage"]) this.at(g).innerHTML = "";
    this.word(""); this.drawPeople(); this.drawRing();
  }
  place(n) {
    const a = (n * 360 / this.count + this.angle - 90) * Math.PI / 180;
    return [CENTRE[0] + RING * Math.cos(a), CENTRE[1] + RING * Math.sin(a)];
  }
  drawRing() {
    let s = `<circle cx="${CENTRE[0]}" cy="${CENTRE[1]}" r="206" fill="${SEA}"/>`;
    for (let n = 1; n <= this.count; n++) {
      const [x, y] = this.place(n), kind = this.boats[n], pick = this.onPick && (kind === "here" || this.tapAll);
      if (kind === "away") continue;
      s += `<g transform="translate(${x} ${y})"${pick ? ` class="pick" data-n="${n}" tabindex="0" role="button" aria-label="Company ${n}" aria-pressed="${this.picked === n}"` : ""}>`;
      if (pick) s += `<circle r="44" fill="${this.picked === n ? NIGHT : "transparent"}"/>`;
      const mark = this.told && this.told.boat === n ? this.told.under ? `<circle cy="11" r="6" fill="${COIN}" stroke="${NIGHT}" stroke-width="2.5"/>` : `<path d="M-7 10l5 5 9-10" fill="none" stroke="${NIGHT}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>` : "";
      if (kind === "sunk") s += `<path d="M-26 8Q-13 2 0 8T26 8M-16 18Q-8 13 0 18T16 18" fill="none" stroke="${NIGHT}" stroke-width="3" stroke-linecap="round"/>`;
      else s += `<g opacity="${kind === "saved" ? .38 : 1}">${boat({ deep: load(this.books[n - 1]), number: this.numbers ? n : "", colour: kind === "marked" ? COIN : PAPER, mark, line: this.picked === n ? PAPER : NIGHT })}</g>`;
      s += "</g>";
    }
    this.at("ring").innerHTML = s;
    if (this.onPick) for (const g of this.at("ring").querySelectorAll(".pick")) {
      const choose = () => { this.picked = +g.dataset.n; this.drawRing(); this.at("ring").querySelector(`[data-n="${this.picked}"]`).focus({ preventScroll: true }); this.onPick(this.picked); };
      g.onclick = choose;
      g.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(); } };
    }
  }
  drawPeople() {
    this.at("people").replaceChildren();
    this.seats.forEach((seat, i) => {
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g"), [x, y] = HEADS[i];
      g.setAttribute("transform", `translate(${x} ${y})`);
      /* They look at the company they have in mind, and the more they ask, the more they sweat. */
      let dx = 0, dy = 0;
      if (this.gaze[i]) { const [a, b] = this.place(this.gaze[i]), far = Math.hypot(a - x, b - y); dx = 6 * (a - x) / far; dy = 6 * (b - y) / far; }
      const fear = this.fear[i], drops = [[-44, -4], [43, 2], [-47, 16]].slice(0, Math.min(3, Math.ceil(fear / 5))).map(([a, b]) => `<path d="M${a} ${b - 9}q8 11 0 14q-8-3 0-14z" fill="${PAPER}" stroke="${NIGHT}" stroke-width="2"/>`).join("");
      const mouth = { calm: "M-9 17Q0 21 9 17", brave: "M-9 17H9", happy: "M-12 14Q0 28 12 14", lost: "M-10 22Q0 11 10 22", afraid: "M-11 19Q-6 13 0 19T11 19" }[this.faces[i] === "calm" && fear > 7 ? "afraid" : this.faces[i]];
      const eyes = this.faces[i] === "lost"
        ? `<path d="M-18-4l10 6M18-4l-10 6" stroke="${NIGHT}" stroke-width="4" stroke-linecap="round"/>`
        : `<circle cx="${-13 + dx}" cy="${dy}" r="4.5" fill="${NIGHT}"/><circle cx="${13 + dx}" cy="${dy}" r="4.5" fill="${NIGHT}"/>`;
      g.innerHTML = `<path d="M-50 72C-50 44-28 36 0 36S50 44 50 72z" fill="${PAPER}"/><path d="M-50 72C-50 44-28 36 0 36S50 44 50 72z" fill="url(#p${i})"/><path d="M0-42C24-42 36-18 36 4 36 28 20 42 0 42S-36 28-36 4C-36-18-24-42 0-42z" fill="${PAPER}" stroke="${NIGHT}" stroke-width="5"/>${hatOf(seat)}${drops}${eyes}<path d="${mouth}" fill="none" stroke="${NIGHT}" stroke-width="4" stroke-linecap="round"/><text class="name" y="93" text-anchor="middle" font-size="18" fill="${PAPER}"></text><text class="pile" y="115" text-anchor="middle" font-size="20" fill="${COIN}"></text>`;
      g.querySelector(".name").textContent = seat.name;
      const pile = Math.round(this.piles[i]);
      g.querySelector(".pile").textContent = pile + (pile === 1 ? " coin" : " coins");
      this.at("people").append(g);
    });
  }
  /* One word in the middle and a small line under it; around a boat, one above and one below. */
  word(big, small = "", around = false) {
    const size = big.length > 11 ? 26 : big.length > 8 ? 34 : 46;
    this.at("middle").innerHTML = `<text x="320" y="${around ? 280 : small ? 344 : 354}" text-anchor="middle" font-size="${size}" fill="${PAPER}"></text><text x="320" y="${around ? 414 : 374}" text-anchor="middle" font-size="19" fill="${PAPER}"></text>`;
    const [a, b] = this.at("middle").children;
    a.textContent = big; b.textContent = small;
    for (const t of [a, b]) if (t.getComputedTextLength() > 204) { t.setAttribute("textLength", 204); t.setAttribute("lengthAdjust", "spacingAndGlyphs"); }
  }

  /* Movement. With reduced motion things are simply in their new place; the pauses stay. */
  async tween(ms, draw, ease = t => t < .5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2) {
    const run = this.run;
    if (calm.matches) { draw(1); return; }
    let done = 0, last = null;
    await new Promise((resolve, reject) => {
      const step = now => {
        if (run !== this.run) return reject(new Stopped());
        if (last !== null && !this.paused) done += Math.min(50, now - last);
        last = now;
        draw(ease(Math.min(1, done / ms)));
        done < ms ? requestAnimationFrame(step) : resolve();
      };
      requestAnimationFrame(step);
    });
  }
  async rest(ms) {
    const run = this.run;
    for (let done = 0; done < ms;) {
      await new Promise(r => setTimeout(r, 40));
      this.alive(run);
      if (!this.paused) done += 40;
    }
  }
  async turnRing(by) {
    const from = this.angle, each = 360 / this.count;
    await this.tween(350 + 110 * by, t => { this.angle = from + each * by * t; this.drawRing(); });
    this.angle = (from + each * by) % 360; this.drawRing();
  }
  onStage(n, x, y, scale, more = {}) {
    this.at("stage").innerHTML = `<g transform="translate(${x} ${y}) scale(${scale})">${boat({ deep: load(this.books[n - 1]), number: n, ...more })}</g>`;
  }
  async toMiddle(n) {
    const [x, y] = this.place(n);
    this.boats[n] = "away"; this.picked = null; this.drawRing(); this.word("");
    await this.tween(900, t => this.onStage(n, x + (320 - x) * t, y + (338 - y) * t, 1 + 1.1 * t));
  }
  async back(n, kind) {
    const [x, y] = this.place(n);
    this.word("");
    await this.tween(650, t => this.onStage(n, 320 + (x - 320) * t, 338 + (y - 338) * t, 2.1 - 1.1 * t));
    this.at("stage").innerHTML = ""; this.boats[n] = kind; this.drawRing();
  }
  slipAt(i) { const [x, y] = HEADS[i]; return [x + (320 - x) * .36, y + (338 - y) * .15]; }
  slip(i, text, wide, least, dim) {
    const [x, y] = this.slipAt(i);
    return `<g transform="translate(${x} ${y}) scale(${wide} 1)" opacity="${dim ? .45 : 1}"><rect x="-23" y="-27" width="46" height="54" rx="5" fill="${text === null ? SEA : least ? COIN : PAPER}" stroke="${text === null ? PAPER : NIGHT}" stroke-width="3"/>${text === null ? `<path d="M-9 0H9" stroke="${PAPER}" stroke-width="4" stroke-linecap="round"/>` : `<text y="10" text-anchor="middle" font-size="29" fill="${NIGHT}">${text}</text>`}</g>`;
  }
  async slips(asked, who, wanted) {
    const g = this.at("slips");
    for (let n = 1; n <= 4; n++) {
      g.innerHTML = asked.slice(0, n).map((_, i) => this.slip(i, null, 1)).join("");
      await this.rest(150);
    }
    await this.rest(400);
    await this.tween(200, t => { g.innerHTML = asked.map((_, i) => this.slip(i, null, Math.max(.03, 1 - t))).join(""); });
    await this.tween(200, t => { g.innerHTML = asked.map((a, i) => this.slip(i, a, Math.max(.03, t))).join(""); });
    this.fear = [...asked]; this.gaze = wanted || asked.map(() => null); this.drawPeople();
    await this.rest(500);
    g.innerHTML = asked.map((a, i) => this.slip(i, a, 1, i === who, i !== who)).join("");
  }
  /* Coins go from place to place; change says by how much each pile grows or shrinks. */
  async coins(change, from, to, each = 3) {
    const before = [...this.piles], fly = this.at("fly");
    if (from.length && to.length) await this.tween(750, t => {
      let s = "";
      for (const [x, y] of from) for (const [v, w] of to) for (let k = 0; k < each; k++) {
        const u = Math.max(0, Math.min(1, t * 1.3 - k * .3 / each));
        if (u > 0 && u < 1) s += `<circle cx="${x + (v - x) * u}" cy="${y + (w - y) * u - 40 * Math.sin(Math.PI * u)}" r="9" fill="${COIN}" stroke="${NIGHT}" stroke-width="3"/>`;
      }
      fly.innerHTML = s;
      this.piles = before.map((p, i) => p + change[i] * t); this.drawPeople();
    });
    fly.innerHTML = "";
    this.piles = before.map((p, i) => p + change[i]); this.drawPeople();
  }
  hands(change, sign) { return change.flatMap((c, i) => c * sign > 0 ? [[HEADS[i][0], HEADS[i][1] + 55]] : []); }
  pay(change) { return this.coins(change, this.hands(change, -1), this.hands(change, 1)); }

  /* Somebody stands behind a company: their whole pile goes aboard, and then it shows. */
  async stand(step, name, risky) {
    const n = step.boat, who = step.who, pile = this.piles[who], head = [HEADS[who][0], HEADS[who][1] + 55];
    this.faces[who] = "brave"; this.drawPeople();
    await this.toMiddle(n);
    await this.coins(this.seats.map((_, i) => i === who ? -pile : 0), [head], [[320, 325]], 6);
    this.word(`${pile} aboard`, "", true);
    /* The moment before. */
    const deep = load(this.books[n - 1]);
    await this.tween(risky ? 2200 : 1500, t => {
      const swell = Math.sin(t * Math.PI * 5) * (.4 + t);
      this.onStage(n, 320, 338 + 4 * swell, 2.1, { deep: deep + .25 * Math.max(0, swell), tilt: 6 * Math.sin(t * Math.PI * 4) * (.4 + t) });
    }, t => t);
    if (calm.matches) await this.rest(900);
    if (step.under) {
      this.word("Under.", "", true);
      this.faces[who] = "lost"; this.drawPeople();
      await this.tween(1900, t => this.onStage(n, 320, 338, 2.1, { deep, tilt: 32 * Math.min(1, t * 1.6), sink: t }));
      this.at("stage").innerHTML = ""; this.boats[n] = "sunk"; this.drawRing();
      this.word(name.name, String(name.year));
      await this.rest(1500);
      await this.coins(step.lost.map((c, i) => i === who ? 0 : c), [[320, 338]], this.hands(step.lost, 1));
    } else {
      this.onStage(n, 320, 338, 2.1);
      this.word("Afloat.", "", true);
      this.faces[who] = "happy"; this.drawPeople();
      await this.rest(500);
      this.word("Afloat.", `${name.name}, ${name.year}`, true);
      await this.coins(this.seats.map((_, i) => i === who ? pile : 0), [[320, 325]], [head], 6);
      await this.rest(1100);
      await this.back(n, "saved");
    }
  }
  clearSlips() { this.at("slips").innerHTML = ""; this.gaze = this.gaze.map(() => null); this.fear = this.fear.map(() => 0); this.faces = this.faces.map(f => f === "lost" ? f : "calm"); this.drawPeople(); }
  async trophy(record) {
    const art = share(record), m = this.at("middle");
    this.faces[record.winner] = "happy"; this.drawPeople();
    await this.tween(900, t => { m.innerHTML = `<g transform="translate(320 338) rotate(${-4 * t}) scale(${.2 + 1.45 * t})">${art}</g>`; });
  }
}
class Stopped extends Error {}
