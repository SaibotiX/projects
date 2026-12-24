// A terminal of letters: takes the bytes a program writes and keeps the picture they make.
// The same file draws in the browser and tells, when examples are checked, what stood on the screen.

const DRAWN = {"`": "◆", a: "▒", f: "°", g: "±", h: "▒", i: "␋", j: "┘", k: "┐", l: "┌", m: "└", n: "┼", o: "⎺", p: "⎻",
  q: "─", r: "⎼", s: "⎽", t: "├", u: "┤", v: "┴", w: "┬", x: "│", y: "≤", z: "≥", "{": "π", "|": "≠", "}": "£", "~": "·"};
const PC = "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■ ";

// How a letter looks, in one number: letter colour + 1, ground colour + 1 (5 bits each), then marks.
export const BOLD = 1 << 10, UNDER = 1 << 11, BLINK = 1 << 12, REVERSE = 1 << 13;
export const ink = a => (a & 31) - 1, ground = a => (a >> 5 & 31) - 1;

export class Terminal {
  constructor(cols = 80, rows = 24) {
    this.cols = cols; this.rows = rows;
    this.answer = () => {}; this.bell = () => {};
    this.past = () => {};                               // gets each line that leaves the screen at the top
    this.other = null;
    this.reset();
  }

  reset() {
    this.look = 0; this.x = this.y = 0; this.top = 0; this.bottom = this.rows - 1;
    this.wrapped = false; this.wrap = true; this.origin = false; this.cursor = true; this.insert = false;
    this.sets = [0, 0]; this.shift = 0; this.pc = false; this.saved = [0, 0, 0];
    this.state = ""; this.args = ""; this.need = 0; this.code = 0; this.bytes = [];
    this.cells = Array.from({length: this.rows}, () => this.line());
  }

  line() { return {text: Array(this.cols).fill(" "), look: Array(this.cols).fill(this.look & 0x3e0)}; }

  write(bytes) {
    for (const b of bytes) this.byte(b);
  }

  byte(b) {
    if (this.need) {                                    // inside a letter of several bytes
      if ((b & 0xc0) === 0x80) {
        this.bytes.push(b); this.code = this.code << 6 | b & 63;
        if (!--this.need) this.put(String.fromCodePoint(this.code > 0x10ffff ? 63 : this.code));
        return;
      }
      const old = this.bytes; this.need = 0;            // it was none: each byte is a letter
      for (const o of old) this.put(this.high(o));
    }
    if (this.state) return this.escape(String.fromCharCode(b));
    if (b >= 0x80) {
      if (!this.pc && this.sets[this.shift] !== 2 && b >= 0xc2 && b < 0xf5) {
        this.need = b < 0xe0 ? 1 : b < 0xf0 ? 2 : 3;
        this.code = b & (0x3f >> this.need); this.bytes = [b];
      } else this.put(this.high(b));
      return;
    }
    if (b >= 32) { if (b < 127) this.put(String.fromCharCode(b)); return; }
    if (b === 27) { this.state = "esc"; this.args = ""; }
    else if (b === 10 || b === 11 || b === 12) this.down();
    else if (b === 13) { this.x = 0; this.wrapped = false; }
    else if (b === 8) { if (this.x) this.x--; this.wrapped = false; }
    else if (b === 9) this.x = Math.min(this.cols - 1, (this.x >> 3) + 1 << 3);
    else if (b === 7) this.bell();
    else if (b === 14) this.shift = 1;
    else if (b === 15) this.shift = 0;
  }

  high(b) { return this.pc || this.sets[this.shift] === 2 ? PC[b - 128] : b < 0xa0 ? " " : String.fromCharCode(b); }

  put(c) {
    if (this.sets[this.shift] === 1 && DRAWN[c]) c = DRAWN[c];
    if (this.wrapped && this.wrap) { this.x = 0; this.down(); }
    const l = this.cells[this.y];
    if (this.insert) {
      l.text.splice(this.x, 0, " "); l.look.splice(this.x, 0, 0); l.text.pop(); l.look.pop();
    }
    l.text[this.x] = c; l.look[this.x] = this.look;
    this.wrapped = this.x === this.cols - 1;
    if (!this.wrapped) this.x++;
  }

