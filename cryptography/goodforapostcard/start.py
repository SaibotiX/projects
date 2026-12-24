"""Good for a Postcard: serves the page on this computer. Everything else happens in the browser."""
import argparse
import functools
import http.server
import pathlib
import sys

WEB = pathlib.Path(__file__).resolve().parent / "web"


class Page(http.server.SimpleHTTPRequestHandler):
    server_version, sys_version = "web", ""
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".bin": "application/octet-stream"}

    def end_headers(self):
        # The page may load only its own files and may send nothing anywhere.
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; worker-src 'self'; "
                         "connect-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)

    def log_message(self, *args):
        pass  # who opened the page is nobody's business


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=30050)
    port = args.parse_args().port
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Page, directory=WEB))
    except OSError as error:
        sys.exit(f"Port {port} is not free ({error.strerror}). Try: python3 start.py --port {port + 1}")
    print(f"Open http://127.0.0.1:{port}/ in your browser. Ctrl+C stops it.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
