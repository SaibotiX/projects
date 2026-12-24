// One member of one house: holds the keys, fetches boxes, opens them, and sends lines to those who may have them.
import * as seal from "./seal.js";
import { derive, knows } from "./knowing.js";

export class Trouble extends Error {
  constructor(status, text) { super(text); this.status = status; }
}

export async function call(action, wish) {
  let answer, body;
  try {
    answer = await fetch("/api/" + action, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(wish) });
    body = await answer.json();
  } catch {
    throw new Trouble(0, "The house cannot be reached. Check your connection; what you wrote is still here.");
  }
  if (!answer.ok) throw new Trouble(answer.status, body.error);
  return body;
}

const LATE = 120_000; // a line this much older than a telling may have crossed it on the way

export class House {
  constructor({ house, seat, secret, key }) {
    Object.assign(this, { house, seat, secret, key });
    this.entries = new Map(); // id: entry
    this.wraps = new Map(); // id: the signed text as it was written, to hand on
    this.seats = new Map(); // seat: {id, name, computer, by, joined, gone}
    this.cards = new Map();
    this.labels = new Map(); // sealed label: what it says
    this.last = 0;
    this.ahead = 0; // server time minus the time of this device
    this.world = derive([]);
    this.strange = 0; // boxes that would not open or bore a wrong signature
  }

  static async found({ title, name, practice = false, computer = false }) {
    const key = seal.random(), secret = seal.random(), keys = await seal.makeKeys();
    const { house, seat } = await call("found", {
      title: await seal.lock(key, "title", title), label: await seal.lock(key, "label", JSON.stringify({ name, computer })), practice,
      pass: await seal.pass(secret), card: await seal.writeCard(key, 1, keys.card), locker: await seal.lock(secret, "locker", keys.locker),
    });
    return House.enter({ house, seat, secret, key });
  }

  static async join({ house, seat, invite, key }) {
    const secret = seal.random(), keys = await seal.makeKeys();
    await call("join", {
      house, seat, invite, pass: await seal.pass(secret), card: await seal.writeCard(key, seat, keys.card),
      locker: await seal.lock(secret, "locker", keys.locker),
    });
    return House.enter({ house, seat, secret, key });
  }

  static async enter(pass) {
    const me = new House(pass);
    me.pass = await seal.pass(pass.secret);
    const { locker, title, practice } = await me.call("enter");
    me.keys = await seal.openLocker(await seal.unlock(pass.secret, "locker", locker));
    me.title = await seal.unlock(pass.key, "title", title);
    me.practice = Boolean(practice);
    return me;
  }

  call(action, wish = {}) {
    return call(action, { ...wish, house: this.house, seat: this.seat, pass: this.pass });
  }

  // What stands behind the # of a link. A key is for its owner only, an invitation works once.
  get ownLink() { return ["k", this.house, this.seat, this.secret, this.key].join("~"); }
  static readLink(text) {
    const [kind, house, seat, secret, key] = text.replace(/^#/, "").split("~");
    if (!key || !["k", "i"].includes(kind)) return null;
    return { house, seat: Number(seat), key, ...(kind === "k" ? { secret } : { invite: secret }) };
  }

  name(who) { return typeof who === "string" ? who : this.seats.get(who)?.name ?? "somebody"; }
  get people() { return [...this.seats.values()].filter((s) => !s.gone); }
  joined(who) { const seat = this.seats.get(who); return Boolean(seat?.joined && !seat.gone); }
  now() { return Date.now() + this.ahead; }

  // Fetches what is new. True if anything changed.
  look() {
    this.looking = (this.looking ?? Promise.resolve()).catch(() => {}).then(() => this.#look());
    return this.looking;
  }

  async #look() {
    const answer = await this.call("look", { after: this.last }), fresh = [];
    this.ahead = answer.now - Date.now();
    let changed = this.until !== answer.until;
    this.until = answer.until;
    const arrived = [];
    for (const seat of answer.seats) {
      if (!this.labels.has(seat.label)) this.labels.set(seat.label, JSON.parse(await seal.unlock(this.key, "label", seat.label)));
      const before = this.seats.get(seat.id), joined = Boolean(seat.card);
      if (joined && !this.cards.has(seat.id)) {
        const card = await seal.readCard(this.key, seat.id, seat.card);
        if (!card) continue; // not vouched for by anybody in the house
        this.cards.set(seat.id, card);
      }
      if (!before || before.joined !== joined || before.gone !== Boolean(seat.gone)) {
        changed = true;
        if (joined && !seat.gone) arrived.push(seat.id);
      }
      this.seats.set(seat.id, { id: seat.id, ...this.labels.get(seat.label), by: seat.by, joined, gone: Boolean(seat.gone) });
    }
    for (const [number, box] of answer.boxes) {
      this.last = number;
      const entry = await this.#open(box, number);
      if (entry) fresh.push(entry);
    }
    if (fresh.length) this.world = derive(this.entries.values());
    if (answer.more) await this.#look();
    await this.#catchUp(arrived, fresh);
    return changed || fresh.length > 0;
  }

  async #open(box, number) {
    try {
      const wrap = JSON.parse(await seal.openBox(this.keys, box)), entry = JSON.parse(wrap.text);
      const card = this.cards.get(wrap.by);
      if (!card || !await seal.signedBy(card, wrap.text, wrap.sign) || entry.house !== this.house || entry.by !== wrap.by) throw new Error("signature");
      if (this.entries.has(entry.id)) return null;
      this.entries.set(entry.id, { ...entry, number });
      this.wraps.set(entry.id, wrap);
      return entry;
    } catch {
      this.strange += 1;
      return null;
    }
  }

