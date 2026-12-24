// The machine an old program runs on: files in memory, one terminal, a clock, signals.
// The same file runs it in the browser (web/worker.js) and when examples are checked (web/check.js).
//
// io is the outside: input(asked) gives bytes that were typed or null; wait(ms, asked) lets time pass,
// for ever if ms < 0, and may come back early; write(bytes); now() in milliseconds since the start;
// epoch, the date at the start in milliseconds; random(bytes); size() gives [columns, rows].

export class Exit extends Error { constructor(code) { super("exit " + code); this.code = code; } }
export class Stop extends Error {}                      // thrown by io: nobody waits any more

const text = new TextEncoder(), words = new TextDecoder();
const ISIG = 1, ICANON = 2, ECHO = 8, ICRNL = 0o400, INLCR = 0o100, IGNCR = 0o200, OPOST = 1, ONLCR = 4;
const MOST = 32 << 20;                                  // bytes in all files together
const OK = 0, AGAIN = 6, BADF = 8, EXIST = 20, FBIG = 22, INVAL = 28, ISDIR = 31, NOENT = 44, NOSYS = 52, NOTDIR = 54,
  NOTEMPTY = 55, SPIPE = 70;

function tidy(path) {
  const out = [];
  for (const p of path.split("/")) if (p === "..") out.pop(); else if (p && p !== ".") out.push(p);
  return "/" + out.join("/");
}

export class Machine {
  // files: {path: Uint8Array}; stdin: bytes that stand in for the keyboard, or null
  constructor({module, files = {}, args = ["program"], env = {}, stdin = null, io}) {
    Object.assign(this, {module, args, io, stdin});
    const [cols, rows] = io.size();
    this.env = {TERM: "vt100", HOME: "/home/you", USER: "you", LOGNAME: "you", SHELL: "/bin/sh", PATH: "/usr/bin:/bin",
      PWD: "/home/you", LINES: String(rows), COLUMNS: String(cols), ...env};
    this.disk = new Map(); this.used = 0; this.serial = 0;
    for (const d of ["/", "/home/you", "/tmp", "/dev", "/usr", "/usr/tmp", "/etc", "/var"]) this.folder(d);
    this.disk.set("/dev/tty", {kind: "tty"}); this.disk.set("/dev/null", {kind: "null"});
    this.disk.set("/dev/random", {kind: "luck"}); this.disk.set("/dev/urandom", {kind: "luck"});
    this.write_file("/etc/passwd", text.encode("you:x:1000:1000:You:/home/you:/bin/sh\n"));
    for (const [p, b] of Object.entries(files)) this.write_file(p, b);
    for (const f of this.disk.values()) f.fresh = false;
    const keyboard = stdin ? {kind: "file", data: stdin, size: stdin.length} : this.disk.get("/dev/tty");
    this.open = [{file: keyboard, at: 0, flags: 0}, {file: this.disk.get("/dev/tty"), at: 0, flags: 0},
      {file: this.disk.get("/dev/tty"), at: 0, flags: 0}, {file: this.disk.get("/"), path: "/", at: 0, flags: 0}];
    this.mode = {i: ICRNL, o: OPOST | ONLCR, l: ISIG | ICANON | ECHO, min: 1, tenths: 0};
    this.line = []; this.ready = []; this.ended = false; // ended: ctrl-d was typed on an empty line
    this.due = 0; this.every = 0;
  }

  folder(path) {
    if (path !== "/") this.folder(path.slice(0, path.lastIndexOf("/")) || "/");
    if (!this.disk.has(path)) this.disk.set(path, {kind: "dir", id: ++this.serial, time: this.date()});
  }

  write_file(path, data) {
    path = tidy(path);
    this.folder(path.slice(0, path.lastIndexOf("/")) || "/");
    this.disk.set(path, {kind: "file", data: data.slice(), size: data.length, id: ++this.serial, time: this.date(), fresh: true});
    this.used += data.length;
  }

  // Files the program wrote or changed: {path: bytes}. A saved game is among them.
  written() {
    const out = {};
    for (const [p, f] of this.disk) if (f.kind === "file" && f.fresh && !p.startsWith("/tmp/")) out[p] = f.data.slice(0, f.size);
    return out;
  }

  date() { return this.io.epoch + this.io.now(); }

