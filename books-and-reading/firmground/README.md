# firmground

Walking maps for 30 long classic books: somebody who is stuck on a page sees how far the slow stretch goes, and whether to go on, go around or stop, without the story being given away. It is a website for readers, with an add-on for the e-reader program [KOReader](https://github.com/koreader/koreader).

## What it does

- **Maps** of 30 books, from Moby-Dick to War and Peace, with 213 soft stretches and 159 hills. Find your place by page, by chapter or by typing a few words from the page. The map says what kind of ground it is, how far it goes, what you miss by going around it and how to do that.
- **Three layers that are never mixed.** The line is measured by a program (speech, sentence length, new names and so on). The stretches and the advice were written by hand from the text. The third layer comes from readers.
- **Readers' steps**: a reader can say where they stopped or finished. The server adds one to a counter of that week and keeps no record of the single step. Below 20 readers or 4 weeks nothing is shown. No real reader has given a step so far; the page "How a map grows" shows it with played ones.
- **E-books with signposts**: any of the 30 books can be taken as an EPUB with the map's advice in it.
- **A book of your own**: an EPUB is measured in the browser and never sent. The first quarter of its map is free; the rest is paid with Monero. This works only with practice coins: the program starts a private Monero chain with worthless coins on your computer. There is no connection to the real Monero network.
- **The add-on** shows the signposts at your page in your own copy in KOReader.
- No accounts, no cookies, no request log, nothing loaded from elsewhere.

Limits that matter:

- The stretches and the advice were written by an AI that read every begin and end but only samples from the middle. No person who knows the books has checked them.
- Places by page are estimates, because editions differ. Finding by typed words works only for the text or translation named on the map.
- A patient person can bend a map with false steps over months. All visitors behind one address count as one network, also behind a proxy.
- The measuring runs in the browser, so a skilled person can unfold a whole map without paying.
- The add-on was run in KOReader v2026.07.1 for Linux without a screen. It was never tried on a real e-reader, with PDF or with other translations.
- The server listens on 127.0.0.1 and refuses every other host name.

## Requirements

- Python 3.12 or later and the package `segno`.
- `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/). The program does not start without them. It was tried on Linux only.
- A current browser with JavaScript.
- Optional: KOReader for the add-on; Node.js for some tests and for building maps.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/books-and-reading/firmground
python3 -m pip install --target vendor -r requirements.txt
```

## Usage

```sh
MONERO_DIR=/path/to/monero python3 start.py
```

Then open http://127.0.0.1:29750. The first start takes up to a minute. Ctrl+C stops everything.

Things to try: the first page is page 152 of Moby-Dick; press "Is there a way around?" and "Show me this page". Then "All the maps", "How a map grows", and "A book of your own" with any EPUB.

- A map case is a code of 20 letters and digits. Every 0.004 XMR in it opens one book for good, and what is left stays for the next. Keep the code; the server stores only a hash of it.
- The add-on is offered by the running site as `/firmground.koplugin.zip`. Unpack it into the `plugins` folder of KOReader. It asks the address it was taken from for new maps, so on another device it works with the maps inside the zip only.

Tests:

```sh
python3 -m unittest discover -s tests
node --test "tests/*.mjs"
FIRMGROUND_LUA=/path/to/luajit python3 -m unittest discover -s tests     # with the add-on; KOReader for Linux contains a luajit
```

To add a book: add an entry to `library/books.json`, save its plain text from Project Gutenberg as `<number>.txt` in a folder `T`, run `node tools/chapters.mjs T <slug>` until the chapters are right, write `library/drawn/<slug>.json` as described in [library/HOW-TO-DRAW.md](library/HOW-TO-DRAW.md), and run `node tools/build.mjs T`. Never edit `library/maps`, `library/text` and `library/check.json` by hand. Restart the program afterwards.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `29750` | port of the website on 127.0.0.1; the four ports after it are used too |
| `--data` | `data/` in the repository | readers' steps, map cases and the practice chain |
| `--fresh` | off | delete that folder first, with all steps, cases and practice coins |
| `--price` | `0.004` | what the map of one book of your own costs, in Monero |

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `../../.tools/monero`, seen from this folder | folder that holds `monerod` and `monero-wallet-rpc` |
| `FIRMGROUND_LUA` | none | only for the tests: a Lua interpreter for the add-on |

## Third-party

| Name | Link | License |
| --- | --- | --- |
| KOReader (runs the add-on, not included) | https://github.com/koreader/koreader | AGPL-3.0 |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| Project Gutenberg (source of the texts in `library/text/`) | https://www.gutenberg.org | Public domain in the USA |
| segno 1.6.6 (installed by pip, not included) | https://github.com/heuer/segno | BSD-3-Clause |
| Wikimedia page views (`library/tracks.json`) | https://dumps.wikimedia.org/other/pageviews/ | CC0-1.0 |

The book texts in `library/text/` are not under the MIT license; they are in the public domain in the United States. As far as could be found out, their authors and named translators have been dead for more than 70 years, which is what most European countries ask for. The translator of The Count of Monte Cristo (1846) is not named. Check the rules of your own country. The texts were taken from Project Gutenberg, without its headers and license text, and cut into chapters. Project Gutenberg is a trademark and has nothing to do with this project.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the maps and the advice in `library/drawn/`. The book texts were not.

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