  // Two things that nobody else can do: give a newcomer what everybody has read, and bring somebody who was told
  // the lines of mine that crossed the telling. A second copy does no harm, it is dropped on arrival.
  async #catchUp(arrived, fresh) {
    const mark = "betweenlines.caught." + this.house + "." + this.seat;
    const caught = new Set(JSON.parse(globalThis.localStorage?.getItem(mark) ?? "[]")), boxes = [];
    for (const who of arrived) {
      if (who === this.seat || caught.has(who)) continue;
      caught.add(who);
      const theirs = [...this.entries.values()].filter((e) => {
        const piece = this.world.news.get(e.t === "news" ? e.id : e.news);
        if (e.t === "unsent" || e.only) return false;
        if (!piece || piece.open) return this.seats.get(who).by === this.seat;
        return piece.keeper === this.seat && piece.knows.has(who) && (e.t !== "say" || piece.knows.get(who).past);
      });
      for (const e of theirs) boxes.push([who, e.id]);
    }
    for (const told of fresh) {
      if (told.t !== "told" || told.by === this.seat || !this.joined(told.who) || told.who === this.seat) continue;
      for (const e of this.entries.values())
        if (e.t === "say" && e.by === this.seat && e.news === told.news && !e.only && !e.to.includes(told.who)
          && e.at > told.at - (told.past ? LATE : 0)) boxes.push([told.who, e.id]);
    }
    if (boxes.length) await this.#deliver(boxes, seal.random(12));
    globalThis.localStorage?.setItem(mark, JSON.stringify([...caught]));
  }

  async #deliver(list, batch) {
    const boxes = [];
    for (const [who, id] of list) boxes.push([who, await seal.sealFor(this.cards.get(who), JSON.stringify(this.wraps.get(id)))]);
    await this.call("send", { batch, boxes });
  }

  // Writes an entry and sends it, with older ones for those who need them: more is [[seat, entry id], ...]
  async #post(body, readers, more = [], at) {
    const id = body.id ?? seal.random(12), entry = { ...body, id, house: this.house, by: this.seat, at: at ?? this.now() };
    const text = JSON.stringify(entry);
    this.wraps.set(id, { text, by: this.seat, sign: await seal.signText(this.keys, text) });
    const to = [...new Set([...readers, this.seat])].filter((who) => this.joined(who));
    try {
      await this.#deliver([...to.map((who) => [who, id]), ...more], id);
    } catch (error) {
      this.wraps.delete(id);
      throw error;
    }
    return id;
  }

  everybody() { return this.people.filter((s) => s.joined).map((s) => s.id); }
  readers(news) {
    if (!news) return this.everybody();
    const piece = this.world.news.get(news);
    return this.everybody().filter((who) => knows(piece, who));
  }

  say(text, { news = null, only = false, at } = {}) {
    const to = this.readers(news);
    return this.#post({ t: "say", text, news, only: Boolean(news && only), to }, to, [], at);
  }

  begin({ name, words = "", tell = "all", colour, who = [], also = [], at }) {
    return this.#post({ t: "news", name, words, tell, colour, to: [...new Set([this.seat, ...who])], also }, who, [], at);
  }

  tell(news, who, past = true, at) {
    const theirs = this.joined(who) ? [...this.entries.values()].filter((e) => e.id === news
      || (e.news === news && (e.t !== "say" || (past && !e.only)))).map((e) => [who, e.id]) : [];
    return this.#post({ t: "told", news, who, past }, [...this.readers(news), who], theirs, at);
  }

  openToAll(news) {
    const knew = new Set(this.readers(news));
    const more = this.everybody().filter((who) => !knew.has(who)).flatMap((who) => [...this.entries.values()]
      .filter((e) => e.id === news || (e.news === news && !e.only)).map((e) => [who, e.id]));
    return this.#post({ t: "open", news }, this.everybody(), more);
  }

  // Takes a line back from everybody who has not fetched it yet. Returns who had it already and who never will.
  async takeBack(id) {
    const line = this.entries.get(id), { had } = await this.call("takeback", { batch: id });
    const spared = this.world.lines.find((l) => l.id === id).to.filter((who) => who !== this.seat && !had.includes(who));
    if (had.length && spared.length) await this.#post({ t: "unsent", of: id, who: spared }, had);
    if (!had.length) {
      this.entries.delete(id);
      this.world = derive(this.entries.values());
    }
    return { line, had, spared };
  }

  async addPerson(name) {
    const invite = seal.random();
    const { seat } = await this.call("seat", { label: await seal.lock(this.key, "label", JSON.stringify({ name })), invite });
    return { seat, link: ["i", this.house, seat, invite, this.key].join("~") };
  }

  async inviteAgain(seat) {
    const invite = seal.random();
    await this.call("invite", { who: seat, invite });
    return { seat, link: ["i", this.house, seat, invite, this.key].join("~") };
  }
}
