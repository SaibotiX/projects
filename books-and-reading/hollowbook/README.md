# hollowbook

hollowbook makes a private edition of a story in which 25 of the story's own words open a small Monero treasure, and whoever reads the book finds them. It is for people who give a book as a present and want it to be read, not only unwrapped.

> **Unfinished.** Everything was run only with worthless practice coins on a private chain. Giving and finding real coins is built in (`--node`), but was never tried on a real network, not even on Monero's test network.

## What it does

- A Monero key is 25 ordinary words from a public list. hollowbook draws the key from words the story already contains, in reading order, so not one letter of the story changes and every copy has a key of its own.
- The giver works at the desk: choose a book from the library or bring a text or an EPUB, wish for up to six words, write clues, a dedication and an optional question, bind the book and fill it. Later they can add coins, take them back while the book is closed, and see whether it was opened.
- The reader gets a link to the reading room, an EPUB or a print view, finds the words by dots, gaps or clues, and opens the treasure there or with any Monero wallet. The last leaf of every edition says how.
- The library holds nine public domain books in English, German, French, Italian and Spanish, and one short story made for hollowbook. Texts of your own may also be Dutch, Portuguese or Esperanto.
- A text is refused if it leaves less than 80 bits of chance to somebody who knows the book but has no copy.
- Found words stay in the reader's browser. The giver sees only that a book was opened.

Limits:

- A copy of the book is worth what is in it, like an envelope with a banknote. The optional question slows a finder down and is no strong lock.
- The giver's copy of the key and the wallets lie unencrypted in the data folder, and the desk has no password. It answers on 127.0.0.1 only; do not pass it on.
- The reading room needs JavaScript, so Tor Browser's safest setting and old e-readers cannot use it. The words around the story are English in every language.
- The smallest treasure is 0.001 XMR. New real coins need about 20 minutes to settle.
- With real coins this is a present of money, so the gift, tax and age rules of your country apply.
- Never tested: a real Monero network, stagenet included; opening a book with the Feather or Cake wallet; a real e-reader; a paper print; browsers other than Firefox; a reader who had not seen it before.

## Requirements

- Python 3.12 or later with [Pillow](https://github.com/python-pillow/Pillow).
- `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/). Tried with 0.18.5.5.
- A current browser with JavaScript.
- For real or stagenet coins: a Monero node you can reach.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/books-and-reading/hollowbook
pip install Pillow
```

Unpack the Monero command line tools into any folder.

## Usage

```sh
MONERO_DIR=/path/to/monero python3 start.py
```

Then open http://127.0.0.1:28500 and click "Read one first". The first start takes about a minute, because it makes a private chain with practice coins and example books. Ctrl+C stops everything. The desk is on port 28500, the reading room on 28501, the Monero programs on 28510 to 28513.

With coins of a real network (untested, see above):

```sh
MONERO_DIR=/path/to/monero python3 start.py --node HOST:PORT --network stagenet     # test coins
MONERO_DIR=/path/to/monero python3 start.py --node HOST:PORT                        # real coins
```

The desk then shows the address at which you fill your purse. For readers on other devices, let a web server pass on port 28501, and only that one, and say with `--reading-url` what the links begin with.

Tests start private chains on ports 28530 and up, and need the Monero programs in `../../.tools/monero`, seen from this folder; they do not read `MONERO_DIR`:

```sh
python3 -m unittest discover -s tests
```

`tools/build_library.py FOLDER` rebuilds `library/` from Project Gutenberg's plain text files, named `<number>.txt`.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `28500` | the desk; the reading room is one higher, the Monero programs 10 to 13 higher |
| `--data` | `data/` in the clone | where books and wallets are kept; practice, stagenet and real books have separate folders in it |
| `--fresh` | off | throw the practice books away first |
| `--node HOST:PORT` | none: practice coins | use this Monero node and its coins |
| `--network` | `mainnet` | `mainnet` or `stagenet`, together with `--node` |
| `--reading-url URL` | `http://127.0.0.1:28501` | what reading links begin with |

The environment variable `MONERO_DIR` names the folder with `monerod` and `monero-wallet-rpc`; the default is `../../.tools/monero`, seen from this folder.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| IM Fell DW Pica (font), Copyright (c) 2010 Igino Marini | https://iginomarini.com/fell/ | OFL-1.1 |
| Literata (font), Copyright 2017 The Literata Project Authors | https://github.com/googlefonts/literata | OFL-1.1 |
| Monero, and its word lists in `wordlists/`, Copyright (c) 2014-2022 The Monero Project | https://github.com/monero-project/monero | BSD-3-Clause |
| Pillow | https://github.com/python-pillow/Pillow | MIT-CMU |
| Project Gutenberg (source of the book texts, its name and license text removed) | https://www.gutenberg.org | Public domain texts |
| segno 1.6.6, Copyright (c) 2016 - 2025 Lars Heuer, in `vendor/` | https://github.com/heuer/segno | BSD-3-Clause |

These files are not under the MIT license:

- `hollowbook/static/fell*.ttf` and `literata*.ttf`: license texts in `hollowbook/static/OFL-fell.txt` and `OFL-literata.txt`.
- `wordlists/*.txt`: license text in `wordlists/LICENSE`.
- `vendor/`: license text in `vendor/segno-1.6.6.dist-info/licenses/LICENSE`.
- `library/*.json`: texts in the public domain, from Project Gutenberg's ebooks 11 (Alice's Adventures in Wonderland, Lewis Carroll), 120 (Treasure Island, Robert Louis Stevenson), 289 (The Wind in the Willows, Kenneth Grahame), 800 (Le tour du monde en quatre-vingts jours, Jules Verne), 902 (The Happy Prince and Other Tales, Oscar Wilde), 1661 (The Adventures of Sherlock Holmes, Arthur Conan Doyle), 2000 (Don Quijote, chapters I to VIII, Miguel de Cervantes), 6638 (Die Karawane, Wilhelm Hauff) and 52484 (Le avventure di Pinocchio, Carlo Collodi).

*The Library Boat* and all covers were made for hollowbook and are under the MIT license.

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
