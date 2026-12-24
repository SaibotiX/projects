# byhand

A web server without the server: real browsers ask, and you type the reply by hand. The free practice desk is for anyone who wants to know what a web server does; a "house" is a small website of your own that starts empty and grows by answering what visitors ask.

> **Unfinished.** The practice desk is complete. Houses work only as a demonstration: they are paid for with worthless coins of a private Monero practice chain, no real wallet can be connected, and everything runs under names ending in `.localhost` on your own computer, so nobody else can visit.

## What it does

**The practice desk**

- A browser in a small window asks for a page, and the request appears on your desk as it came down the line. You type a reply, and the browser gets exactly that. Only the line ends of the head are mended, and the length is added if you ask for it. Mistakes are allowed.
- A book lists 39 things that a browser or another program can be made to do: redirects, cookies, caching, a password box, a page that arrives in pieces, and more. An entry is ticked only when it really happened. Each entry names the standard it comes from.
- 14 computer guests come on request, most of them the program `curl` sent on an errand. They judge your reply by what they could do with it.

**A house**

- Every address that nobody has written yet is a question. The visitor presses a button to ring, their browser waits up to two minutes, and you answer. The answer stays as a page at that address.
- All answers can be taken home as one file, `server.py`, that runs anywhere with Python 3.
- Any amount of Monero buys the time it is worth. Time that is left when you close the house is paid back.
- Your key opens the desk. It is shown once and only its fingerprint is stored, so a lost key cannot be recovered.

Visitors' requests stay in memory and are gone when the program stops. No visitor log is written.

Limits:

- Only HTTP/1.1 without encryption. Do not type real passwords anywhere.
- Used in Chrome only. Firefox was tried for fetching a page, not for the desk itself. Safari may not find names that end in `.localhost`. Phones, screen readers, many visitors at once, macOS and Windows were not tried.

## Requirements

- Python 3.12.
- [curl](https://github.com/curl/curl) for the computer guests.
- A current browser with JavaScript that opens names ending in `.localhost` on this computer, such as Chrome.
- For houses only: `monerod` and `monero-wallet-rpc` from [Monero](https://github.com/monero-project/monero).
- Free ports on 127.0.0.1: 29200 and 29201, 29210 to 29239 for the guests, and 29202 to 29205 for Monero.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/websites-and-social-media/byhand
```

There is nothing to build. The one Python package it needs, segno, is in `vendor/`.

## Usage

```sh
python3 start.py --no-money                      # the practice desk only
python3 start.py --monero /path/to/monero        # with houses, on a private practice chain
```

Then open http://127.0.0.1:29200/ ; Ctrl+C stops it. With Monero the desk opens at once and the till about half a minute later.

- Practice: press "Send" on the sheet and watch the small window, then pick an entry in the book on the left.
- House: open "A house of your own", type a name, press "Open", pay with practice coins ("30 days"), then press "Send a computer guest" or open the shown address in a second window.

Tests use real connections and need no Monero: `python3 -m unittest discover -s tests`.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-money` | off | start only the practice desk |
| `--monero` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc` |
| `--data` | `data` in the repository | folder for everything that is kept |
| `--fresh` | off | delete the data folder first |

Fixed in the code: the ports and the base name (`BASE`, `DESK`, `VISITORS` in `start.py`), and the example price of 0.0005 XMR a day (`PRICE` in `byhand/till.py`).

## Third-party

The fonts in `byhand/web/` are under the SIL Open Font License 1.1, see [byhand/web/FONTS-LICENSE.txt](byhand/web/FONTS-LICENSE.txt), and `vendor/` is under the BSD license named below.

| Name | Link | License |
| --- | --- | --- |
| Barlow and Barlow Condensed, copyright 2017 The Barlow Project Authors | https://github.com/jpt/barlow | OFL-1.1 |
| Courier Prime, copyright 2015 The Courier Prime Project Authors | https://github.com/quoteunquoteapps/CourierPrime | OFL-1.1 |
| segno 1.6.6, copyright Lars Heuer (in `vendor/`, license text in [vendor/segno-1.6.6.dist-info/licenses/LICENSE](vendor/segno-1.6.6.dist-info/licenses/LICENSE)) | https://github.com/heuer/segno | BSD-3-Clause |
| curl (installed separately) | https://github.com/curl/curl | curl license |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Python | https://www.python.org | PSF-2.0 |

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