  down() {
    this.wrapped = false;
    if (this.y === this.bottom) this.roll(this.top, 1);
    else if (this.y < this.rows - 1) this.y++;
  }

  // Moves the lines from "at" to the end of the scrolling part up by n, or down if n is negative.
  roll(at, n) {
    const many = Math.min(Math.abs(n), this.bottom - at + 1);
    for (let i = 0; i < many; i++) {
      if (n > 0) { const l = this.cells.splice(at, 1)[0]; if (!at && !this.other) this.past(l); this.cells.splice(this.bottom, 0, this.line()); }
      else { this.cells.splice(this.bottom, 1); this.cells.splice(at, 0, this.line()); }
    }
  }

  clear(y, from, to) {
    const l = this.cells[y];
    for (let x = from; x < to; x++) { l.text[x] = " "; l.look[x] = this.look & 0x3e0; }
  }

  go(y, x) {
    const first = this.origin ? this.top : 0, last = this.origin ? this.bottom : this.rows - 1;
    this.y = Math.max(first, Math.min(last, y + first)); this.x = Math.max(0, Math.min(this.cols - 1, x));
    this.wrapped = false;
  }

  escape(c) {
    if (this.state === "esc") {
      this.state = "";
      if (c === "[") this.state = "csi";
      else if (c === "]" || c === "P" || c === "X" || c === "^" || c === "_") this.state = "words";
      else if (c === "(" || c === ")") this.state = c;
      else if (c === "#" || c === "%" || c === " ") this.state = "skip";
      else if (c === "7") this.saved = [this.y, this.x, this.look];
      else if (c === "8") { [this.y, this.x, this.look] = this.saved; this.wrapped = false; }
      else if (c === "D") this.down();
      else if (c === "E") { this.x = 0; this.down(); }
      else if (c === "M") { if (this.y === this.top) this.roll(this.top, -1); else if (this.y) this.y--; }
      else if (c === "c") this.reset();
      return;
    }
    if (this.state === "skip") { this.state = ""; return; }
    if (this.state === "(" || this.state === ")") {
      this.sets[this.state === "(" ? 0 : 1] = c === "0" ? 1 : c === "U" ? 2 : 0; this.state = ""; return;
    }
    if (this.state === "words") {
      if (c === "\x07" || c === "\\" && this.args === "\x1b") this.state = "";
      this.args = c; return;
    }
    if (c === "\x1b") { this.state = "esc"; this.args = ""; return; }
    if (c < " ") { const s = this.state; this.state = ""; this.byte(c.charCodeAt(0)); this.state = s; return; }
    if (c < "@") { if (this.args.length < 100) this.args += c; return; }
    this.state = "";
    this.command(c);
  }

