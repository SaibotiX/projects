# unopened

A self-hosted website that shows what encryption does not hide. You type a word into a search field over a real encrypted line, and a program that saw only the sizes of the messages writes the word beside it. It is for people who trust the padlock in the browser, and for those who run a website on which nobody should be found out.

## What it does

- **Read back from sizes.** A small health library with 1,017 texts runs as a real HTTPS server on your computer. A listener gets only the time, direction and length of each encrypted record and works out what you typed and which page you opened. A switch fills all answers up to equal sizes, and the listener is lost.
- **Five places where you listen.** What a stranger read one evening, what a chat machine was asked, who writes to whom in a crowd, when nobody was home in a flat with smart devices, and what a Monero payment shows beside a Bitcoin payment. The people in them are made up, and the pages say so.
- **Weigh your own site.** The check fetches the pages of a website you run and shows which can be recognised from outside by their size, and what it costs to make them alike. You prove that the site is yours with a file. It obeys robots.txt, refuses private networks and sends one request a second.
- **Fill your pages.** Two small programs that make pages weigh alike: `web/fill_pages.py` for Python sites (WSGI) and `web/fill-pages.mjs` for Node.js.

The attacks are known from research, and the page "About" names the papers. Nothing here is a new attack, and it does not listen to any network.

Limits:

- Ten pages of a site can be weighed for free, up to 500 with a ticket. Tickets can be bought only with worthless coins of a private Monero practice chain, where a button pays for you. No real wallet can be connected.
- The check of a real public website was never run from beginning to end, only that of the made-up advice centre that comes with it. Filling was not tried behind nginx or a content network.
- It weighs pages, not their pictures and scripts. With HTTP/2 and HTTP/3 sizes are harder to read than in the library here.
- The trick works on this site too. It listens on 127.0.0.1 only; if you put it on the internet, somebody on the line could weigh its answers.
- The health texts are examples and do not replace a doctor.
- Tried in Firefox and Chrome without a window. Phones with a touch screen were not tried.

## Requirements

- Python 3.12 and the program `openssl` ([OpenSSL](https://github.com/openssl/openssl)), which makes a certificate for the library at the first start.
- A current browser with JavaScript.
- For tickets and the practice payment: `monerod` and `monero-wallet-rpc` from [Monero](https://github.com/monero-project/monero).
- [Node.js](https://github.com/nodejs/node) only for one test and for `fill-pages.mjs`.
- Free ports 29650 to 29658 on 127.0.0.1.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/internet-traffic-and-tor/unopened
```

There is nothing to build. The one Python package it needs, segno, is in `vendor/`.

## Usage

```sh
python3 start.py --no-money                      # everything but tickets and the practice payment
python3 start.py --monero /path/to/monero        # with the till, on a private practice chain
```

Then open http://127.0.0.1:29650 ; Ctrl+C stops everything. Type "hair loss" under the search field, choose a suggestion, and then switch on "Fill every envelope up". "The stranger" has a new evening every day. "Your own site" first offers the made-up advice centre.

To make the pages of your own Python site weigh alike, copy `web/fill_pages.py` into it:

```python
from fill_pages import Filled
application = Filled(application, step=4096)     # around any WSGI site: Django, Flask, Bottle
```

Tests:

```sh
python3 -m unittest discover -s tests
node --test "tests/*.mjs"
```

`tools/build_library.py` makes `library/topics.json` again from the topic file that MedlinePlus offers at https://medlineplus.gov/xml.html.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-money` | off | start nothing of Monero |
| `--monero` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc` |
| `--data` | `data` in the repository | folder for the certificate, tickets and checks |
| `--fresh` | off | delete the data folder first |

Fixed in the code: the ports (`start.py` and `unopened/monero.py`), the free pages and the most pages of one check (`FREE`, `MOST` in `unopened/check.py`), and the example price of 0.01 XMR for 500 pages (`PRICE` in `unopened/tickets.py`).

## Third-party

Not under the MIT license are the health texts in `library/topics.json` (public domain), the font `web/archivo.woff2` (SIL Open Font License 1.1, see [web/archivo-license.txt](web/archivo-license.txt)) and `vendor/` (BSD-3-Clause). `web/fill_pages.py` and `web/fill-pages.mjs` may also be used under CC0-1.0, as they say themselves.

| Name | Link | License |
| --- | --- | --- |
| Health topic summaries of 23 December 2026 from MedlinePlus, National Library of Medicine; links and formatting removed | https://medlineplus.gov | Public domain (US government work) |
| Archivo, copyright 2020 The Archivo Project Authors | https://github.com/Omnibus-Type/Archivo | OFL-1.1 |
| segno 1.6.6, copyright Lars Heuer (in `vendor/`, license text in [vendor/segno-1.6.6.dist-info/licenses/LICENSE](vendor/segno-1.6.6.dist-info/licenses/LICENSE)) | https://github.com/heuer/segno | BSD-3-Clause |
| OpenSSL (installed separately) | https://github.com/openssl/openssl | Apache-2.0 |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Node.js (optional, not included) | https://github.com/nodejs/node | MIT |
| Python | https://www.python.org | PSF-2.0 |

MedlinePlus and the National Library of Medicine do not endorse this project.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the talks with the chat machine and the texts of the made-up advice centre; the health texts come from MedlinePlus.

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
