# notaword

A website on which someone who knows no Chinese translates real Tang poems into English of their own, sign by sign, and then sees what the old translators made of the same signs. It is for people who like to read; no knowledge of Chinese is needed.

## What it does

- **Sixteen worked poems.** Each sign shows its possible meanings. You choose, answer the questions the Chinese leaves open (who speaks, one or many, now or then), and write your version.
- **The old translations** come afterwards, one to four for each worked poem, printed between 1898 and 1921. Each is taken apart into what stands in the Chinese and what the translator brought along, which is marked in orange.
- **Your dictionary** grows out of your choices. A sign that has been given a word turns white in every poem. There is a self-test, but no points and no streaks.
- **67 further poems** with meanings from public dictionaries, for reading with less help.
- **Your book**: your versions as an EPUB file or for printing. Everything can be saved to a file and loaded again.
- **A version for a friend** travels in a link, behind the `#`. Anyone who has the link can read it.
- What you write stays in your browser (`localStorage`). There is no server side, no log and nothing loaded from other sites.

Limits that matter:

- No reader of classical Chinese has checked the meanings, the questions, or which English word was tied to which sign.
- Clearing the browser's data deletes your work, so save it to a file.
- A link for a friend works only if the site stands at an address the friend can reach.
- Tried in Chrome at two widths and, for one poem, in Firefox. The EPUB was never opened on an e-reader; one without a Chinese font shows boxes. The print view was never printed on paper.

## Requirements

- Python 3.12 or later to serve the site on your own computer, no packages.
- A current browser with JavaScript.
- Only for the tests: Node.js. Only for building the data files: `fonttools` and `brotli` for Python.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/language-learning/notaword
python3 start.py
```

## Usage

Open http://127.0.0.1:29900 and begin with the first poem. Ctrl+C stops the program.

The folder `web/` is a complete static site, so any static web host can serve it instead of `start.py`. `start.py` listens on 127.0.0.1 only and adds a content security policy.

Tests: `node --test "tests/*.mjs"`. They compare the quoted translations with the scanned pages letter by letter.

To change a meaning or add a poem, edit the files in `library/` or `web/poems.js` and build again:

```sh
python3 tools/build.py <folder with sources>
```

The folder holds `Unihan_Readings.txt` (from Unihan.zip at unicode.org), `cedict.gz` (from mdbg.net) and in `fonts/` the TrueType files of LXGW WenKai TC, Alegreya and Alegreya Sans. The first lines of `tools/build.py` say more. It writes `web/data.js`, `web/stone.png` and the fonts, so do not edit those by hand.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `29900` | port of the site on 127.0.0.1 |

There is nothing else to configure.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Alegreya (`web/fonts/alegreya*.woff2`) | https://github.com/huertatipografica/Alegreya | OFL-1.1 |
| Alegreya Sans (`web/fonts/sans*.woff2`) | https://github.com/huertatipografica/Alegreya-Sans | OFL-1.1 |
| CC-CEDICT (word pairs in `web/data.js`) | https://www.mdbg.net/chinese/dictionary?page=cc-cedict | CC-BY-SA-4.0 |
| chinese-poetry (Chinese texts) | https://github.com/chinese-poetry/chinese-poetry | MIT |
| LXGW WenKai TC (`web/fonts/wenkai.woff2`) | https://github.com/lxgw/LxgwWenkaiTC | OFL-1.1 |
| Unihan database (sign meanings and sounds in `web/data.js`) | https://www.unicode.org/charts/unihan.html | Unicode-3.0 |
| Herbert Giles, Chinese Poetry in English Verse, 1898 | https://archive.org/details/cu31924008867222 | Public domain |
| W. J. B. Fletcher, Gems of Chinese Verse, 1919 | https://archive.org/details/gemsofchinesever00fletiala | Public domain |
| L. Cranmer-Byng, A Lute of Jade, 1909 | https://www.gutenberg.org/ebooks/390 | Public domain |
| Florence Ayscough and Amy Lowell, Fir-Flower Tablets, 1921 | https://www.gutenberg.org/ebooks/48222 | Public domain |

These parts are not under the MIT license of this repository:

- The word pairs (`pairs`) in `web/data.js` come from CC-CEDICT, by MDBG and its contributors, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Changed: only the pairs that occur in the poems, each shortened to one meaning. They stay under that license.
- The entries marked `"u":1` in `web/data.js` come from the Unihan database, copyright 1991-2026 Unicode, Inc., see [LICENSES/Unicode-3.0.txt](LICENSES/Unicode-3.0.txt). Changed: shortened.
- The Chinese texts in `library/more.txt`, `web/data.js` and `web/poems.js` come from chinese-poetry, copyright 2016 JackeyGao, see [LICENSES/MIT-chinese-poetry.txt](LICENSES/MIT-chinese-poetry.txt), and were corrected by hand. The poems themselves are more than a thousand years old.
- The old translations in `web/poems.js` and `tests/scans.json` are in the public domain in the United States, and where protection ends 70 years after the death of the translator.
- The fonts were cut down to the signs in use. They are under the SIL Open Font License, see [OFL-alegreya.txt](web/fonts/OFL-alegreya.txt), whose terms also hold for Alegreya Sans, and [OFL-wenkai.txt](web/fonts/OFL-wenkai.txt). Copyright 2011 The Alegreya Project Authors; copyright 2013 The Alegreya Sans Project Authors; copyright 2024 The LXGW WenKai Project Authors.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. The Chinese poems and the old translations were not.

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