  run() {
    const host = {};
    for (const name of ["tty", "key", "waiting", "sleep", "timer", "size", "call", "push"]) host[name] = this["old_" + name].bind(this);
    const wasi = {};
    for (const i of WebAssembly.Module.imports(this.module)) {
      if (i.module === "old") { if (!host[i.name]) throw new Error("this machine lacks old." + i.name); continue; }
      const f = this["sys_" + i.name];
      wasi[i.name] = f ? f.bind(this) : () => NOSYS;
    }
    this.instance = new WebAssembly.Instance(this.module, {old: host, wasi_snapshot_preview1: wasi});
    this.memory = this.instance.exports.memory;
    try { this.instance.exports._start(); return 0; }
    catch (e) { if (e instanceof Exit) return e.code; throw e; }
  }

  // ---- memory
  get view() { return new DataView(this.memory.buffer); }
  bytes(at, n) { return new Uint8Array(this.memory.buffer, at >>> 0, n); }
  string(at, n) { return words.decode(this.bytes(at, n).slice()); }

  // ---- keyboard, signals, time
  deliver(signal) { return this.instance.exports.old_deliver(signal); }

  // Takes in what was typed, and signals whose time has come. True if one of them breaks a wait.
  pull(asked) {
    let broken = false;
    const typed = this.stdin ? null : this.io.input(asked);
    if (typed) for (let c of typed) {
      const m = this.mode;
      if (m.l & ISIG && (c === 3 || c === 28)) {
        this.line = []; this.ready = [];
        if (m.l & ECHO) this.say(c === 3 ? "^C" : "^\\");
        broken = !!this.deliver(c === 3 ? 2 : 3) || broken;
        this.woken = true;
        continue;
      }
      if (c === 13) { if (m.i & IGNCR) continue; if (m.i & ICRNL) c = 10; } else if (c === 10 && m.i & INLCR) c = 13;
      if (!(m.l & ICANON)) {
        this.ready.push(c);
        if (m.l & ECHO) this.out([c]);
      } else if (c === 127 || c === 8) {
        if (this.line.length) {
          while (this.line.length > 1 && (this.line.at(-1) & 0xc0) === 0x80) this.line.pop();
          this.line.pop();
          if (m.l & ECHO) this.say("\b \b");
        }
      } else if (c === 21) {
        if (m.l & ECHO) this.say("\b \b".repeat(this.line.length));
        this.line = [];
      } else if (c === 4) {
        if (this.line.length) { this.ready.push(...this.line); this.line = []; } else this.ended = true;
      } else {
        this.line.push(c);
        if (m.l & ECHO) this.out(c === 27 ? [94, 91] : [c]);
        if (c === 10) { this.ready.push(...this.line); this.line = []; }
      }
    }
    if (this.due && this.io.now() >= this.due) {
      this.due = this.every ? this.io.now() + this.every : 0;
      this.woken = true;
      broken = !!this.deliver(14) || broken;
    }
    return broken;
  }

  has_input() { return this.stdin ? 1 : this.ready.length || (this.ended ? 1 : 0); }

  // Waits for input at most ms, for ever if negative: 1 there is some, 0 time is up, -1 a signal broke it.
  wait_input(ms) {
    const until = ms < 0 ? Infinity : this.io.now() + ms;
    for (;;) {
      if (this.pull(true)) return -1;
      if (this.has_input()) return 1;
      const now = this.io.now();
      if (now >= until) return 0;
      const next = Math.min(until, this.due || Infinity) - now;
      this.io.wait(next === Infinity ? -1 : next, true);
    }
  }

  old_tty(i, o, l, min, tenths) {
    if (this.mode.l & ICANON && !(l & ICANON)) { this.ready.push(...this.line); this.line = []; }
    this.mode = {i, o, l, min, tenths};
  }
  old_key(ms) { return this.wait_input(ms); }
  old_waiting() { this.pull(false); return this.stdin ? 0 : this.ready.length; }
  old_push(c) { this.ready.push(c & 255); }
  old_size() { const [c, r] = this.io.size(); return c << 16 | r; }
  old_call(f, argument) { return Number(this.instance.exports.__indirect_function_table.get(f)(argument)) | 0; }
  old_timer(ms, again) {
    const left = this.due ? Math.max(1, Math.round(this.due - this.io.now())) : 0;
    this.due = ms > 0 ? this.io.now() + ms : 0; this.every = again;
    return left;
  }
  old_sleep(ms) {
    const until = this.io.now() + ms;
    this.woken = false;
    for (;;) {
      this.pull(false);
      const now = this.io.now();
      if (this.woken) return Math.max(1, Math.ceil(until - now));
      if (now >= until) return 0;
      this.io.wait(Math.min(until, this.due || Infinity) - now, false);
    }
  }

