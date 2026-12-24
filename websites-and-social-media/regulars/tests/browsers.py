"""Checks the model of a visitor against real browsers. Slow; needs Chrome and Firefox; not in the suite.

    python3 tests/browsers.py [chromium] [firefox]

Each change in sites.py is lived through twice, once by a real browser with a profile that survives
between its two visits and once by the model. They agree when the second visit sends the server
exactly the same requests. HTTPS-only rules and service workers are tried in Chrome alone.
"""
import os
import subprocess
import sys
import tempfile
import time

from sites import CHANGES, HTML, Site, page, script

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from regulars import memory as m  # noqa: E402
from regulars.visit import Browser  # noqa: E402
from regulars.wire import Bodies, World  # noqa: E402

CHROME = os.environ.get("CHROME") or os.path.join(
    ROOT, "../../.tools/chrome-headless-shell/chrome-headless-shell-linux64/chrome-headless-shell")
PREFS = {"network.dns.localDomains": '"a.example"', "browser.shell.checkDefaultBrowser": "false",
         "datareporting.policy.dataSubmissionEnabled": "false", "app.update.enabled": "false",
         "network.captive-portal-service.enabled": "false", "dom.security.https_first": "false",
         "network.connectivity-service.enabled": "false",
         "dom.security.https_first_schemeless": "false"}


def chromium(profile, url, port, *more):
    done = subprocess.run(
        [CHROME, "--no-sandbox", "--disable-gpu", f"--user-data-dir={profile}", *more,
         f"--host-resolver-rules=MAP a.example:80 127.0.0.1:{port}", "--dump-dom", url],
        capture_output=True, text=True, timeout=120)
    return done.stdout


def firefox(profile, url, port):
    with open(os.path.join(profile, "user.js"), "w") as f:
        f.writelines(f'user_pref("{k}", {v});\n' for k, v in PREFS.items())
    subprocess.run(["firefox", "--headless", "--no-remote", "--profile", profile, "--screenshot",
                    os.path.join(profile, "x.png"), url], capture_output=True, timeout=240)


def model(engine, old, new, path):
    site = Site(old)
    routes = {"http://a.example": {"dial": f"http://127.0.0.1:{site.port}"}}
    memory, bodies = m.empty(), Bodies()
    Browser(World(routes, [], bodies), memory, time.time() - 5, engine).open("http://a.example" + path)
    site.log.clear()
    site.pages = new
    m.close_browser(memory)
    Browser(World(routes, [], bodies), memory, time.time(), engine).open("http://a.example" + path)
    site.close()
    return sorted(set(site.log))


def held_open(answer):
    """The same page, but loading for ten seconds: Firefox stores little when it is closed at once."""
    status, headers, body = answer
    return status, headers, body + "<img src=/slow>" if "html" in headers.get("Content-Type", "") else body


def real(engine, old, new, path):
    if engine is firefox:
        old = {**{k: held_open(v) for k, v in old.items()}, "/slow": slowly(10)}
    site = Site(old)
    # Firefox cannot be told to dial another port, so the port stays visible in its addresses.
    url = f"http://a.example{'' if engine is chromium else f':{site.port}'}{path}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        engine(profile, url, site.port)
        site.log.clear()
        site.pages = new
        engine(profile, url, site.port)
    site.close()
    return sorted({line for line in site.log if "/slow " not in line})


def slowly(seconds):
    """An image that keeps the page loading, so that the browser has time for its own business."""
    return lambda headers: (time.sleep(seconds), (200, {"Cache-Control": "no-store"}, ""))[1]


def https_only():
    """Chrome applies the rule of a.example to a host below it and never asks that host's plain server.

    One session, because this build of Chrome does not write these rules to disk.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        key, cert = os.path.join(folder, "k.pem"), os.path.join(folder, "c.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj",
                        "/CN=a.example", "-addext", "subjectAltName=DNS:a.example,DNS:*.a.example",
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
        trusted = subprocess.run(
            "openssl x509 -pubkey -noout | openssl pkey -pubin -outform der "
            "| openssl dgst -sha256 -binary | base64", shell=True, stdin=open(cert),
            capture_output=True, text=True, check=True).stdout.strip()
        asked = []
        for rule in ({}, {"Strict-Transport-Security": "max-age=999; includeSubDomains"}):
            secure = Site({("a.example", "/"): (302, {"Location": "http://files.a.example/", **rule}, "")},
                          cert=(cert, key))
            plain = Site({"/": page("files")})
            subprocess.run([CHROME, "--no-sandbox", "--disable-gpu", f"--user-data-dir={folder}/{len(rule)}",
                            f"--ignore-certificate-errors-spki-list={trusted}",
                            f"--host-resolver-rules=MAP *:443 127.0.0.1:{secure.port}, "
                            f"MAP *:80 127.0.0.1:{plain.port}", "--dump-dom", "https://a.example/"],
                           capture_output=True, timeout=120)
            asked.append(list(plain.log))
            secure.close()
            plain.close()
    return asked == [["files.a.example/ 200"], []]


def worker_stays():
    """A service worker whose script is gone from the server still answers from its own store."""
    body = "<script>navigator.serviceWorker.register('/sw.js')</script>old<img src=/slow>"
    keep = ("self.addEventListener('install', e => e.waitUntil(caches.open('c').then(c => c.add('/'))));"
            "self.addEventListener('fetch', e => e.respondWith(caches.match('/').then(r => r || fetch(e.request))))")
    site = Site({"/": page(body), "/sw.js": script(keep), "/slow": slowly(4)})
    url = f"http://localhost:{site.port}/"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chromium(profile, url, site.port)
        chromium(profile, url, site.port)
        site.pages = {"/": page("new"), "/sw.js": (404, HTML, "gone"), "/slow": slowly(4)}
        site.log.clear()
        shown = [("old" if "old" in chromium(profile, url, site.port) else "new")
                 for _ in range(3)]
    site.close()
    return shown, site.log


if __name__ == "__main__":
    chosen = [e for e in (chromium, firefox) if e.__name__ in (sys.argv[1:] or ["chromium", "firefox"])]
    wrong = 0
    for engine in chosen:
        for name, (old, new, path) in CHANGES.items():
            expected, seen = model(engine.__name__, old, new, path), real(engine, old, new, path)
            wrong += expected != seen
            print("same  " if expected == seen else "DIFFER", engine.__name__, "|", name, "|", seen,
                  "" if expected == seen else f"| model: {expected}", flush=True)
    if chromium in chosen:
        print("same  " if https_only() else "DIFFER", "chromium | https only rule kept for a host below")
        print("service worker without a script, three visits:", worker_stays())
    print(f"{wrong} differ")