  command(c) {
    const secret = this.args[0] === "?", v = this.args.replace(/^[?>=!]/, "").split(";").map(x => parseInt(x) || 0);
    const n = Math.max(1, v[0]), l = this.cells[this.y];
    if (c === "m") return this.colour(v);
    if (c === "h" || c === "l") {
      for (const k of v) {
        if (secret && k === 25) this.cursor = c === "h";
        else if (secret && k === 7) this.wrap = c === "h";
        else if (secret && k === 6) { this.origin = c === "h"; this.go(0, 0); }
        else if (secret && (k === 1049 || k === 47 || k === 1047)) this.swap(c === "h");
        else if (!secret && k === 4) this.insert = c === "h";
      }
      return;
    }
    if (secret) return;
    if (c === "n") { if (v[0] === 6) this.answer(`\x1b[${this.y + 1};${this.x + 1}R`); return; }
    if (c === "s") { this.saved = [this.y, this.x, this.look]; return; }
    if (c === "u") { [this.y, this.x, this.look] = this.saved; this.wrapped = false; return; }
    if (c === "A") this.y = Math.max(this.y >= this.top ? this.top : 0, this.y - n);
    else if (c === "B" || c === "e") this.y = Math.min(this.y <= this.bottom ? this.bottom : this.rows - 1, this.y + n);
    else if (c === "C" || c === "a") this.x = Math.min(this.cols - 1, this.x + n);
    else if (c === "D") this.x = Math.max(0, this.x - n);
    else if (c === "E") { this.x = 0; this.y = Math.min(this.rows - 1, this.y + n); }
    else if (c === "F") { this.x = 0; this.y = Math.max(0, this.y - n); }
    else if (c === "G" || c === "`") this.x = Math.min(this.cols, n) - 1;
    else if (c === "d") this.go(n - 1, this.x);
    else if (c === "H" || c === "f") this.go(n - 1, Math.max(1, v[1] || 0) - 1);
    else if (c === "J") {
      if (v[0] === 0) { this.clear(this.y, this.x, this.cols); for (let y = this.y + 1; y < this.rows; y++) this.clear(y, 0, this.cols); }
      else if (v[0] === 1) { for (let y = 0; y < this.y; y++) this.clear(y, 0, this.cols); this.clear(this.y, 0, this.x + 1); }
      else for (let y = 0; y < this.rows; y++) this.clear(y, 0, this.cols);
    } else if (c === "K") this.clear(this.y, v[0] ? 0 : this.x, v[0] === 1 ? this.x + 1 : this.cols);
    else if (c === "X") this.clear(this.y, this.x, Math.min(this.cols, this.x + n));
    else if (c === "L" || c === "M") {
      if (this.y >= this.top && this.y <= this.bottom) this.roll(this.y, c === "M" ? n : -n);
    } else if (c === "S") this.roll(this.top, n);
    else if (c === "T") this.roll(this.top, -n);
    else if (c === "P") {
      for (let i = 0; i < Math.min(n, this.cols - this.x); i++) {
        l.text.splice(this.x, 1); l.look.splice(this.x, 1); l.text.push(" "); l.look.push(0);
      }
    } else if (c === "@") {
      for (let i = 0; i < Math.min(n, this.cols - this.x); i++) {
        l.text.splice(this.x, 0, " "); l.look.splice(this.x, 0, 0); l.text.pop(); l.look.pop();
      }
    } else if (c === "r") {
      const top = n - 1, bottom = Math.min(this.rows, v[1] || this.rows) - 1;
      if (top < bottom) { this.top = top; this.bottom = bottom; this.go(0, 0); }
    }
    this.wrapped = false;
  }

  // The second screen, on which programs that take the whole screen paint.
  swap(on) {
    if (on === !!this.other) return;
    if (on) {
      this.other = [this.cells, this.y, this.x];
      this.look = 0;
      this.cells = Array.from({length: this.rows}, () => this.line());
    } else { this.left = this.text(); [this.cells, this.y, this.x] = this.other; this.other = null; this.look = 0; }
    this.top = 0; this.bottom = this.rows - 1; this.wrapped = false;
  }

  colour(v) {
    let a = this.look;
    for (let i = 0; i < v.length; i++) {
      const k = v[i];
      if (k === 0) { a = 0; this.pc = false; }
      else if (k === 1) a |= BOLD;
      else if (k === 4) a |= UNDER;
      else if (k === 5 || k === 6) a |= BLINK;
      else if (k === 7) a |= REVERSE;
      else if (k === 10) this.pc = false;
      else if (k === 11 || k === 12) this.pc = true;
      else if (k === 21 || k === 22) a &= ~BOLD;
      else if (k === 24) a &= ~UNDER;
      else if (k === 25) a &= ~BLINK;
      else if (k === 27) a &= ~REVERSE;
      else if (k >= 30 && k < 38) a = a & ~31 | k - 29;
      else if (k >= 90 && k < 98) a = a & ~31 | k - 81;
      else if (k === 39) a &= ~31;
      else if (k >= 40 && k < 48) a = a & ~0x3e0 | k - 39 << 5;
      else if (k >= 100 && k < 108) a = a & ~0x3e0 | k - 91 << 5;
      else if (k === 49) a &= ~0x3e0;
      else if ((k === 38 || k === 48) && v[i + 1] === 5) {
        const n = (v[i + 2] & 15) + 1; i += 2;
        a = k === 38 ? a & ~31 | n : a & ~0x3e0 | n << 5;
      }
    }
    this.look = a;
  }

  // The picture as text: lines without the empty places at their ends, without empty lines below.
  // An empty place that is lit, as in many games, is ▒.
  text() {
    return this.cells.map(l => l.text.map((c, x) => c === " " && (l.look[x] & REVERSE || (l.look[x] & 0x3e0) > 32) ? "▒" : c).join("").trimEnd()).join("\n").trimEnd();
  }
}