  // ---- terminal
  say(s) { this.io.write(text.encode(s)); }
  out(b) {
    if (this.mode.o & OPOST && this.mode.o & ONLCR && b.includes(10)) {
      const o = [];
      for (const c of b) { if (c === 10) o.push(13); o.push(c); }
      b = Uint8Array.from(o);
    }
    this.io.write(b instanceof Uint8Array ? b : Uint8Array.from(b), this.voice);
  }

  // ---- WASI, the calls of the library
  sys_proc_exit(code) { throw new Exit(code); }
  sys_sched_yield() { this.pull(false); return OK; }
  sys_random_get(p, n) { this.io.random(this.bytes(p, n)); return OK; }
  list(items, table, buffer) {
    for (const s of items) {
      const b = text.encode(s + "\0");
      this.view.setUint32(table, buffer, true); this.bytes(buffer, b.length).set(b); table += 4; buffer += b.length;
    }
    return OK;
  }
  sizes(items, n, size) {
    this.view.setUint32(n, items.length, true);
    this.view.setUint32(size, items.reduce((a, s) => a + text.encode(s).length + 1, 0), true);
    return OK;
  }
  get settings() { return Object.entries(this.env).map(([k, v]) => k + "=" + v); }
  sys_args_get(a, b) { return this.list(this.args, a, b); }
  sys_args_sizes_get(a, b) { return this.sizes(this.args, a, b); }
  sys_environ_get(a, b) { return this.list(this.settings, a, b); }
  sys_environ_sizes_get(a, b) { return this.sizes(this.settings, a, b); }
  sys_clock_res_get(id, p) { this.view.setBigUint64(p, 1000000n, true); return OK; }
  sys_clock_time_get(id, precision, p) {
    this.pull(false);
    const ms = id === 0 ? this.date() : this.io.now();
    this.view.setBigUint64(p, BigInt(Math.floor(ms * 1000)) * 1000n, true);
    return OK;
  }

  at(fd) { return this.open[fd]; }
  sys_fd_close(fd) { if (!this.at(fd)) return BADF; if (fd > 2) this.open[fd] = undefined; return OK; }
  sys_fd_advise() { return OK; }
  sys_fd_sync() { return OK; }
  sys_fd_datasync() { return OK; }
  type(f) { return f.kind === "dir" ? 3 : f.kind === "file" ? 4 : 2; }
  sys_fd_fdstat_get(fd, p) {
    const f = this.at(fd);
    if (!f) return BADF;
    const v = this.view, tty = f.file.kind === "tty";
    v.setUint8(p, this.type(f.file)); v.setUint16(p + 2, f.flags, true);
    v.setBigUint64(p + 8, tty ? 0x1fffffdbn : 0x1fffffffn, true);    // a terminal cannot seek or tell
    v.setBigUint64(p + 16, 0x1fffffffn, true);
    return OK;
  }
  sys_fd_fdstat_set_flags(fd, flags) { const f = this.at(fd); if (!f) return BADF; f.flags = flags; return OK; }
  stat(f, p) {
    const v = this.view, t = BigInt(Math.floor(f.time || this.io.epoch)) * 1000000n;
    v.setBigUint64(p, 1n, true); v.setBigUint64(p + 8, BigInt(f.id || 0), true); v.setBigUint64(p + 16, 0n, true);
    v.setUint8(p + 16, this.type(f)); v.setBigUint64(p + 24, 1n, true); v.setBigUint64(p + 32, BigInt(f.size || 0), true);
    for (const o of [40, 48, 56]) v.setBigUint64(p + o, t, true);
    return OK;
  }
  sys_fd_filestat_get(fd, p) { const f = this.at(fd); return f ? this.stat(f.file, p) : BADF; }
  sys_fd_filestat_set_times() { return OK; }
  sys_fd_filestat_set_size(fd, n) { const f = this.at(fd); return f?.file.kind === "file" ? this.resize(f.file, Number(n)) : BADF; }
  sys_fd_prestat_get(fd, p) {
    if (fd !== 3) return BADF;
    this.view.setUint8(p, 0); this.view.setUint32(p + 4, 1, true); return OK;
  }
  sys_fd_prestat_dir_name(fd, p) { if (fd !== 3) return BADF; this.bytes(p, 1)[0] = 47; return OK; }

