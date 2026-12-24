"""A headless Firefox with a throwaway profile, driven over its Marionette port."""

import base64
import json
import socket
import subprocess
import tempfile
import time


class Firefox:
    def __init__(self, port, width=1280, height=800, zoom=1.0):
        self._profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        with open(f"{self._profile.name}/user.js", "w") as prefs:
            prefs.write(f'user_pref("marionette.port", {port});\n'
                        f'user_pref("layout.css.devPixelsPerPx", "{zoom}");\n'
                        'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n')
        self._process = subprocess.Popen(
            ["firefox", "--headless", "--no-remote", "--marionette", "--profile", self._profile.name],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        until = time.monotonic() + 60
        while True:
            try:
                self._link = socket.create_connection(("127.0.0.1", port), 60)
                break
            except OSError:
                if time.monotonic() > until:
                    self._process.terminate()
                    raise
                time.sleep(0.3)
        self._number, self._rest = 0, b""
        self._read()
        self._call("WebDriver:NewSession", {})
        self.size(width, height)

    def _read(self):
        while b":" not in self._rest:
            self._rest += self._link.recv(65536)
        size, _, self._rest = self._rest.partition(b":")
        while len(self._rest) < int(size):
            self._rest += self._link.recv(1 << 20)
        message, self._rest = self._rest[:int(size)], self._rest[int(size):]
        return json.loads(message)

    def _call(self, name, parameters):
        self._number += 1
        data = json.dumps([0, self._number, name, parameters]).encode()
        self._link.sendall(str(len(data)).encode() + b":" + data)
        _, _, error, result = self._read()
        if error:
            raise RuntimeError(f"{name}: {error['message']}")
        return result

    def size(self, width, height):
        self._call("WebDriver:SetWindowRect", {"width": width, "height": height})
        inner = self.run("return [innerWidth, innerHeight]")
        self._call("WebDriver:SetWindowRect",
                   {"width": 2 * width - inner[0], "height": 2 * height - inner[1]})

    def open(self, url):
        self._call("WebDriver:Navigate", {"url": url})

    def new_tab(self):
        handle = self._call("WebDriver:NewWindow", {"type": "tab"})["handle"]
        self.switch(handle)
        return handle

    def tab(self):
        return self._call("WebDriver:GetWindowHandle", {})["value"]

    def switch(self, handle):
        self._call("WebDriver:SwitchToWindow", {"handle": handle})

    def run(self, script, *arguments):
        return self._call("WebDriver:ExecuteScript", {"script": script, "args": list(arguments)})["value"]

    def visible(self, css):
        return self.run("const e = document.querySelector(arguments[0]); return !!e && e.getClientRects().length > 0", css)

    def wait(self, css, seconds=30):
        until = time.monotonic() + seconds
        while not self.visible(css):
            if time.monotonic() > until:
                raise AssertionError(f"{css} did not appear; the page says: {self.text('body')[:600]}")
            time.sleep(0.15)

    def text(self, css):
        return self.run("return document.querySelector(arguments[0])?.innerText ?? ''", css)

    def click(self, css):
        self.run("document.querySelector(arguments[0]).click()", css)

    def fill(self, css, text):
        self.run("document.querySelector(arguments[0]).value = arguments[1]", css, text)

    def picture(self, path):
        data = self._call("WebDriver:TakeScreenshot", {"full": False})["value"]
        with open(path, "wb") as out:
            out.write(base64.b64decode(data))

    def close(self):
        self._link.close()
        self._process.terminate()
        self._process.wait(30)
        self._profile.cleanup()
