// Fills web pages up, so that their weight does not tell which page was opened.
//
//     import { filled } from "./fill-pages.mjs";
//     http.createServer(filled(handler, 4096))          // or app.use((req, res, next) => filled(next, 4096)(req, res))
//
// Every page is packed with gzip. The filling goes into the "extra field" of the gzip header (RFC 1952), which
// browsers skip. Headers and page together then always weigh a multiple of the step. Free to use: public domain (CC0).
import { gzipSync } from "node:zlib";

export function filled(handler, step = 4096) {
  return (request, response) => {
    const parts = [], end = response.end.bind(response);
    let early = null;
    const keep = (part, encoding) => { if (part != null && typeof part !== "function") parts.push(Buffer.from(part, typeof encoding === "string" ? encoding : undefined)); };
    response.writeHead = (status, ...rest) => { early = [status, ...rest]; return response; };
    response.write = (part, encoding) => { keep(part, encoding); return true; };
    response.end = (part, encoding) => {
      keep(part, encoding);
      if (early) {
        response.statusCode = early[0];
        for (const [name, value] of Object.entries(early.find((e) => typeof e === "object" && e) ?? {})) response.setHeader(name, value);
      }
      let body = Buffer.concat(parts);
      if (String(response.getHeader("content-type") ?? "").startsWith("text/html") && !response.hasHeader("content-encoding") && request.method !== "HEAD") {
        const packed = String(request.headers["accept-encoding"] ?? "").includes("gzip");
        response.removeHeader("content-length");
        response.setHeader("Vary", "Accept-Encoding");
        if (packed) response.setHeader("Content-Encoding", "gzip");
        const before = Object.entries(response.getHeaders()).reduce((sum, [name, value]) => sum + name.length + String(value).length + 4, 0);
        body = fill(body, before, step, packed);
        response.setHeader("Content-Length", body.length);
      }
      delete response.writeHead;
      delete response.write;
      return end(body);
    };
    return handler(request, response);
  };
}

/** The body, filled so that it, its Content-Length line and what comes before weigh a multiple of step. */
export function fill(body, before, step, packed = true) {
  const plain = packed ? gzipSync(body) : body, least = plain.length + (packed ? 2 : 7);
  let size = least;
  while ((before + "Content-Length: \r\n".length + String(size).length + size) % step) size++;
  const room = size - least;
  if (!packed) return Buffer.concat([plain, Buffer.from(`<!--${".".repeat(room)}-->`)]);
  if (room > 65535) throw new Error("The step may be 65,535 bytes at most.");
  const flags = Buffer.from([plain[3] | 4]), length = Buffer.from([room & 255, room >> 8]);
  return Buffer.concat([plain.subarray(0, 3), flags, plain.subarray(4, 10), length, Buffer.alloc(room), plain.subarray(10)]);
}