  resize(f, n) {
    if (n > f.data.length) {
      const room = Math.max(n, f.data.length * 2, 1024);
      if (this.used + n - f.size > MOST) return FBIG;
      const d = new Uint8Array(room); d.set(f.data.subarray(0, f.size)); f.data = d;
    }
    if (n < f.size) f.data.fill(0, n, f.size);
    this.used += n - f.size; f.size = n; f.fresh = true; f.time = this.date();
    return OK;
  }

  pieces(p, n) {
    const v = this.view, out = [];
    for (let i = 0; i < n; i++) out.push([v.getUint32(p + i * 8, true), v.getUint32(p + i * 8 + 4, true)]);
    return out;
  }

  sys_fd_write(fd, p, n, done) {
    const f = this.at(fd);
    if (!f || f.file.kind === "dir") return BADF;
    let all = 0;
    for (const [at, size] of this.pieces(p, n)) {
      const b = this.bytes(at, size);
      if (f.file.kind === "tty") { this.voice = fd; this.out(b.slice()); }
      else if (f.file.kind === "file") {
        if (f.flags & 1) f.at = f.file.size;
        const e = f.at + size > f.file.size ? this.resize(f.file, f.at + size) : OK;
        if (e) return e;
        f.file.data.set(this.bytes(at, size), f.at); f.at += size; f.file.fresh = true;
      }
      all += size;
    }
    this.view.setUint32(done, all, true);
    this.pull(false);
    return OK;
  }

  sys_fd_read(fd, p, n, done) {
    const f = this.at(fd);
    if (!f) return BADF;
    if (f.file.kind === "dir") return ISDIR;
    let all = 0;
    if (f.file.kind === "tty") {
      if (!this.has_input()) this.instance.exports.old_flush();   // so that a question is seen before its answer
      if (f.flags & 4) { this.pull(true); if (!this.has_input()) return AGAIN; }
      else if (!(this.mode.l & ICANON) && this.mode.min === 0) this.wait_input(this.mode.tenths * 100);
      else while (this.wait_input(-1) < 0) return 27;             // EINTR
      const line = this.mode.l & ICANON;
      for (const [at, size] of this.pieces(p, n)) {
        let k = 0;
        while (k < size && this.ready.length) {
          const c = this.ready.shift();
          this.bytes(at + k++, 1)[0] = c;
          if (line && c === 10) break;
        }
        all += k;
        if (k < size) break;
      }
      if (!all) this.ended = false;
    } else if (f.file.kind === "file") {
      for (const [at, size] of this.pieces(p, n)) {
        const k = Math.max(0, Math.min(size, f.file.size - f.at));
        this.bytes(at, k).set(f.file.data.subarray(f.at, f.at + k)); f.at += k; all += k;
      }
    }
    else if (f.file.kind === "luck") for (const [at, size] of this.pieces(p, n)) { this.io.random(this.bytes(at, size)); all += size; }
    this.view.setUint32(done, all, true);
    return OK;
  }
  sys_fd_pread(fd, p, n, at, done) {
    const f = this.at(fd);
    if (f?.file.kind !== "file") return BADF;
    const old = f.at; f.at = Number(at);
    const e = this.sys_fd_read(fd, p, n, done); f.at = old;
    return e;
  }
  sys_fd_pwrite(fd, p, n, at, done) {
    const f = this.at(fd);
    if (f?.file.kind !== "file") return BADF;
    const old = f.at; f.at = Number(at);
    const e = this.sys_fd_write(fd, p, n, done); f.at = old;
    return e;
  }
  sys_fd_seek(fd, offset, from, p) {
    const f = this.at(fd);
    if (!f) return BADF;
    if (f.file.kind === "tty") return SPIPE;
    const to = Number(offset) + (from === 1 ? f.at : from === 2 ? f.file.size || 0 : 0);
    if (to < 0) return INVAL;
    f.at = to; this.view.setBigUint64(p, BigInt(to), true);
    return OK;
  }
  sys_fd_tell(fd, p) { const f = this.at(fd); if (!f) return BADF; this.view.setBigUint64(p, BigInt(f.at), true); return OK; }
  sys_fd_renumber(a, b) { if (!this.at(a)) return BADF; this.open[b] = this.open[a]; this.open[a] = undefined; return OK; }

