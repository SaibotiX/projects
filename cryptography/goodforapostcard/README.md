# goodforapostcard

Good for a Postcard: invent a secret writing with your own signs and rules, and a program that sees only the page tries to break it in front of you, says what gave you away and measures how much you may write before it falls. For people who keep a diary or pass notes, and for anyone who wonders how codes are broken.

## What it does

- **Your writing**: type an English text and pick the moves that hide it: own signs, moved or mixed letters, no gaps between words, several signs for common letters, rubbish in between, a running keyword, another order, single signs for names. The page appears as anybody would see it. You can draw your own signs.
- **The attacker**, called Aunt Odile, gets the signs of the page and nothing else: no rules, no key, no text. She tries her methods one after the other, tells you what she notices, and offers a way to mend the writing if she gets in.
- **How much may you write?** She tries your rules on three ordinary notes with 25 to 800 letters. The answer is a length of paper ("Good for a postcard. Not for a page of a letter."), not a number of bits.
- **The sheet**: prints your rules twice, for you and a friend. A link holds a sealed page (never the rules) to dare a friend to read it. The page is in the part of the address behind `#`, which browsers do not send to the server.
- **Sit in her chair**: solve a page by hand yourself, at three levels of difficulty.
- **The one that holds**: the one-time pad, why it is proven to hold, what happens when a pad page is used twice, and pads to print.
- **They thought so too**: Caesar, Poe's *The Gold-Bug*, Casanova and Mary, Queen of Scots, with sources, each to be tried on the table.
- Everything runs in the browser. There is no account and no tracking, and the served page may load nothing from elsewhere. Your text is not stored. Signs and rules stay in the browser's local storage until you press "Forget my signs and rules".

Limits:

- English only. A text in another language, or full of invented spelling, holds longer than the page shows.
- "She could not read it" does not mean safe. A patient person or a real codebreaker does better. Only the one-time pad is called proven. Do not use this for secrets that matter.
- A keyword over your own signs is where she is weakest: in trials six-letter keywords fell in 19 of 24 cases with 400 or 800 letters, eight-letter keywords in one of nine with 200 to 800. She does not break keyword, extra signs and rubbish together at all. A long green bar means little there.
- The attack is partly random. Near the limit two tries can end one step apart. Three notes take about ten seconds when she succeeds and some minutes when the writing holds.
- Seen in headless Chrome (1280 and 390 pixels wide) and in Firefox. Other browsers were not tried, and printing was never tried on paper.

## Requirements

- Python 3 (tried with 3.12), standard library only, to serve the page.
- A current browser with JavaScript, module workers and local storage.
- Only for the tests and for rebuilding the tables: [Node.js](https://github.com/nodejs/node) 20.11 or later.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptography/goodforapostcard
```

There is nothing to build.

## Usage

```sh
python3 start.py                 # then open http://127.0.0.1:30050; Ctrl+C stops it
python3 start.py --port 30051    # if the port is taken
```

The tests need no server and no network and take one to two minutes:

```sh
node --test "tests/*.mjs"
```

To publish the page for others, serve `web/` as plain files with the headers set in `start.py`. Links to pages work only for friends who can reach the same address, so a link made on `127.0.0.1` works on your own computer only.

The letter and word counts in `web/data/` are included. To rebuild them, give the tool a folder of gzipped JSON books (each with `id`, `title`, `author` and `chapters[].paragraphs[].text`):

```sh
node tools/build.mjs FOLDER
```

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `30050` | port on 127.0.0.1 |

The server listens on 127.0.0.1 only and writes no log. There are no environment variables and no settings file.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Atkinson Hyperlegible Next (`web/fonts/atkinson.woff2`) | https://github.com/googlefonts/atkinson-hyperlegible-next | OFL-1.1, see `web/fonts/OFL-atkinson.txt` |
| Kalam (`web/fonts/Kalam-Regular.ttf`) | https://github.com/itfoundry/kalam | OFL-1.1, see `web/fonts/Kalam-OFL.txt` |
| Node.js (tests and rebuilding only, not included) | https://github.com/nodejs/node | MIT |
| Project Gutenberg texts: letter and word counts from 71 novels (listed in `web/data/meta.json`), short quotations and openings in `web/others.js` | https://www.gutenberg.org | Public domain in the United States |

The two fonts are under the SIL Open Font License 1.1, not MIT. Copyright 2020-2024 The Atkinson Hyperlegible Next Project Authors; copyright (c) 2014, Indian Type Foundry. The sources of the historical cases are named on the page.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the sample notes in `web/engine/samples.js` and the texts of the page, except the quotations.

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
