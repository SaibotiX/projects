# inyourletters

A small website that writes a name in the spelling rules of the reader's own language and checks, with a machine that reads as that reader would, that it comes out right. It is for people whose names are mangled every week, and for whoever must read many names aloud.

## What it does

- **My name**: type a name and the language it comes from. For each of 27 reader languages the page looks for the spelling that sounds most like it, has [eSpeak NG](https://github.com/espeak-ng/espeak-ng) read that spelling back, and says how near it comes. A name that is already read right stays as it is. You can hear both sides, and correct the machine by ear.
- **A sign**: a page with the name in the letters of whoever opens it. The name is behind the `#` of the link, which browsers do not send. Whoever has the link can read the name.
- **Names that travel**: 1,448 first names, sorted by how alike they sound in the languages you choose.
- **A roll of names**: one link goes round, everybody enters their own name and, if they like, a recording of up to six seconds, and the person who reads the list gets it in their own letters.
- Spelling and speaking happen in the browser. A name typed on "My name" or "Names that travel" is not sent to the server.
- Rolls are encrypted in the browser. The server stores hashes of the secrets and entries of one fixed size. It does see how many names a roll has, when they came and what was paid, and it writes no request log.
- Rolls can cost Monero. This works only with practice coins: the program starts a private Monero chain with worthless coins on your computer. There is no connection to the real Monero network.

Limits that matter:

- The spellings were not checked by native speakers, and the distances between sounds are a judgement. If a sign matters, ask someone who speaks the language. Korean and Japanese are the weakest.
- The machine knows spelling rules, not people. Tones, as in Chinese or Vietnamese, are lost.
- The pages need JavaScript and are in English; only the greeting on a sign is in the reader's language.
- Seen in Chrome at two widths; in Firefox only the first page and a roll. Safari and telephones were never tested. Recording was tested only with a simulated microphone.
- The server listens on 127.0.0.1 and refuses every other host name. To let other people use it you need a reverse proxy with TLS that passes `127.0.0.1` as the host name. That was never tested. Names and voices are personal data, so read up on your duties first.

## Requirements

- Python 3.12 or later, no packages.
- A current browser.
- Only for payment with practice coins: `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/). This was tried on Linux only.
- Only for the spelling tests and the build tools: Node.js.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/language-learning/inyourletters
python3 start.py --no-money
```

Then open http://127.0.0.1:29600. The repository is about 20 MB because the voices are in it.

## Usage

```sh
python3 start.py --no-money                       # without Monero; every roll is free
MONERO_DIR=/path/to/monero python3 start.py       # with practice coins; the first start takes about a minute
```

Ctrl+C stops everything. Things to try:

1. Press one of the example names or type your own, then press "hear" twice on one reader, then open the sign.
2. Open "Names that travel" and choose two languages.
3. Open "A roll of names", start one, fill in five made-up guests and read them out. Open the link for guests to add yourself. With practice coins, "Pay with practice coins" pays for the roll.

With payment on, a roll is free for 7 days and 5 names. A payment opens it for up to 400 names and buys days in proportion to its amount. When the time is over the roll can be read for 30 days more, then it is deleted.

Tests:

```sh
python3 -m unittest discover -s tests
node --test "tests/*.mjs"
```

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `29600` | port of the website on 127.0.0.1; with Monero the four ports after it are used too |
| `--data` | `data/` in the repository | folder for rolls and the practice chain |
| `--fresh` | off | delete that folder first, with all rolls and practice coins |
| `--no-money` | off | start nothing of Monero; every roll is free |
| `--price` | `0.01` | what 30 days of a roll cost, in Monero |

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `../../.tools/monero`, seen from this folder | folder that holds `monerod` and `monero-wallet-rpc` |

To add a reader language, add an entry to `READERS` in `web/engine/readers.js` and run both build tools. `node tools/split_voice.mjs <folder>` takes the unpacked npm package `@echogarden/espeak-ng-emscripten` 0.3.5. `node tools/build_names.mjs <folder>` takes one JSON answer of the Wikidata query service per language, named `de.json`, `fr.json` and so on. The query is run once for each of Q12308941, Q11879590 and Q3409032 and the answers joined, with the language in place of Q188:

```text
SELECT ?n ?t ?label ?s WHERE { ?n wdt:P407 wd:Q188; wdt:P31 ?t; wikibase:sitelinks ?s;
  wdt:P1705 ?label. FILTER(?t = wd:Q12308941) } ORDER BY DESC(?s) LIMIT 900
```

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Atkinson Hyperlegible Next (`web/fonts/atkinson.woff2`) | https://github.com/googlefonts/atkinson-hyperlegible-next | OFL-1.1 |
| eSpeak NG (`web/voice/`) | https://github.com/espeak-ng/espeak-ng | GPL-3.0-or-later |
| espeak-ng-emscripten 0.3.5, eSpeak NG built for browsers by Echogarden (`web/voice/`) | https://github.com/echogarden-project/espeak-ng-emscripten | GPL-3.0-or-later |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| qrcode-generator (`web/lib/qrcode.js`) | https://github.com/kazuhikoarase/qrcode-generator | MIT |
| Shantell Sans (`web/fonts/shantell.woff2`) | https://github.com/arrowtype/shantell-sans | OFL-1.1 |
| Wikidata (names in `web/names.json`, letter pairs in `web/engine/pairs.json`) | https://www.wikidata.org | CC0-1.0 |

The files in `web/voice/` are under the GNU General Public License, version 3 or later, see [web/voice/COPYING](web/voice/COPYING). They are unchanged except that `tools/split_voice.mjs` left out languages not in use and most of the Russian and Chinese word lists. Their source is at the two links above. The program as a whole contains eSpeak NG, so whoever passes it on as a whole must follow the GPL; the files written for this repository are also available under MIT.

The fonts are under the SIL Open Font License, see [OFL-atkinson.txt](web/fonts/OFL-atkinson.txt) and [OFL-shantell.txt](web/fonts/OFL-shantell.txt). Copyright 2020-2024 The Atkinson Hyperlegible Next Project Authors; copyright 2022 The Shantell Sans Project Authors.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed above.
