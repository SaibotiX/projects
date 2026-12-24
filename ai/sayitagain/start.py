"""Say It Again. Fetches the model once, then shows the page: python3 start.py [--port 30100]"""
import argparse
import hashlib
import http.server
import pathlib
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
from unpack import unpack                                                                  # noqa: E402

MODEL = "https://huggingface.co/EleutherAI/pythia-160m-deduped/resolve/step143000/pytorch_model.bin"
SHA = "99f46ea77004069e1a95dfc4e3aab35846c09e6c861b372a7213f759c9e1a7da"
READY = HERE / "weights" / "grown.f16"


def fetch():
    READY.parent.mkdir(exist_ok=True)
    packed, half = READY.with_suffix(".bin"), READY.with_suffix(".part")
    print("The AI is fetched once from huggingface.co, 375 MB.")
    seen, got = hashlib.sha256(), 0
    ask = urllib.request.Request(MODEL, headers={"User-Agent": "python"})
    try:
        with urllib.request.urlopen(ask, timeout=60) as answer, open(packed, "wb") as out:
            size = int(answer.headers["Content-Length"])
            while block := answer.read(1 << 20):
                out.write(block)
                seen.update(block)
                got += len(block)
                print(f"\r  {got * 100 // size} %", end="", flush=True)
    except OSError as error:
        sys.exit(f"\nIt did not arrive: {error}. Check the internet connection and start again.")
    print()
    if seen.hexdigest() != SHA:
        packed.unlink()
        sys.exit("The file that arrived is not the one expected, so it was deleted. Please start again.")
    unpack(packed, half)
    half.rename(READY)
    packed.unlink()


class Page(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".wasm": "application/wasm", ".js": "text/javascript", ".woff2": "font/woff2",
                      ".f16": "application/octet-stream"}
    server_version, sys_version = "page", ""

    def translate_path(self, path):
        return str(READY) if path.split("?")[0] == "/grown.f16" else super().translate_path(path)

    def end_headers(self):
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
                         "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)

    def log_message(self, *args):                                    # visits are not written down
        pass


def main():
    asked = argparse.ArgumentParser(description=__doc__)
    asked.add_argument("--port", type=int, default=30100)
    port = asked.parse_args().port
    if not READY.exists():
        fetch()
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), lambda *a: Page(*a, directory=str(HERE / "web")))
    except OSError:
        sys.exit(f"Port {port} is taken. Choose another: python3 start.py --port {port + 1}")
    print(f"Say It Again is open at http://127.0.0.1:{port}/   (Ctrl+C ends it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
