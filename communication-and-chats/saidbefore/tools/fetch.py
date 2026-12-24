"""Fetch the source texts from a Project Gutenberg mirror, one every two seconds. usage: fetch.py DIR"""
import json, os, sys, time, urllib.request
here = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
nums = sorted({n for b in json.load(open(f'{here}/books.json', encoding='utf-8')) for s in b['src'].values() for n in s})
for n in nums:
    path = f'{out}/{n}.txt'
    if os.path.exists(path):
        continue
    req = urllib.request.Request(f'https://gutenberg.pglaf.org/cache/epub/{n}/pg{n}.txt', headers={'User-Agent': 'text-fetch/1.0'})
    try:
        body = urllib.request.urlopen(req, timeout=60).read()
    except Exception as e:
        print(n, 'FAILED', e)
        continue
    open(path, 'wb').write(body)
    time.sleep(2)
print(len(nums), 'texts wanted,', len(os.listdir(out)), 'there')
