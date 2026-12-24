#!/usr/bin/env python3
"""Start Said Before: python3 start.py, then open http://127.0.0.1:30300/"""
import argparse
import hashlib
import os
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGES = ['numpy==2.5.5', 'onnxruntime==1.32.0', 'tokenizers==0.23.3']
MODEL = 'https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/main/'
FILES = {'model.onnx': ('onnx/model_quantized.onnx', '66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc'),
         'tokenizer.json': ('tokenizer.json', 'b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441')}


def prepare():
    """Fetch what is too large for the repository, once: three packages and the sentence model."""
    if not all(os.path.isdir(f'{HERE}/vendor/{p.split("==")[0]}') for p in PACKAGES):
        print('Fetching three Python packages, once (about 130 MB) ...', flush=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--target', f'{HERE}/vendor', *PACKAGES], check=True)
    os.makedirs(f'{HERE}/model', exist_ok=True)
    for name, (path, want) in FILES.items():
        target = f'{HERE}/model/{name}'
        if os.path.exists(target):
            continue
        print(f'Fetching the sentence model, once: {name} ...', flush=True)
        with urllib.request.urlopen(MODEL + path, timeout=60) as r, open(target + '.part', 'wb') as f:
            h = hashlib.sha256()
            while chunk := r.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
        if h.hexdigest() != want:
            os.remove(target + '.part')
            sys.exit(f'{name} is not the file it should be; nothing was started. Try again later.')
        os.rename(target + '.part', target)


def main():
    ap = argparse.ArgumentParser(description='Said Before: a chat in lines from old novels, across languages.')
    ap.add_argument('--port', type=int, default=30300)
    ap.add_argument('--data', default=f'{HERE}/state', help='folder for the talks')
    ap.add_argument('--host-name', action='append', default=[], help='another name this site is reached by, behind a proxy of yours')
    ap.add_argument('--reports', action='store_true', help='print what strangers reported, and stop')
    args = ap.parse_args()
    prepare()
    sys.dont_write_bytecode = True
    sys.path.insert(0, f'{HERE}/vendor')
    from library import Library
    from server import make
    from tables import Tables
    os.makedirs(args.data, exist_ok=True)
    library = Library()
    tables = Tables(f'{args.data}/tables.db', library)
    if args.reports:
        for against, by, lines, at in tables.reports():
            print(f'\n{time.strftime("%Y-%m-%d %H:%M", time.localtime(at))}  against {against[:12]}  by {by[:12]}')
            for i in lines.split():
                print('   ', library.text[int(i)]['en'])
        return
    try:
        server = make(library, tables, args.port, args.host_name)
    except OSError:
        sys.exit(f'Port {args.port} is taken. Try: python3 start.py --port {args.port + 1}')

    def sweeping():
        while True:
            tables.sweep()
            time.sleep(3600)

    threading.Thread(target=sweeping, daemon=True).start()
    print(f'{len(library):,} lines from {len(library.books)} books.\nOpen http://127.0.0.1:{args.port}/   (Ctrl+C stops it)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


main()