  inside(path) {
    const start = path === "/" ? "/" : path + "/", out = [];
    for (const [p, f] of this.disk) if (p !== path && p.startsWith(start) && !p.slice(start.length).includes("/")) out.push([p.slice(start.length), f]);
    return out;
  }
  sys_fd_readdir(fd, p, room, cookie, done) {
    const f = this.at(fd);
    if (f?.file.kind !== "dir") return BADF;
    const all = [[".", f.file], ["..", f.file], ...this.inside(f.path)];
    let used = 0;
    for (let i = Number(cookie); i < all.length && used < room; i++) {
      const name = text.encode(all[i][0]), b = new Uint8Array(24 + name.length), v = new DataView(b.buffer);
      v.setBigUint64(0, BigInt(i + 1), true); v.setBigUint64(8, BigInt(all[i][1].id || 0), true);
      v.setUint32(16, name.length, true); v.setUint8(20, this.type(all[i][1])); b.set(name, 24);
      const k = Math.min(b.length, room - used);
      this.bytes(p + used, k).set(b.subarray(0, k)); used += k;
    }
    this.view.setUint32(done, used, true);
    return OK;
  }

  full(fd, p, n) {
    const s = this.string(p, n);
    return tidy(s[0] === "/" ? s : (this.at(fd)?.path || "/") + "/" + s);
  }
  parent_ok(path) { return this.disk.get(path.slice(0, path.lastIndexOf("/")) || "/")?.kind === "dir"; }
  sys_path_open(fd, look, p, n, how, rights, more, flags, out) {
    const path = this.full(fd, p, n);
    let f = this.disk.get(path);
    if (!f) {
      if (!(how & 1)) return NOENT;
      if (!this.parent_ok(path)) return NOENT;
      f = {kind: "file", data: new Uint8Array(0), size: 0, id: ++this.serial, time: this.date(), fresh: true};
      this.disk.set(path, f);
    } else if (how & 4) return EXIST;
    else if (how & 2 && f.kind !== "dir") return NOTDIR;
    else if (f.kind === "dir" && rights & 64n) return ISDIR;
    else if (how & 8 && f.kind === "file") this.resize(f, 0);
    let k = 4;
    while (this.open[k]) k++;
    if (k > 63) return 33;                              // too many open files
    this.open[k] = {file: f, path, at: 0, flags};
    this.view.setUint32(out, k, true);
    return OK;
  }
  sys_path_filestat_get(fd, look, p, n, out) {
    const f = this.disk.get(this.full(fd, p, n));
    return f ? this.stat(f, out) : NOENT;
  }
  sys_path_filestat_set_times() { return OK; }
  sys_path_create_directory(fd, p, n) {
    const path = this.full(fd, p, n);
    if (this.disk.has(path)) return EXIST;
    if (!this.parent_ok(path)) return NOENT;
    this.folder(path); return OK;
  }
  sys_path_unlink_file(fd, p, n) {
    const path = this.full(fd, p, n), f = this.disk.get(path);
    if (!f) return NOENT;
    if (f.kind === "dir") return ISDIR;
    this.disk.delete(path); return OK;
  }
  sys_path_remove_directory(fd, p, n) {
    const path = this.full(fd, p, n), f = this.disk.get(path);
    if (!f) return NOENT;
    if (f.kind !== "dir") return NOTDIR;
    if (this.inside(path).length) return NOTEMPTY;
    this.disk.delete(path); return OK;
  }
  sys_path_rename(fd, p, n, fd2, p2, n2) {
    const from = this.full(fd, p, n), to = this.full(fd2, p2, n2), f = this.disk.get(from);
    if (!f) return NOENT;
    if (!this.parent_ok(to)) return NOENT;
    if (f.kind === "dir") for (const [q, g] of [...this.disk]) if (q.startsWith(from + "/")) { this.disk.delete(q); this.disk.set(to + q.slice(from.length), g); }
    this.disk.delete(from); this.disk.set(to, f); f.fresh = true;
    return OK;
  }
  sys_path_link(fd, look, p, n, fd2, p2, n2) {
    const f = this.disk.get(this.full(fd, p, n)), to = this.full(fd2, p2, n2);
    if (!f) return NOENT;
    if (this.disk.has(to)) return EXIST;
    this.disk.set(to, f); return OK;
  }
  sys_path_symlink() { return NOSYS; }
  sys_path_readlink() { return INVAL; }
}
