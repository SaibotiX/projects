import assert from "node:assert";
import http from "node:http";
import { test } from "node:test";
import { gunzipSync } from "node:zlib";
import { filled } from "../web/fill-pages.mjs";

test("a filled Node site sends pages that weigh a multiple of the step and read the same", async () => {
  const page = (n) => "<p>" + "word ".repeat(n);
  const server = http.createServer(filled((request, response) => {
    const n = Number(request.url.slice(1));
    if (n % 2) { response.writeHead(200, {"Content-Type": "text/html"}); response.write(page(n)); response.end(); }
    else { response.setHeader("Content-Type", "text/html"); response.end(page(n)); }
  }, 2048));
  await new Promise((ready) => server.listen(29673, "127.0.0.1", ready));
  try {
    for (const n of [0, 1, 990, 5001]) {
      const [head, body] = await new Promise((done) => http.get({port: 29673, host: "127.0.0.1", path: `/${n}`, headers: {"Accept-Encoding": "gzip"}}, (answer) => {
        const parts = [];
        answer.on("data", (part) => parts.push(part)).on("end", () => done([answer.rawHeaders, Buffer.concat(parts)]));
      }));
      const own = ["content-type", "vary", "content-encoding", "content-length"];  // Node adds others of a fixed length
      let weight = body.length;
      for (let k = 0; k < head.length; k += 2) if (own.includes(head[k].toLowerCase())) weight += head[k].length + head[k + 1].length + 4;
      assert.equal(weight % 2048, 0);
      assert.equal(gunzipSync(body).toString(), page(n));
    }
  } finally { server.close(); server.closeAllConnections(); }
});
