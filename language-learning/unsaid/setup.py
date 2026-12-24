"""Fetches the two things unsaid needs into vendor/: the UDPipe library and the English model."""

import hashlib
import subprocess
import sys
import urllib.request
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "vendor"
MODEL = "english-ewt-ud-2.5-191206.udpipe"
URL = ("https://raw.githubusercontent.com/jwijffels/udpipe.models.ud.2.5/master/inst/"
       "udpipe-ud-2.5-191206/" + MODEL)
SHA256 = "784bd0fa85e3d831fd02a55290d0acfd05c953159dc38cc33d52e1b28add9957"


def main():
    VENDOR.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "--target",
                    str(VENDOR), "ufal.udpipe==1.4.0.1"], check=True)
    path = VENDOR / MODEL
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        data = urllib.request.urlopen(URL, timeout=120).read()
        if hashlib.sha256(data).hexdigest() != SHA256:
            sys.exit("The model that was downloaded is not the one unsaid was built with.")
        path.write_bytes(data)
    print("unsaid is ready: python3 serve.py")


if __name__ == "__main__":
    main()
